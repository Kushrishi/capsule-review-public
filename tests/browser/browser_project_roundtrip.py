"""Real localhost Save/Open project handoff with the original workspace removed.

Produces a reusable generated-only sample project, screenshots and an evidence
receipt. The handoff uses real localhost downloads. Separate controlled HTTP
faults exercise UI recovery; no real images, trained model or private data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

from capsule_review.store import Store
from tests.browser.controls import open_sections
from tests.product.test_project_api import checked, normalized_snapshot, seed_project


def wait_for(page, expression, timeout=15):
    """Evaluate polling remains compatible with the app's strict script CSP."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        time.sleep(.05)
    raise AssertionError(f'Browser state did not become ready: {expression}')


def controlled_export_server(workspace, port, control):
    """Real test server with one generated-only preparation barrier, not HTTP mocks."""
    import uvicorn
    from capsule_review.app import create_app
    from capsule_review import project_jobs
    from capsule_review.project_package import ProjectCancelled

    control = Path(control)
    original_export = project_jobs.export_project

    def controlled_export(*args, **kwargs):
        pause = (control / 'pause-next').exists()
        if pause:
            (control / 'pause-next').unlink()
        progress = kwargs.get('progress')
        cancelled = kwargs['cancelled']
        held = False

        def report(event):
            nonlocal held
            if progress:
                progress(event)
            if pause and not held and event['phase'] == 'writing':
                held = True
                (control / 'paused').write_text('Generated export reached writing.\n')
                deadline = time.monotonic() + 30
                while not (control / 'release').exists():
                    if cancelled():
                        raise ProjectCancelled('Generated export cancellation observed.')
                    if time.monotonic() > deadline:
                        raise RuntimeError('Generated export barrier timed out.')
                    time.sleep(.01)

        kwargs['progress'] = report
        return original_export(*args, **kwargs)

    project_jobs.export_project = controlled_export
    uvicorn.run(create_app(workspace), host='127.0.0.1', port=int(port), log_level='warning')


@contextmanager
def server(workspace, log_path, export_control=None):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'http://127.0.0.1:{port}'
    environment = os.environ.copy()
    source = str(Path(__file__).resolve().parents[2] / 'src')
    environment['PYTHONPATH'] = source + os.pathsep + environment.get('PYTHONPATH', '')
    with log_path.open('w') as log:
        command = [sys.executable, '-m', 'capsule_review.cli', '--data-dir', str(workspace),
                   'serve', '--port', str(port)]
        if export_control is not None:
            command = [sys.executable, '-c',
                       'import sys; from tests.browser.browser_project_roundtrip import controlled_export_server; '
                       'controlled_export_server(*sys.argv[1:])',
                       str(workspace), str(port), str(export_control)]
        process = subprocess.Popen(
            command, stdout=log, stderr=subprocess.STDOUT,
            env=environment,
        )
        try:
            with httpx.Client(base_url=origin, trust_env=False, timeout=30) as client:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise RuntimeError(f'Local server exited; inspect {log_path}')
                    try:
                        checked(client.get('/api/config'))
                        break
                    except httpx.TransportError:
                        time.sleep(.1)
                else:
                    raise RuntimeError(f'Local server did not become ready; inspect {log_path}')
                yield origin, client
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


def open_page(context, origin, errors):
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(origin)
    wait_for(page, "document.getElementById('version').textContent.startsWith('v')")
    return page


def ready_frame(page, position):
    wait_for(page, f"state.frame?.position === {position} && !state.switching && !state.busy && "
             "!document.getElementById('jumpInput').disabled && "
             "document.getElementById('frameImage').complete && "
             "document.getElementById('frameImage').naturalWidth > 0")


def choose_package(page, package):
    with page.expect_file_chooser() as chooser:
        page.locator('#openProjectBtn').click()
    chooser.value.set_files(str(package))
    page.locator('#projectDialog').wait_for(state='visible')
    wait_for(page, "!document.getElementById('projectConfirmOpen').disabled")


def reload_saved_page(page):
    page.once('dialog', lambda dialog: dialog.accept())
    page.reload()
    ready_frame(page, 4)
    wait_for(page, "!state.projectBusy && !state.saving")


def pause_next_export(control):
    for name in ('paused', 'release'):
        (control / name).unlink(missing_ok=True)
    (control / 'pause-next').write_text('Pause one generated export.\n')


def check_export_recovery(page, origin, client, store, study_id, expected,
                          control, package, passed):
    """Controlled failures complement the unmodified complete-state handoff."""
    starts = []
    page.on('request', lambda request: starts.append(request.url)
            if request.method == 'POST' and request.url.endswith('/project-jobs') else None)
    headers = {'X-Review-Token': checked(client.get('/api/config'))['token']}

    # Persistence errors must never turn an unsaved draft into a successful export.
    review_url = f'{origin}/api/studies/{study_id}/frames/4/review'
    for status in (409, 500):
        draft = f'Generated unsaved draft retained after HTTP {status}'
        page.locator('#reviewNote').fill(draft)
        before_starts = len(starts)

        def reject_save(route, _request, code=status):
            route.fulfill(status=code, json={'detail': f'Generated save failure ({code}).'})

        page.route(review_url, reject_save)
        page.locator('#saveProjectBtn').click()
        wait_for(page, "!state.projectBusy && !state.saving && document.getElementById('saveStatus').textContent === 'Not saved'")
        assert page.evaluate('state.dirty') is True
        assert page.locator('#reviewNote').input_value() == draft
        assert page.locator('#reviewNote').is_enabled()
        assert len(starts) == before_starts
        assert normalized_snapshot(store, study_id) == expected
        page.unroute(review_url, reject_save)
        reload_saved_page(page)  # Explicitly discard only this generated, unsaved test draft.
    passed('Controlled conflict and failed draft saves preserve the draft and prevent export-job creation')

    # The server creates a real job, but its response and first recovery read are
    # deliberately lost. No second POST may be issued to guess what happened.
    old_job = checked(client.get('/api/project-jobs'))['job']
    old_status_url = f'{origin}/api/project-jobs/{old_job["id"]}'
    old_polls = []
    page.route(old_status_url, lambda route: old_polls.append(route))
    for _ in range(120):
        if old_polls:
            break
        page.wait_for_timeout(25)
    assert len(old_polls) == 1
    pause_next_export(control)
    start_url = f'{origin}/api/studies/{study_id}/project-jobs'
    status_url = f'{origin}/api/project-jobs'
    created = []

    def lose_create(route):
        result = route.fetch()
        assert result.status == 202
        created.append(result.json()['id'])
        route.abort('failed')

    def lose_status(route):
        route.abort('failed')

    page.route(start_url, lose_create)
    page.route(status_url, lose_status)
    before_starts = len(starts)
    page.locator('#saveProjectBtn').click()
    page.locator('#projectExportCheck').wait_for(state='visible')
    assert len(created) == 1 and len(starts) == before_starts + 1
    assert (control / 'paused').exists()
    assert page.evaluate('state.projectBusy') is True
    assert page.locator('#saveProjectBtn').is_disabled()
    assert page.locator('#reviewNote').is_disabled()
    page.unroute(start_url, lose_create)
    page.unroute(status_url, lose_status)
    page.locator('#projectExportCheck').click()
    page.locator('#projectExportCancel').wait_for(state='visible')
    wait_for(page, "!document.getElementById('projectExportCancel').disabled")
    # Let a new-job timer run while the old ready-job request is still held.
    # Finishing the stale request must schedule polling for the current job.
    page.wait_for_timeout(650)
    with page.expect_request(f'{origin}/api/project-jobs/{created[0]}'):
        old_polls.pop().continue_()
    page.unroute(old_status_url)
    downloads = []
    page.on('download', lambda download: downloads.append(download.url))
    page.locator('#projectExportCancel').click()
    wait_for(page, "document.getElementById('projectExportHeading').textContent === 'Project preparation cancelled' && !state.projectBusy")
    assert not downloads
    assert checked(client.get('/api/project-jobs'))['job']['state'] == 'cancelled'
    assert normalized_snapshot(store, study_id) == expected
    assert page.locator('#reviewNote').is_enabled()
    passed('A lost create response stays locked until recovery; stale status cannot stop new-job polling; real cancellation preserves all source state')

    # Recover an active job after page initialization while Open project is
    # inspecting a real package. Terminal export state must not unlock inspection.
    pause_next_export(control)
    job = checked(client.post(f'/api/studies/{study_id}/project-jobs', headers=headers,
                              json={'queue': page.evaluate('state.priorityQuery')}), 202)
    global_reads, inspections = [], []
    page.route(status_url, lambda route: global_reads.append(route))
    inspect_url = f'{origin}/api/projects/inspect'
    page.route(inspect_url, lambda route: inspections.append(route))
    page.reload()
    ready_frame(page, 4)
    with page.expect_file_chooser() as chooser:
        page.locator('#openProjectBtn').click()
    chooser.value.set_files(str(package))
    page.locator('#projectDialog').wait_for(state='visible')
    wait_for(page, 'state.projectBusy')
    assert len(global_reads) == 1 and len(inspections) == 1
    global_reads.pop().continue_()
    page.unroute(status_url)
    wait_for(page, "!document.getElementById('projectExportCancel').hidden")
    (control / 'release').write_text('Release the generated worker.\n')
    page.locator('#projectExportDownload').wait_for(state='visible')
    assert page.evaluate('state.projectBusy') is True
    assert page.locator('#projectConfirmOpen').is_disabled()
    assert page.locator('#reviewNote').is_disabled()
    inspections.pop().continue_()
    page.unroute(inspect_url)
    wait_for(page, "!document.getElementById('projectConfirmOpen').disabled && !state.projectBusy")
    page.locator('#projectCancel').click()
    assert normalized_snapshot(store, study_id) == expected
    passed('An export recovered during Open project cannot release the in-flight inspection lock')

    # The real backend's reader-lifetime behavior is checked separately over TCP.
    # These controlled status responses verify that the UI keeps polling an
    # expired artifact while its last reported reader is still active.
    snapshot = checked(client.get(f'/api/project-jobs/{job["id"]}'))
    snapshot.update(state='expired', phase='expired', download_url=None,
                    expires_in_seconds=0, cancel_allowed=False)
    status_reads = []
    job_url = f'{origin}/api/project-jobs/{job["id"]}'

    def expired_reader(route):
        response = dict(snapshot, active_downloads=1 if not status_reads else 0)
        status_reads.append(response['active_downloads'])
        route.fulfill(json=response)

    page.route(job_url, expired_reader)
    wait_for(page, "document.getElementById('projectExportHeading').textContent === 'Prepared project expired'")
    assert page.evaluate("window.capsuleDesktopClose('request','generated-expired-reader')") == 'cancel'
    wait_for(page, "!projectDownloadActive()")
    assert status_reads == [1, 0]
    assert page.evaluate("window.capsuleDesktopClose('request','generated-finished-reader')") == 'close'
    assert page.evaluate("window.capsuleDesktopClose('consume','generated-finished-reader')") == 'close'
    page.unroute(job_url, expired_reader)
    reload_saved_page(page)
    passed('Controlled terminal-expiry responses keep polling active readers and restore ordinary close after the reader finishes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Optional Chromium executable; otherwise Playwright Chromium')
    parser.add_argument('--output', type=Path, default=Path('test-results/project-roundtrip'))
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    errors = []
    checks = []

    def passed(message):
        checks.append(message)
        print('PASS', message, flush=True)

    package = output / 'Generated_Complete_Review.capsule-project.zip'
    with tempfile.TemporaryDirectory(prefix='capsule-project-browser-') as temporary:
        root = Path(temporary)
        original = root / 'original-workspace'
        destination = root / 'fresh-workspace'
        export_control = root / 'generated-export-control'
        export_control.mkdir()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=args.browser, headless=True,
                                                 args=['--no-sandbox'])
            try:
                with server(original, output / 'original-server.log', export_control) as (origin, client):
                    context = browser.new_context(viewport={'width': 1440, 'height': 1050},
                                                  accept_downloads=True)
                    context.set_default_timeout(15000)
                    page = open_page(context, origin, errors)
                    page.get_by_role('button', name='Open test sequence').click()
                    ready_frame(page, 0)
                    study = checked(client.get('/api/studies'))[0]
                    source_store = Store(original)
                    study, _, queue = seed_project(client, source_store, study)
                    page.reload()
                    ready_frame(page, 4)
                    assert page.locator('#bookmark').is_checked()
                    assert page.locator('#reviewNote').input_value() == 'Bookmark retained across project handoff'
                    assert page.locator('#intervalCount').inner_text() == '1'
                    open_sections(page)
                    source_index = page.evaluate(
                        "state.prioritySources.findIndex(item => item.label === 'generated-order')")
                    assert source_index >= 0
                    page.locator('#prioritySource').select_option(str(source_index))
                    page.locator('#priorityCount').fill('6')
                    page.locator('#priorityMethod').select_option('score_diverse')
                    page.locator('#priorityBuild').click()
                    wait_for(page, "state.priorityData?.selected_images === 6 && !state.priorityBusy")
                    selected_before = page.evaluate('state.priorityData.items.map(item => item.position)')
                    assert page.evaluate('state.priorityQuery') == queue
                    before_save = normalized_snapshot(source_store, study['id'])
                    # Deliberately leave a dirty draft. Save project must persist it
                    # exactly once before creating the archive, not silently omit it.
                    final_note = 'Generated handoff: this pending note is saved with the complete project.'
                    page.locator('#reviewNote').fill(final_note)
                    with page.expect_download() as download:
                        page.locator('#saveProjectBtn').click()
                    assert download.value.suggested_filename.endswith('.capsule-project.zip')
                    direct_url = download.value.url
                    assert direct_url.startswith(origin + '/api/project-jobs/')
                    assert direct_url.endswith('/download') and '?' not in direct_url
                    download.value.save_as(str(package))
                    wait_for(page, "!state.projectBusy && !state.saving")
                    link = page.locator('#projectExportDownload')
                    assert link.is_visible() and link.get_attribute('href') == direct_url
                    assert link.get_attribute('download') == download.value.suggested_filename
                    assert link.get_attribute('target') is None
                    with page.expect_download() as retry:
                        link.click()
                    retry_path = output / 'Generated_Complete_Review_retry.capsule-project.zip'
                    retry.value.save_as(str(retry_path))
                    assert retry.value.url == direct_url
                    assert hashlib.sha256(retry_path.read_bytes()).digest() == hashlib.sha256(package.read_bytes()).digest()
                    assert link.is_visible() and page.locator('#reviewNote').is_enabled()
                    expected = normalized_snapshot(source_store, study['id'])
                    assert len(expected['review_events']) == len(before_save['review_events']) + 1
                    current_review = next(row for row in expected['reviews'] if row['position'] == 4)
                    assert current_review['revision'] == 2 and current_review['note'] == final_note
                    assert len(expected['image_bytes']) == 48
                    page.screenshot(path=str(output / 'project-saved.png'), full_page=True)
                    passed('Save project downloads all 24 generated images and thumbnails, two prediction runs, '
                           'two detector runs, review revisions and interval creation/deletion history')
                    passed('An unsaved frame draft is persisted exactly once before the UI download')
                    passed('The browser downloads a same-origin job URL with a native filename; its persistent retry link retrieves identical bytes')
                    check_export_recovery(page, origin, client, source_store, study['id'],
                                          expected, export_control, package, passed)
                    context.close()
                # The package must stand alone. Remove the generated original
                # workspace after stopping its process; the second process has no
                # route or filesystem access to the original study directory.
                shutil.rmtree(original)
                assert not original.exists()
                digest = hashlib.sha256(package.read_bytes()).hexdigest()
                with server(destination, output / 'fresh-server.log') as (origin, client):
                    target_store = Store(destination)
                    assert checked(client.get('/api/studies')) == []
                    context = browser.new_context(viewport={'width': 1440, 'height': 1050},
                                                  accept_downloads=True)
                    context.set_default_timeout(15000)
                    page = open_page(context, origin, errors)
                    choose_package(page, package)
                    assert checked(client.get('/api/studies')) == []
                    summary_text = page.locator('#projectSummary').inner_text()
                    assert '24' in summary_text and digest in summary_text
                    assert page.locator('#projectConfirmOpen').is_enabled()
                    page.screenshot(path=str(output / 'project-preview.png'))
                    page.locator('#projectCancel').click()
                    page.locator('#projectDialog').wait_for(state='hidden')
                    assert checked(client.get('/api/studies')) == []
                    passed('Fresh workspace preview exposes package identity and creates no study; Cancel is reversible')
                    choose_package(page, package)
                    open_requests = []
                    page.on('request', lambda request: open_requests.append(request.url)
                            if request.method == 'POST' and request.url.endswith('/api/projects/open') else None)
                    page.locator('#projectConfirmOpen').click()
                    page.locator('#projectDialog').wait_for(state='hidden')
                    ready_frame(page, 4)
                    wait_for(page, "state.priorityData?.selected_images === 6 && !state.priorityBusy")
                    restored = checked(client.get('/api/studies'))
                    assert len(restored) == 1 and len(open_requests) == 1
                    restored_id = restored[0]['id']
                    assert restored_id != study['id']
                    actual = normalized_snapshot(target_store, restored_id)
                    assert actual == expected
                    assert page.locator('#bookmark').is_checked()
                    assert page.locator('#reviewNote').input_value() == final_note
                    assert page.locator('#priorityCount').input_value() == '6'
                    assert page.locator('#priorityMethod').input_value() == 'score_diverse'
                    assert page.evaluate('state.priorityData.items.map(item => item.position)') == selected_before
                    for position in range(24):
                        for thumbnail, extension in ((False, 'png'), (True, 'jpg')):
                            image = client.get(f'/api/studies/{restored_id}/frames/{position}/image',
                                               params={'thumbnail': str(thumbnail).lower()})
                            assert image.status_code == 200
                            assert hashlib.sha256(image.content).hexdigest() == expected['image_bytes'][
                                f'{position}.{extension}']
                    assert not original.exists()
                    page.screenshot(path=str(output / 'project-reopened.png'), full_page=True)
                    page.locator('#toast').wait_for(state='hidden')
                    page.set_viewport_size({'width': 1440, 'height': 1360})
                    page.evaluate('window.scrollTo(0, 0)')
                    page.screenshot(path=str(output / 'project-reopened-overview.png'))
                    passed('A separate localhost server reopens the project after the original workspace is deleted')
                    passed('Every persisted table and image byte matches after identity normalization; '
                           'last position, bookmark, notes and the exact six-image queue are restored')
                    after_note = 'Generated handoff: first edit in the new workspace, recorded once.'
                    page.locator('#reviewNote').fill(after_note)
                    page.locator('#saveBtn').click()
                    wait_for(page, "document.getElementById('saveStatus').textContent === 'Saved' && !state.saving")
                    edited = normalized_snapshot(target_store, restored_id)
                    revised = next(row for row in edited['reviews'] if row['position'] == 4)
                    assert revised['revision'] == current_review['revision'] + 1
                    assert revised['note'] == after_note
                    assert len(edited['review_events']) == len(actual['review_events']) + 1
                    assert all(event in edited['review_events'] for event in actual['review_events'])
                    assert [row for row in edited['reviews'] if row['position'] != 4] == [
                        row for row in actual['reviews'] if row['position'] != 4]
                    for table in actual.keys() - {'reviews', 'review_events'}:
                        assert edited[table] == actual[table], table
                    passed('The first edit after reopening increments the existing revision and history exactly once')
                    context.close()
                assert not errors, errors
                passed('Both real-browser sessions finish without JavaScript errors')
            finally:
                browser.close()
    evidence = {
        'transport': 'two independent localhost servers; real browser downloads and complete-state handoff',
        'handoff_http_requests_unmodified': True,
        'separate_ui_faults': ['draft save conflict/failure', 'lost create/status responses',
                              'held project-inspection response', 'terminal expiry with an active reader'],
        'data': '24 generated nonmedical images; generated scores and boxes; no model execution',
        'original_workspace_deleted_before_open': True,
        'package': package.name, 'sha256': digest, 'bytes': package.stat().st_size,
        'saved_review_positions': len(expected['reviews']),
        'review_events_at_save': len(expected['review_events']),
        'live_intervals': len(expected['review_intervals']),
        'interval_events': len(expected['review_interval_events']),
        'prediction_runs': len(expected['prediction_runs']),
        'detection_runs': len(expected['detection_runs']),
        'queue_positions': selected_before,
        'revision_before_transfer': current_review['revision'],
        'revision_after_first_edit': revised['revision'],
        'normalized_tables_and_image_bytes_equal': True,
        'checks': checks, 'javascript_errors': errors,
    }
    (output / 'project-roundtrip-results.json').write_text(json.dumps(evidence, indent=2) + '\n')
    print(json.dumps(evidence, indent=2))


if __name__ == '__main__':
    main()
