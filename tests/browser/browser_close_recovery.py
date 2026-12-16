"""Real localhost/Chromium save recovery using generated images only.

The desktop handshake is exercised in the browser; native toolkit recovery is
covered separately by test_desktop_close.py and desktop_close_smoke.py.
"""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright
from capsule_review.store import Store


def wait(page, expression, seconds=6):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        time.sleep(.05)
    raise AssertionError(f'Timed out: {expression}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser')
    args = parser.parse_args()
    checks, failures = [], []
    with tempfile.TemporaryDirectory(prefix='capsule-save-recovery-') as root:
        workspace = Path(root) / 'workspace'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        origin = f'http://127.0.0.1:{port}'
        with (Path(root) / 'server.log').open('w') as log:
            server = subprocess.Popen([
                sys.executable, '-m', 'capsule_review.cli', '--data-dir', str(workspace),
                'serve', '--port', str(port)], stdout=log, stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    try:
                        urllib.request.urlopen(origin + '/api/config', timeout=1).close()
                        break
                    except OSError:
                        time.sleep(.1)
                else:
                    raise AssertionError('Local server did not start')
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=args.browser, headless=True,
                                                 args=['--no-sandbox'])
                    for endpoint in ('saved', 'review-activity', 'library'):
                        for action in ('save', 'close'):
                            page = browser.new_page()
                            pending = []
                            label = f'{action}: stalled {endpoint}'
                            try:
                                page.goto(origin)
                                wait(page, "document.getElementById('version').textContent.startsWith('v')")
                                if endpoint == 'saved' and action == 'save':
                                    page.get_by_role('button', name='Open test sequence').click()
                                wait(page, 'state.frame !== null && !state.switching && !state.busy')
                                note = 'Generated recovery draft: ' + label
                                page.locator('#reviewNote').fill(note)
                                wait(page, 'state.dirty && !state.saving')
                                identity = page.evaluate('({study:state.study.id, position:state.frame.position, revision:state.frame.review.revision})')
                                path = '/api/studies' if endpoint == 'library' else f"/api/studies/{identity['study']}/{endpoint}"
                                page.route(origin + path, lambda route: pending.append(route))
                                if action == 'close':
                                    assert page.evaluate("window.capsuleDesktopClose('request','generated-old')") == 'pending'
                                    page.locator('#draftCloseSave').click()
                                else:
                                    page.locator('#saveBtn').click()
                                wait(page, f"state.frame.review.revision === {identity['revision'] + 1}")
                                wait(page, '!state.saving')
                                assert pending, 'Expected refresh fault was not reached'
                                assert page.evaluate('state.dirty') is False
                                assert page.locator('#saveStatus').inner_text() == 'Saved'
                                assert page.locator('#reviewNote').is_enabled()
                                assert 'saved' in page.locator('#notice').inner_text().lower()
                                with Store(workspace).connect() as db:
                                    row = db.execute('SELECT note,revision FROM reviews WHERE study_id=? AND position=?',
                                                     (identity['study'], identity['position'])).fetchone()
                                    count = db.execute('SELECT COUNT(*) FROM review_events WHERE study_id=? AND position=?',
                                                       (identity['study'], identity['position'])).fetchone()[0]
                                assert row['note'] == note and row['revision'] == identity['revision'] + 1
                                assert count == row['revision'], 'Refresh caused duplicate review events'
                                if action == 'close':
                                    assert page.evaluate("window.capsuleDesktopClose('poll','generated-old')") == 'close'
                                    assert page.evaluate("window.capsuleDesktopClose('abort','generated-old')") == 'cancel'
                                # Recovery permits editing and another close attempt. Neither
                                # a late old nonce nor a stale response may consume this draft.
                                page.locator('#reviewNote').fill('Second unsaved generated draft')
                                snapshot_js = '''({note:document.getElementById('reviewNote').value,
                                    status:document.getElementById('saveStatus').textContent,
                                    dirty:state.dirty,revision:state.frame.review.revision,
                                    saved:state.savedPositions,studies:state.studies,
                                    activity:document.getElementById('reviewActivity').textContent})'''
                                recovered = page.evaluate(snapshot_js)
                                stale = {'saved_entry_positions': 999, 'frame_count': 999,
                                         'no_entry_positions': 0, 'annotated_positions': 999}
                                for route in pending:
                                    try:
                                        route.fulfill(status=200, content_type='application/json',
                                                      body=json.dumps(stale if endpoint == 'review-activity' else []))
                                    except Exception:
                                        pass  # Chromium may already have cancelled the request.
                                pending.clear()
                                page.wait_for_timeout(100)  # Allow any delivered late callback to run.
                                assert page.evaluate(snapshot_js) == recovered, 'Late refresh changed recovered state'
                                assert page.evaluate("window.capsuleDesktopClose('request','generated-new')") == 'pending'
                                assert page.evaluate("window.capsuleDesktopClose('consume','generated-old')") == 'cancel'
                                assert page.evaluate('state.dirty') is True
                                page.locator('#draftCloseCancel').click()
                                assert page.evaluate("window.capsuleDesktopClose('poll','generated-new')") == 'cancel'
                                page.unroute(origin + path)
                                page.locator('#saveBtn').click()
                                wait(page, f"!state.saving && !state.dirty && state.frame.review.revision === {identity['revision'] + 2}")
                                with Store(workspace).connect() as db:
                                    row = db.execute('SELECT note,revision FROM reviews WHERE study_id=? AND position=?',
                                                     (identity['study'], identity['position'])).fetchone()
                                    count = db.execute('SELECT COUNT(*) FROM review_events WHERE study_id=? AND position=?',
                                                       (identity['study'], identity['position'])).fetchone()[0]
                                assert row['note'] == 'Second unsaved generated draft'
                                assert row['revision'] == identity['revision'] + 2 and count == row['revision']
                                checks.append(label)
                                print('PASS', label, flush=True)
                            except Exception as exc:
                                snapshot = page.evaluate('({saving:state.saving,dirty:state.dirty,revision:state.frame?.review.revision,notice:document.getElementById("notice").textContent,dialog:document.querySelector("dialog[open]")?.id})')
                                failures.append({'case': label, 'error': repr(exc), 'state': snapshot})
                                print('FAIL', label, repr(exc), snapshot, flush=True)
                            finally:
                                for route in pending:
                                    try:
                                        route.abort()
                                    except Exception:
                                        pass
                                page.close()
                    for fault, action in (('server', 'save'), ('timeout', 'close')):
                        page = browser.new_page()
                        pending = []
                        label = f'{action}: unconfirmed PUT ({fault})'
                        try:
                            page.goto(origin)
                            wait(page, 'state.frame !== null && !state.switching && !state.busy')
                            note = 'Generated unsaved failure draft: ' + label
                            page.locator('#reviewNote').fill(note)
                            identity = page.evaluate('({study:state.study.id, position:state.frame.position, revision:state.frame.review.revision})')
                            path = f"/api/studies/{identity['study']}/frames/{identity['position']}/review"
                            if fault == 'server':
                                page.route(origin + path, lambda route: route.fulfill(
                                    status=500, content_type='application/json',
                                    body=json.dumps({'detail': 'Generated save failure'})))
                            else:
                                page.route(origin + path, lambda route: pending.append(route))
                            if action == 'close':
                                assert page.evaluate("window.capsuleDesktopClose('request','generated-failed')") == 'pending'
                                page.locator('#draftCloseSave').click()
                            else:
                                page.locator('#saveBtn').click()
                            wait(page, "!state.saving && document.getElementById('saveStatus').textContent === 'Not saved'", seconds=12)
                            assert page.evaluate('state.dirty') is True
                            assert page.evaluate('state.frame.review.revision') == identity['revision']
                            assert page.locator('#reviewNote').input_value() == note
                            with Store(workspace).connect() as db:
                                row = db.execute('SELECT note,revision FROM reviews WHERE study_id=? AND position=?',
                                                 (identity['study'], identity['position'])).fetchone()
                                count = db.execute('SELECT COUNT(*) FROM review_events WHERE study_id=? AND position=?',
                                                   (identity['study'], identity['position'])).fetchone()[0]
                            assert row['note'] != note and row['revision'] == identity['revision']
                            assert count == identity['revision'], 'Unconfirmed PUT added a review event'
                            if action == 'close':
                                assert page.evaluate("window.capsuleDesktopClose('poll','generated-failed')") == 'pending'
                                assert page.locator('#draftCloseDialog').is_visible()
                                page.locator('#draftCloseCancel').click()
                                assert page.evaluate("window.capsuleDesktopClose('poll','generated-failed')") == 'cancel'
                            assert page.locator('#reviewNote').is_enabled()
                            checks.append(label)
                            print('PASS', label, flush=True)
                        except Exception as exc:
                            failures.append({'case': label, 'error': repr(exc)})
                            print('FAIL', label, repr(exc), flush=True)
                        finally:
                            for route in pending:
                                try:
                                    route.abort()
                                except Exception:
                                    pass
                            page.close()
                    browser.close()
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
    print(json.dumps({'checks': checks, 'failures': failures}, indent=2))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
