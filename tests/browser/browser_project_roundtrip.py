"""Real localhost Save/Open project handoff with the original workspace removed.

Produces a reusable generated-only sample project, screenshots and an evidence
receipt. No real images, trained model, private data or in-process HTTP routing.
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
from tests.product.test_project_api import checked, normalized_snapshot, seed_project


def wait_for(page, expression, timeout=15):
    """Evaluate polling remains compatible with the app's strict script CSP."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        time.sleep(.05)
    raise AssertionError(f'Browser state did not become ready: {expression}')


@contextmanager
def server(workspace, log_path):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'http://127.0.0.1:{port}'
    environment = os.environ.copy()
    source = str(Path(__file__).resolve().parents[2] / 'src')
    environment['PYTHONPATH'] = source + os.pathsep + environment.get('PYTHONPATH', '')
    with log_path.open('w') as log:
        process = subprocess.Popen(
            [sys.executable, '-m', 'capsule_review.cli', '--data-dir', str(workspace),
             'serve', '--port', str(port)], stdout=log, stderr=subprocess.STDOUT,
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
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=args.browser, headless=True,
                                                 args=['--no-sandbox'])
            try:
                with server(original, output / 'original-server.log') as (origin, client):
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
                    download.value.save_as(str(package))
                    wait_for(page, "!state.projectBusy && !state.saving")
                    expected = normalized_snapshot(source_store, study['id'])
                    assert len(expected['review_events']) == len(before_save['review_events']) + 1
                    current_review = next(row for row in expected['reviews'] if row['position'] == 4)
                    assert current_review['revision'] == 2 and current_review['note'] == final_note
                    assert len(expected['image_bytes']) == 48
                    page.screenshot(path=str(output / 'project-saved.png'), full_page=True)
                    passed('Save project downloads all 24 generated images and thumbnails, two prediction runs, '
                           'two detector runs, review revisions and interval creation/deletion history')
                    passed('An unsaved frame draft is persisted exactly once before the UI download')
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
        'transport': 'two independent localhost servers; no request interception',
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
