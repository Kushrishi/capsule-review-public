"""Opt-in generated CR-03 Chromium qualification. Run once per fixture size."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import random
import shutil
import signal
import tempfile
import threading
import time
import zipfile

from PIL import Image
from playwright.sync_api import sync_playwright

from capsule_review.importer import import_sources
from capsule_review.store import Store
from tests.browser.browser_project_roundtrip import open_page, server, wait_for
from tests.browser.controls import open_sections
from tests.product.test_project_api import checked, normalized_snapshot, seed_project


def generated(side):
    for i in range(24):
        buffer = io.BytesIO()
        pixels = random.Random(i).randbytes(3 * side * side)
        Image.frombytes('RGB', (side, side), pixels).save(buffer, 'JPEG', quality=93)
        yield f'frame_{i:02}.jpg', buffer.getvalue()


def qualify(root, size, browser_path, report):
    start = time.monotonic()
    def mark(name):
        report['elapsed_seconds'][name] = round(time.monotonic() - start, 3)

    source = Store(root / 'original')
    study = import_sources(source, generated(3072 if size == 'large' else 256),
                           title='Generated CR-03', source='Seeded RGB noise',
                           synthetic=True, total=24)
    mark('generated_import')
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, args=['--no-sandbox'])
        report['chromium'] = browser.version
        with server(source.root, root / 'source.log') as (origin, client):
            study, _, queue = seed_project(client, source, study)
            expected = normalized_snapshot(source, study['id'])
            context = browser.new_context(accept_downloads=True)
            page = open_page(context, origin, errors)
            wait_for(page, 'state.frame?.position === 4 && !state.busy && !state.switching')
            idx = page.evaluate("state.prioritySources.findIndex(x => x.label === 'generated-order')")
            open_sections(page)
            page.locator('#prioritySource').select_option(str(idx))
            page.locator('#priorityCount').fill('6')
            page.locator('#priorityMethod').select_option('score_diverse')
            page.locator('#priorityBuild').click()
            wait_for(page, 'state.priorityData?.selected_images === 6 && !state.priorityBusy')
            positions = page.evaluate('state.priorityData.items.map(x => x.position)')
            assert page.evaluate('state.priorityQuery') == queue
            page.locator('.project-details > summary').click()
            page.locator('#projectFormat').select_option('2')
            mark('before_save')
            with page.expect_download(timeout=180000) as event:
                page.locator('#saveProjectBtn').click()
            original_package = root / 'saved.zip'
            event.value.save_as(str(original_package))
            assert '/api/project-jobs/' in event.value.url
            context.close()
        mark('saved')
        transfer = root / 'transfer'
        transfer.mkdir()
        archive = original_package.rename(transfer / 'moved.zip')
        shutil.rmtree(source.root)
        assert not source.root.exists() and not original_package.exists()
        archive_bytes = archive.stat().st_size
        assert (600 << 20) <= archive_bytes <= (700 << 20) if size == 'large' else archive_bytes < (512 << 20)
        with archive.open('rb') as handle:
            digest = hashlib.file_digest(handle, 'sha256').hexdigest()
        with zipfile.ZipFile(archive) as z:
            assert json.loads(z.read('project-v2.json'))['format_version'] == 2
        target = Store(root / 'restored')
        with server(target.root, root / 'destination.log') as (origin, client):
            context = browser.new_context()
            page = open_page(context, origin, errors)
            requests = []
            page.on('request', lambda r: requests.append(r.url.split('?')[0].removeprefix(origin))
                    if r.method == 'POST' and '/api/projects/' in r.url else None)
            page.locator('#projectFile').set_input_files(str(archive))
            wait_for(page, "!document.getElementById('projectConfirmOpen').disabled && document.getElementById('projectDialog').open", timeout=180)
            assert digest in page.locator('#projectSummary').inner_text()
            assert checked(client.get('/api/studies')) == []
            mark('inspected')
            page.locator('#projectConfirmOpen').click()
            wait_for(page, 'state.frame?.position === 4 && state.priorityData?.selected_images === 6 && !state.projectBusy', timeout=180)
            restored_id = checked(client.get('/api/studies'))[0]['id']
            assert restored_id != study['id']
            assert normalized_snapshot(target, restored_id) == expected
            assert page.evaluate('state.priorityData.items.map(x => x.position)') == positions
            mark('restored_verified')
            page.locator('#reviewNote').fill('Continued after moving the generated project')
            page.locator('#saveBtn').click()
            wait_for(page, "document.getElementById('saveStatus').textContent === 'Saved' && !state.saving")
            after = normalized_snapshot(target, restored_id)
            before_row = next(r for r in expected['reviews'] if r['position'] == 4)
            after_row = next(r for r in after['reviews'] if r['position'] == 4)
            assert after_row['revision'] == before_row['revision'] + 1
            assert after_row['note'] == 'Continued after moving the generated project'
            assert len(after['review_events']) == len(expected['review_events']) + 1
            assert all(r in after['review_events'] for r in expected['review_events'])
            assert [r for r in after['reviews'] if r['position'] != 4] == [r for r in expected['reviews'] if r['position'] != 4]
            for table in expected.keys() - {'reviews', 'review_events'}:
                assert expected[table] == after[table], table
            prefix = '/api/projects/stream/' if size == 'large' else '/api/projects/'
            assert requests == [prefix + 'inspect', prefix + 'open'], requests
            assert not errors, errors
            report.update(archive_bytes=archive_bytes, sha256=digest, requests=requests,
                          queue_positions=positions, continued_revision=after_row['revision'],
                          source_removed=True, snapshot_counts={k: len(v) for k, v in expected.items() if k != 'studies'})
            context.close()
        browser.close()
    mark('finished')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('size', choices=['control', 'large'])
    parser.add_argument('--browser', required=True)
    args = parser.parse_args()
    signal.alarm(600)
    report = dict(size=args.size, elapsed_seconds={}, peak_sampled_bytes=0)
    with tempfile.TemporaryDirectory(prefix='cr03-') as folder:
        root = Path(folder)
        os.environ['TMPDIR'] = folder
        stop = threading.Event()
        def monitor():
            while not stop.is_set():
                files = {}
                for path in root.rglob('*'):
                    try:
                        stat = path.stat()
                    except FileNotFoundError:
                        continue
                    files[stat.st_dev, stat.st_ino] = stat.st_blocks * 512
                total = sum(files.values())
                report['peak_sampled_bytes'] = max(report['peak_sampled_bytes'], total)
                if total >= 4 * 1024 ** 3:
                    os.kill(os.getpid(), signal.SIGTERM)
                stop.wait(.1)
        worker = threading.Thread(target=monitor, daemon=True)
        worker.start()
        try:
            qualify(root, args.size, args.browser, report)
        finally:
            stop.set()
            worker.join()
            print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
