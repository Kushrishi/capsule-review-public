"""Exercise the real UI over localhost, with optional in-process delivery.

The in-process option replaces browser networking with FastAPI TestClient and
does not verify localhost transport or the security policy of a real origin.
"""
from pathlib import Path
import argparse, json, socket, subprocess, sys, time, zipfile, tempfile
from playwright.sync_api import sync_playwright
from fastapi.testclient import TestClient
from capsule_review.app import create_app
from tests.browser.controls import choose_more, open_sections

parser=argparse.ArgumentParser(description='Exercise the viewer, persisted review and illustrated export.')
parser.add_argument('--transport', choices=['localhost','in-process'], default='localhost')
parser.add_argument('--with-test-model', action='store_true', help='Train geometric fixtures and exercise local inference; not medical validation')
parser.add_argument('--browser', help='Optional Chromium executable; otherwise use Playwright Chromium')
parser.add_argument('--output', type=Path, default=Path('test-results/browser'))
args=parser.parse_args()
out=args.output.resolve(); out.mkdir(parents=True,exist_ok=True)
workspace=Path(tempfile.mkdtemp(prefix='capsule-browser-'))
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
origin=f'http://127.0.0.1:{port}'
server=None
if args.transport == 'localhost':
    log=(out/'server.log').open('w')
    server=subprocess.Popen([sys.executable,'-m','capsule_review.cli','--data-dir',str(workspace),'serve','--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
    import urllib.request
    for _ in range(100):
        try:
            urllib.request.urlopen(origin+'/api/config',timeout=1).close(); break
        except OSError: time.sleep(.1)
    else:
        server.terminate(); raise RuntimeError('The local server did not start. See server.log.')
    import atexit
    atexit.register(server.terminate)

app=create_app(workspace)
client=TestClient(app,base_url=origin)
errors=[]

def wait_for_js(page, expression, timeout_ms=6000):
    """CSP-safe polling for the existing browser predicates.

    Playwright 1.56 may run wait_for_function in the page's CSP-controlled
    context. Its evaluate API uses the browser automation execution context.
    """
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        if page.evaluate(expression):
            return
        if time.monotonic() >= deadline:
            raise AssertionError(f'Browser predicate timed out: {expression}')
        time.sleep(.05)

class Checks(list):
    def append(self, value):
        super().append(value); print('PASS', value, flush=True)
checks=Checks()
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=args.browser,headless=True,args=['--no-sandbox'])
    context=browser.new_context(viewport={'width':1440,'height':1050},accept_downloads=True)
    context.set_default_timeout(6000)
    def route_to_api(route):
        req=route.request
        path=req.url.removeprefix(origin)
        # about:blank is a different origin; this is explicitly a test transport.
        heads={k:v for k,v in req.headers.items() if k not in ('host','origin','referer','content-length')}
        if req.method=='OPTIONS':
            route.fulfill(status=204,headers={'access-control-allow-origin':'*','access-control-allow-methods':'GET,POST,PUT','access-control-allow-headers':'*'});return
        response=client.request(req.method,path,headers=heads,content=req.post_data_buffer)
        if response.status_code >= 400: print('API FAILURE',req.method,path,response.status_code,response.text[:400],flush=True)
        h={k:v for k,v in response.headers.items() if k not in ('content-length','content-encoding')}
        h['access-control-allow-origin']='*'
        route.fulfill(status=response.status_code,headers=h,body=response.content)
    if args.transport == 'in-process': context.route(origin+'/**',route_to_api)
    def open_app():
        page=context.new_page()
        page.on('pageerror',lambda exc:errors.append(str(exc)))
        if args.transport == 'in-process':
            # Playwright's intercepted postData omits file bytes from native multipart
            # requests. Serialize with the browser's Request API for this test transport.
            page.evaluate("""() => {
              const nativeFetch = window.fetch.bind(window);
              window.fetch = async (url, options = {}) => {
                if (options.body instanceof FormData) {
                  const request = new Request(new URL(url, document.baseURI), options);
                  const body = await request.arrayBuffer();
                  return nativeFetch(url, {...options, body, headers: request.headers});
                }
                return nativeFetch(url, options);
              };
            }""")
            page.set_content(client.get('/').text.replace('<head>',f'<head><base href="{origin}/">'))
        else:
            page.goto(origin+'/')
        wait_for_js(page, "document.getElementById('version').textContent.startsWith('v')")
        return page
    page=open_app()
    # Real browser renders the results explorer under the same strict CSP
    # that blocks inline scripts/styles. Browser smoke must catch regressions.
    results_page=context.new_page()
    results_page.on('pageerror',lambda exc:errors.append('Results explorer: '+str(exc)))
    results_page.goto(origin+'/static/locked-results.html')
    wait_for_js(results_page, "document.getElementById('uniformRecall').textContent === '50.62%'")
    assert results_page.locator('#caseRows tr').count() == 10
    assert '−1.27' in results_page.locator('.disclosure').inner_text()
    results_page.locator('#budget').select_option('25')
    wait_for_js(results_page, "document.getElementById('uniformRecall').textContent === '72.16%'")
    assert 'secondary' in results_page.locator('#budgetStatus').inner_text().lower()
    results_page.locator('#method').select_option('score')
    wait_for_js(results_page, "document.getElementById('policyName').textContent === 'Highest model scores'")
    results_page.close()
    checks.append('Strict-CSP browser renders locked public aggregates and interactive policy comparisons')
    page.screenshot(path=str(out/'empty-state.png'),full_page=True)
    page.get_by_role('button',name='Open test sequence').click()
    page.wait_for_selector('#syntheticBanner',state='visible')
    wait_for_js(page, "document.getElementById('studyCount').textContent === '1'")
    wait_for_js(page, "document.getElementById('frameImage').complete && document.getElementById('frameImage').naturalWidth > 0")
    assert '24' in page.locator('#frameCounter').inner_text()
    wait_for_js(page, "document.getElementById('reviewActivity').textContent.includes('0 of 24 imported frames')")
    assert page.locator('#syntheticGuide').is_visible()
    assert page.get_by_role('button', name='Use as reviewer label').count() == 0
    page.get_by_role('button', name='Compare six-image queues').click()
    assert page.locator('#priorityBuild').is_visible()  # its section opens by itself
    open_sections(page)
    assert 'Generated ranking example (not AI)' in page.locator('#predictions').inner_text()
    wait_for_js(page, "document.getElementById('prioritySelected').textContent === '6 selected'")
    wait_for_js(page, "document.querySelectorAll('#priorityComparison tbody tr').length === 6")
    assert 'deterministic generated examples' in page.locator('#prioritySummary').inner_text().lower()
    assert 'Generated example' in page.locator('#priorityItems').inner_text()
    # A real Chromium UI test of the fifth, explicitly experimental method.
    page.locator('#priorityMethod').select_option('score_guarded')
    page.get_by_role('button', name='Build review queue', exact=True).click()
    wait_for_js(page, "document.getElementById('prioritySelected').textContent === '6 selected'")
    wait_for_js(page, "document.getElementById('priorityComparison').textContent.includes('uniform-gap guarded')")
    assert page.locator('#priorityItems button').count() == 6
    assert not page.locator('#bookmark').is_checked()
    assert '0 of 24 imported frames' in page.locator('#reviewActivity').inner_text()
    checks.append('Browser executes exploratory guarded policy without changing reviewer labels')
    assert page.locator('#reviewNote').input_value() == ''
    assert not page.locator('#bookmark').is_checked()
    page.screenshot(path=str(out/'synthetic-queue-demo.png'),full_page=True)
    # At this supported width the review panel sits below the viewer, so the
    # complete comparison table fits without horizontal scrolling.
    page.locator('#toast').wait_for(state='hidden')
    page.locator('#priorityComparisonSection').screenshot(path=str(out/'synthetic-policy-comparison.png'))
    checks.append('Generated nonmedical scores enable six exact-K policies without an AI model')
    assert page.locator('.timeline-caption').inner_text().count('not acquisition timing') == 1
    # Consecutive source numbers: the notes under the frame start folded.
    assert not page.locator('#reviewMode').is_visible()
    page.locator('#aboutExam > summary').click()
    assert page.locator('#reviewMode').is_visible()
    assert 'unrestricted image access' in page.locator('#reviewMode').inner_text()
    assert 'not a locked image-exposure session' in page.locator('#reviewMode').inner_text()
    assert page.get_by_label('Queue size (1–all imported images)', exact=True).count() == 1
    selected = page.evaluate('state.priorityData.items.map(item => item.position)')
    page.locator('#filmstrip').scroll_into_view_if_needed()
    wait_for_js(page, "Array.from(document.querySelectorAll('#filmstrip button')).some(b => !state.priorityData.items.some(x => x.position === Number(b.dataset.position)) && b.querySelector('img').complete && b.querySelector('img').naturalWidth > 0)")
    omitted = page.evaluate('state.priorityData.largest_unselected_span.inspect_position')
    assert omitted not in selected
    page.locator('#priorityComparison tr.comparison-active button').click()
    wait_for_js(page, f"state.frame.position === {omitted} && !document.getElementById('jumpInput').disabled && document.getElementById('frameImage').complete")
    assert page.locator('#reviewNote').input_value() == ''
    assert not page.locator('#bookmark').is_checked()
    page.locator('#jumpInput').fill('1'); page.locator('#jumpInput').press('Tab')
    wait_for_js(page, "state.frame.position === 0 && !document.getElementById('jumpInput').disabled")
    checks.append('Exploratory mode labels unrestricted access; omitted images decode without creating findings')
    # Import a complete synthetic detector run through the actual file control.
    from tests.detection_fixture import fixture
    demo_study = client.get('/api/studies').json()[0]
    generated = fixture(app.state.store, demo_study['id'])
    page.locator('#detectionFile').set_input_files({'name':'generated-detections.json', 'mimeType':'application/json', 'buffer':json.dumps(generated).encode()})
    wait_for_js(page, "document.getElementById('detectionStatus').textContent.includes('1 model suggestion')")
    assert page.locator('#detectionOverlay rect').count() == 1
    assert 'Generated fixture' in page.locator('#detectionStatus').inner_text()
    assert 'does not independently verify model execution' in page.locator('#detectionTrust').inner_text()
    assert page.get_by_text('Imported provenance claims', exact=True).count() == 1
    page.locator('#detectionCategory').select_option('0')
    wait_for_js(page, "document.getElementById('detectionOverlay').children.length === 0")
    page.locator('#nextDetection').click()
    wait_for_js(page, "document.getElementById('jumpInput').value === '3'")
    wait_for_js(page, "document.getElementById('detectionOverlay').children.length === 1")
    assert 'angiodysplasia' in page.locator('#detectionBoxes').inner_text()
    geometry = page.evaluate("""() => {
      const image=document.getElementById('frameImage').getBoundingClientRect();
      const box=document.querySelector('#detectionOverlay rect').getBoundingClientRect();
      return {x:(box.left-image.left)/image.width,y:(box.top-image.top)/image.height,w:box.width/image.width,h:box.height/image.height};
    }""")
    assert abs(geometry['x']-.1)<.005 and abs(geometry['y']-.2)<.005
    assert abs(geometry['w']-.6)<.005 and abs(geometry['h']-.6)<.005
    page.locator('#zoomBtn').click()
    wait_for_js(page, "document.getElementById('imageStage').classList.contains('zoomed')")
    page.locator('#zoomBtn').click()
    page.locator('#detectionCategory').select_option('7')
    page.locator('#nextDetection').click()
    wait_for_js(page, "document.getElementById('jumpInput').value === '1'")
    wait_for_js(page, "document.getElementById('detectionBoxes').textContent.includes('bleeding')")
    page.locator('#detectionCategory').select_option('')
    assert page.locator('#reviewNote').input_value() == ''
    assert not page.locator('#bookmark').is_checked()
    checks.append('Detector import, class filtering, aligned boxes and navigation preserve human review')
    page.locator('#reviewLabel').fill('Navigation check')
    page.locator('#reviewNote').fill('Software test: verify this frame, save the note, and reopen the review.')
    page.get_by_role('button',name='Save review',exact=True).click()
    wait_for_js(page, "document.getElementById('saveStatus').textContent === 'Saved' && document.getElementById('savedCount').textContent === '1'")
    wait_for_js(page, "document.getElementById('reviewActivity').textContent.includes('1 of 24 imported frames')")
    page.get_by_label('Next frame',exact=True).click()
    wait_for_js(page, "document.getElementById('jumpInput').value === '2'")
    page.get_by_label('Bookmark this frame').check()
    wait_for_js(page, "document.getElementById('saveStatus').textContent === 'Saved' && document.getElementById('savedCount').textContent === '2'")
    assert '2 of 24 imported images' in page.locator('#exportEvidenceSummary').text_content()
    wait_for_js(page, "document.getElementById('reviewActivity').textContent.includes('2 of 24 imported frames')")
    checks.append('Reviewer note and bookmark saved separately')
    page.locator('#reviewNote').fill('Draft saved automatically when navigating.')
    page.get_by_label('Next frame',exact=True).click()
    wait_for_js(page, "document.getElementById('jumpInput').value === '3'")
    page.get_by_label('Previous frame',exact=True).click()
    wait_for_js(page, "document.getElementById('jumpInput').value === '2'")
    assert page.locator('#reviewNote').input_value() == 'Draft saved automatically when navigating.'
    checks.append('Navigation saves the draft before leaving the frame')
    page.close();page=open_app()
    wait_for_js(page, "document.getElementById('jumpInput').value === '2'")
    open_sections(page)
    assert page.locator('#reviewNote').input_value() == 'Draft saved automatically when navigating.'
    assert page.locator('#bookmark').is_checked()
    checks.append('Closing and reopening the UI restores last frame and persisted notes')
    with page.expect_download() as event:
        page.get_by_role('button',name='Export review').click()
    export=out/'sample-review.zip'
    event.value.save_as(str(export))
    with zipfile.ZipFile(export) as archive:
        manifest=json.loads(archive.read('review.json'))
        assert manifest['synthetic'] is True and len(manifest['frames'])==2
        suggestions = manifest['model_suggestions']
        assert suggestions['status'] == 'MODEL_SUGGESTIONS_ONLY'
        assert suggestions['detection_runs'][0]['provenance'] == generated['provenance']
        assert [x['position'] for x in suggestions['detection_runs'][0]['frames']] == [0, 1]
        assert suggestions['prediction_runs'][0]['model']['name'] == 'Generated ranking example (not AI)'
        assert 'SYNTHETIC TEST SEQUENCE' in archive.read('review.html').decode()
        archive.extractall(out/'sample-review')
    checks.append('Export download contains two selected frames, illustrated HTML and JSON')
    offline = browser.new_context(offline=True)
    report = offline.new_page()
    report.goto((out / 'sample-review' / 'review.html').as_uri())
    wait_for_js(report, "Array.from(document.images).length === 2 && Array.from(document.images).every(image => image.complete && image.naturalWidth > 0)")
    assert 'SYNTHETIC TEST SEQUENCE' in report.locator('body').inner_text()
    assert 'Draft saved automatically when navigating.' in report.locator('body').inner_text()
    offline.close()
    checks.append('Generated illustrated export opens offline without a backend; it is not the interactive viewer')
    # The same 24-frame synthetic examination now supports a separate
    # reviewer-defined image interval with no automatic interior frame export.
    page.get_by_role('button', name='Mark start', exact=True).click()
    page.locator('#intervalNote').fill('Synthetic review span, not a lesion.')
    page.locator('#jumpInput').fill('4')
    page.locator('#jumpInput').press('Tab')
    wait_for_js(page, "document.getElementById('jumpInput').value === '4'")
    page.get_by_role('button', name='Save end', exact=True).click()
    wait_for_js(page, "document.getElementById('intervalCount').textContent === '1'")
    assert 'Imported frames 2–4' in page.locator('#intervals').inner_text()
    export_summary = page.locator('#exportEvidenceSummary').text_content()
    assert '3 of 24 imported images' in export_summary
    assert '1 marked-interval interior image is not selected' in export_summary
    choose_more(page, 'Verify evidence')
    wait_for_js(page, "document.getElementById('auditReport').textContent.includes('Export evidence verified locally: 3 of 24')")
    audit_summary = page.locator('#auditReport').inner_text()
    assert '1 imported image strictly inside marked intervals was NOT exported' in audit_summary
    assert 'not pathology detection' in audit_summary
    assert 'uniform' in audit_summary
    checks.append('Browser verifies real local ZIP/image hashes and shows honest omitted-interval evidence')
    with page.expect_download() as interval_export:
        page.get_by_role('button', name='Export review').click()
    interval_zip=out/'sample-interval-review.zip'
    interval_export.value.save_as(str(interval_zip))
    with zipfile.ZipFile(interval_zip) as archive:
        interval_manifest=json.loads(archive.read('review.json'))
        assert [x['position'] for x in interval_manifest['frames']] == [0,1,3]
        assert len(interval_manifest['intervals']) == 1
        assert interval_manifest['intervals'][0]['note'] == 'Synthetic review span, not a lesion.'
        assert all('frame_000002.png' not in name for name in archive.namelist())
        assert 'Interior images were not automatically reviewed' in archive.read('review.html').decode()
    checks.append('Browser saves a marked interval and exports only its boundary images')
    assert 'optional full-span archive would retain 4 imported images' in page.locator('#exportEvidenceSummary').text_content().lower()
    page.once('dialog', lambda dialog: dialog.accept())
    with page.expect_download() as full_span_download:
        choose_more(page, 'Export full spans')
    full_span_path = out/'full-span-evidence.zip'
    full_span_download.value.save_as(str(full_span_path))
    with zipfile.ZipFile(full_span_path) as full_span_zip:
        full_span_record = json.loads(full_span_zip.read('evidence.json'))
        assert full_span_record['kind'] == 'full-imported-span-evidence'
        assert [item['position'] for item in full_span_record['frames']] == [0, 1, 2, 3]
        retained = full_span_record['model_suggestions']['detection_runs'][0]
        assert retained['provenance'] == generated['provenance']
        assert [item['position'] for item in retained['frames']] == [0, 1, 2, 3]
        assert full_span_record['frames'][2]['reason']['marked_span_interior']
        assert 'images/frame_000002.png' in full_span_zip.namelist()
    checks.append('Browser offers distinct complete imported-span ZIP with its interior image')
    with page.expect_download() as saved_download:
        choose_more(page, 'Export saved images')
    saved_path = out/'saved-image-evidence.zip'
    saved_download.value.save_as(str(saved_path))
    from capsule_review.full_span_evidence import verify_saved_evidence
    assert verify_saved_evidence(saved_path, client.get('/api/studies/' + page.evaluate('state.study.id') + '/manifest').json())['exported_images'] == 2
    with zipfile.ZipFile(saved_path) as archive:
        record = json.loads(archive.read('evidence.json'))
        assert [f['position'] for f in record['frames']] == [0, 1]
        assert len(record['intervals']) == 1
        assert record['model_suggestions']['detection_runs'][0]['provenance'] == generated['provenance']
    checks.append('Browser downloads only saved images with verified provenance, without interval expansion')
    page.close();page=open_app()
    wait_for_js(page, "document.getElementById('intervalCount').textContent === '1'")
    open_sections(page)
    page.once('dialog', lambda dialog: dialog.accept())
    page.get_by_role('button', name='Remove interval 2 to 4').click()
    wait_for_js(page, "document.getElementById('intervalCount').textContent === '0'")
    assert '2 of 24 imported images' in page.locator('#exportEvidenceSummary').text_content()
    assert page.locator('#auditReport').is_hidden()
    checks.append('Marked intervals persist across reopening and can be removed')
    page.locator('#jumpInput').fill('2')
    page.locator('#jumpInput').press('Tab')
    wait_for_js(page, "document.getElementById('frameCounter').textContent.startsWith('Frame 2 /') && !state.busy && !document.getElementById('nextBtn').disabled")
    page.locator('#reviewNote').focus();before=page.locator('#jumpInput').input_value()
    page.keyboard.press('ArrowRight');assert page.locator('#jumpInput').input_value()==before
    checks.append('Frame shortcuts do not override text editing')
    # Explicitly focus the keyboard-navigable main panel. Clicking a non-focusable
    # text span does not reliably move focus away from an input across browsers.
    page.locator('#viewer').focus()
    wait_for_js(page, "document.getElementById('jumpInput').value === '2' && !state.busy && !document.getElementById('nextBtn').disabled")
    # Keep a generated detection response pending after the frame number changes.
    # A further step pressed meanwhile is queued, not dropped, and applied only
    # after the pending frame has finished rendering.
    held_detections = []
    def hold_navigation_detection(route):
        held_detections.append(route)
    detection_route = '**/detections/*?position=2'
    page.route(detection_route, hold_navigation_detection)
    page.keyboard.press('ArrowRight')
    wait_for_js(page, "document.getElementById('jumpInput').value === '3' && state.busy")
    deadline = time.monotonic() + 6
    while not held_detections and time.monotonic() < deadline:
        page.wait_for_timeout(50)
    assert held_detections, 'Navigation detection response was not intercepted'
    assert page.locator('#jumpInput').is_disabled(), 'Frame editing became available before rendering finished'
    page.keyboard.press('ArrowRight')
    assert page.locator('#jumpInput').input_value() == '3'
    assert page.evaluate('state.queuedTarget') == 3, 'A step pressed during rendering was dropped'
    # Genuine browser input: no synthetic dispatchEvent KeyboardEvent proof.
    page.locator('#helpBtn').focus(); page.keyboard.press('Space')
    wait_for_js(page, "document.getElementById('helpDialog').open")
    assert page.evaluate('state.playing') is False
    assert page.locator('#jumpInput').input_value() == '3'
    page.get_by_label('Close help').focus(); page.keyboard.press('Enter')
    wait_for_js(page, "!document.getElementById('helpDialog').open")
    held_detections[0].continue_()
    page.unroute(detection_route, hold_navigation_detection)
    wait_for_js(page, "document.getElementById('jumpInput').value === '4' && !state.busy && state.queuedTarget === null && !document.getElementById('nextBtn').disabled")
    checks.append('Keyboard frame navigation works')
    current_study_id = page.evaluate('state.study.id')
    assert client.get(f'/api/studies/{current_study_id}').json()['last_position'] == 3
    page.locator('#nextBtn').focus(); page.keyboard.press('Enter')
    wait_for_js(page, "document.getElementById('jumpInput').value === '5' && !state.busy")
    page.locator('#prevBtn').focus(); page.keyboard.press('Enter')
    wait_for_js(page, "document.getElementById('jumpInput').value === '4' && !state.busy")
    page.locator('#nextBtn').focus(); page.keyboard.press('ArrowRight')
    wait_for_js(page, "document.getElementById('jumpInput').value === '5' && !state.busy")
    page.locator('#nextBtn').focus(); page.keyboard.press('Home')
    wait_for_js(page, "document.getElementById('jumpInput').value === '1' && !state.busy")
    page.locator('#viewer').focus(); page.keyboard.press('PageDown')
    wait_for_js(page, "document.getElementById('jumpInput').value === '11' && !state.busy")
    page.keyboard.press('End')
    wait_for_js(page, "document.getElementById('jumpInput').value === '24' && !state.busy")
    for _ in range(5): page.keyboard.press('PageUp')
    wait_for_js(page, "document.getElementById('jumpInput').value === '1' && !state.busy && state.queuedTarget === null")
    for _ in range(3): page.locator('#nextBtn').click(no_wait_after=True)
    wait_for_js(page, "document.getElementById('jumpInput').value === '4' && !state.busy && state.queuedTarget === null")
    assert client.get(f'/api/studies/{current_study_id}').json()['last_position'] == 3
    checks.append('Steps during delayed rendering are queued; Home/End, Page Up/Down and quick repeated Next clicks all land')
    # The desktop shell may overwrite the whole notice text; later errors must still show.
    page.evaluate("document.getElementById('notice').textContent = 'Generated shell message'; fail(new Error('Generated later error'))")
    assert page.locator('#noticeText').inner_text() == 'Generated later error'
    page.get_by_role('button', name='Dismiss', exact=True).click()
    assert page.locator('#notice').is_hidden()
    checks.append('Errors still show and can be dismissed after the shell rewrites the notice')
    page.locator('a.research-link').focus(); page.keyboard.press('Space')
    assert page.evaluate('state.playing') is False
    page.keyboard.press('Enter')
    page.wait_for_url('**/static/locked-results.html')
    page.go_back()
    wait_for_js(page, "state.frame && state.frame.position === 3 && !state.busy")
    page.locator('#reviewNote').fill('Keyboard save fixture')
    page.keyboard.press('Control+s')
    wait_for_js(page, "!state.dirty && !state.saving && document.getElementById('saveStatus').textContent === 'Saved'")
    page.locator('#imageStage').focus(); page.keyboard.press('b')
    wait_for_js(page, "document.getElementById('bookmark').checked && !state.saving")
    page.locator('#imageStage').focus(); page.keyboard.press('Space')
    wait_for_js(page, "state.playing && !state.busy")
    page.keyboard.press('Space')
    assert page.evaluate('state.playing') is False
    checks.append('Real Chromium keys preserve button/link/dialog activation, viewer keys and Ctrl+S')
    page.locator('#jumpInput').fill('24');page.locator('#jumpInput').press('Tab')
    wait_for_js(page, "document.getElementById('frameCounter').textContent.startsWith('Frame 24')")
    assert page.locator('#nextBtn').is_disabled();checks.append('End of sequence disables next-frame control')
    page.get_by_role('button',name='Help',exact=True).click();assert page.locator('#helpDialog').is_visible()
    page.get_by_label('Close help').click();checks.append('Help dialog opens and closes')
    page.get_by_role('button',name='Import frames',exact=True).click()
    frame_dir=workspace/'images'/manifest['study']['id']
    page.locator('#fileInput').set_input_files([str(frame_dir/'0.png'),str(frame_dir/'1.png')])
    page.locator('#importTitle').fill('Upload test - generated fixtures')
    page.locator('#importSource').fill('Non-medical synthetic frames for software testing')
    page.get_by_role('button',name='Import locally',exact=True).click()
    wait_for_js(page, "document.getElementById('studyTitle').textContent === 'Upload test - generated fixtures' && document.getElementById('studyCount').textContent === '2'")
    assert '/ 2' in page.locator('#frameCounter').inner_text();checks.append(f'UI image import succeeds using {args.transport} transport')
    page.get_by_role('button',name='Open test sequence').click()
    page.wait_for_selector('#syntheticBanner',state='visible')
    page.locator('#jumpInput').fill('2');page.locator('#jumpInput').press('Tab')
    wait_for_js(page, "document.getElementById('frameCounter').textContent.startsWith('Frame 2 /')")
    for width in [320,390,768,1440]:
        page.set_viewport_size({'width':width,'height':1000})
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),width
    checks.append('No horizontal page overflow at 320, 390, 768 and 1440 pixels')
    page.locator('#toast').wait_for(state='hidden')
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(out/'viewer-mobile.png'),full_page=True)
    page.set_viewport_size({'width':1440,'height':1050})
    wait_for_js(page, "document.getElementById('frameImage').complete")
    page.screenshot(path=str(out/'viewer-desktop.png'),full_page=True)
    # Exercise the live browser's common-index-stride and outlier warnings with
    # synthetic, local-only PNGs. No real medical source is needed for CI.
    from capsule_review.importer import import_sources
    fixture_bytes = (frame_dir/'0.png').read_bytes()
    import_sources(app.state.store,
        ((f'frame_{index:06d}.PNG', fixture_bytes) for index in (5, 10, 15, 90, 95)),
        title='Synthetic source stride', source='Nonclinical source-index test', synthetic=True)
    page.close(); page = open_app()
    page.get_by_role('button', name='Synthetic source stride', exact=False).click()
    wait_for_js(page, "document.getElementById('sourceContinuity').textContent.includes('common index step +5')")
    summary = page.locator('#sourceContinuity').inner_text()
    assert '1 differently spaced pair' in summary
    assert page.locator('#sourceContinuity').is_visible()  # opens by itself when numbers skip
    checks.append('Browser distinguishes the common +5 source stride from one outlier')
    page.locator('#jumpInput').fill('4')
    page.locator('#jumpInput').press('Tab')
    wait_for_js(page, "document.getElementById('sourceStep').textContent.includes('Unusual source-index step')")
    assert '#15 to #90' in page.locator('#sourceStep').inner_text()
    page.locator('#jumpInput').fill('3')
    page.locator('#jumpInput').press('Tab')
    wait_for_js(page, "document.getElementById('jumpInput').value === '3' && document.getElementById('sourceStep').hidden")
    checks.append('Browser flags the exceptional source step without warning at each regular +5 step')
    # Imported deterministic suggestions exercise editing without training a
    # model or using medical images. A delayed save must lock every label action.
    wait_for_js(page, "!state.busy && !state.switching && !state.saving")
    current_id = page.evaluate('state.study.id')
    current_manifest = client.get('/api/studies/' + current_id + '/manifest').json()
    copy_fixture = {
        'schema_version': 1, 'study_id': current_id,
        'model': {'name': 'Generated label-copy fixture (not AI)', 'version': 'fixture-1',
                  'run_id': 'label-copy-fixture'},
        'predictions': [{'position': frame['position'], 'image_sha256': frame['source_sha256'],
                         'label': 'Fixture label', 'score': 0.5}
                        for frame in current_manifest['frames']],
    }
    page.locator('#predictionFile').set_input_files({
        'name': 'label-copy-fixture.json', 'mimeType': 'application/json',
        'buffer': json.dumps(copy_fixture).encode(),
    })
    wait_for_js(page, "!state.modelBusy && !state.busy && document.querySelector('#predictions button')")
    open_sections(page)
    copy_label = page.get_by_role('button', name='Use as reviewer label', exact=True)
    page.locator('#reviewLabel').fill('Label submitted before response')
    held_saves = []
    def hold_save(route):
        held_saves.append(route)
    page.route('**/frames/*/review', hold_save)
    page.locator('#saveBtn').click()
    wait_for_js(page, 'state.saving')
    assert copy_label.is_disabled()
    # A disabled native button ignores activation and cannot alter the payload
    # after the PUT has been captured. Real editing resumes after acknowledgement.
    copy_label.evaluate('(button) => button.click()')
    assert page.locator('#reviewLabel').input_value() == 'Label submitted before response'
    deadline = time.monotonic() + 6
    while not held_saves and time.monotonic() < deadline:
        page.wait_for_timeout(50)
    assert held_saves, 'Review save was not intercepted'
    held_saves[0].continue_()
    page.unroute('**/frames/*/review', hold_save)
    wait_for_js(page, '!state.saving && !state.dirty')
    position = page.evaluate('state.frame.position')
    stored = client.get(f'/api/studies/{current_id}/frames/{position}').json()['review']
    assert stored['label'] == page.locator('#reviewLabel').input_value() == 'Label submitted before response'
    assert copy_label.is_enabled()
    copy_label.click()
    assert page.locator('#reviewLabel').input_value() == 'Fixture label'
    assert page.evaluate('state.dirty') is True
    page.locator('#saveBtn').click()
    wait_for_js(page, '!state.saving && !state.dirty')
    assert client.get(f'/api/studies/{current_id}/frames/{position}').json()['review']['label'] == 'Fixture label'
    checks.append('Prediction label actions stay locked during save and create a persisted draft after acknowledgement')
    held_frames = []
    def hold_frame(route):
        held_frames.append(route)
    next_frame = position + 1
    frame_route = f'**/frames/{next_frame}'
    page.route(frame_route, hold_frame)
    page.locator('#nextBtn').click()
    wait_for_js(page, 'state.busy')
    assert copy_label.is_disabled()
    copy_label.evaluate('(button) => button.click()')
    assert page.evaluate('state.dirty') is False
    deadline = time.monotonic() + 6
    while not held_frames and time.monotonic() < deadline:
        page.wait_for_timeout(50)
    assert held_frames, 'Frame navigation was not intercepted'
    held_frames[0].continue_()
    page.unroute(frame_route, hold_frame)
    wait_for_js(page, f'state.frame.position === {next_frame} && !state.busy')
    assert page.locator('#reviewLabel').input_value() == ''
    assert copy_label.is_enabled()
    assert client.get(f'/api/studies/{current_id}/frames/{position}').json()['review']['label'] == 'Fixture label'
    assert client.get(f'/api/studies/{current_id}/frames/{next_frame}').json()['review']['label'] == ''
    checks.append('Prediction label actions stay locked while switching frames and preserve each frame review')
    page.locator('#speed').select_option('1')
    page.locator('#playBtn').click()
    wait_for_js(page, 'state.playing && !state.busy')
    copy_label.click()
    assert page.evaluate('state.playing') is False
    assert page.evaluate('state.dirty') is True
    page.locator('#saveBtn').click()
    wait_for_js(page, '!state.saving && !state.dirty')
    checks.append('Applying a prediction label pauses playback for explicit review')
    if args.with_test_model:
        from tests.product.test_baseline_data import make_dataset
        from capsule_review.baseline_data import prepare_manifest
        from capsule_review.baseline import train, install_model
        from capsule_review.importer import import_sources
        images, labels = make_dataset(workspace / 'ml-fixtures')
        development = workspace / 'development.json'
        prepare_manifest(images, labels, development, validation_exams=[3],
                         classes=('stomach', 'colon'), data_kind='synthetic-test')
        trained = workspace / 'test-model'
        train(development, images, trained, epochs=2, batch_size=8, allow_synthetic_test=True)
        install_model(app.state.store, trained, allow_synthetic_test=True)
        heldout = import_sources(app.state.store,
            ((p.name, p.read_bytes()) for p in sorted((images / '003').glob('*.PNG'))),
            title='ML integration test — NOT MEDICAL', source='Geometric software-test patterns', synthetic=True)
        page.close(); page = open_app()
        page.get_by_role('button', name='ML integration test — NOT MEDICAL', exact=False).click()
        open_sections(page)
        page.wait_for_selector('#localModelControls', state='visible')
        assert 'Software-test model' in page.locator('#localModel').inner_text()
        page.locator('#reviewNote').fill('Keep this note when the local test model runs.')
        page.get_by_role('button', name='Save review', exact=True).click()
        wait_for_js(page, "document.getElementById('saveStatus').textContent === 'Saved'")
        page.get_by_role('button', name='Run local model', exact=True).click()
        wait_for_js(page, "document.getElementById('predictions').textContent.includes('Software-test model')")
        assert page.locator('#syntheticBanner').is_visible()
        assert page.locator('#reviewNote').input_value() == 'Keep this note when the local test model runs.'
        assert not page.locator('#bookmark').is_checked()
        checks.append('Browser runs a genuinely trained software-test model on separate synthetic images')
        page.locator('#predictions details summary').first.click()
        assert 'uncalibrated' in page.locator('#predictions').inner_text()
        checks.append('Prediction meaning remains explicit and reviewer notes are not overwritten')
        page.close(); page = open_app()
        wait_for_js(page, "document.getElementById('predictions').textContent.includes('Software-test model')")
        open_sections(page)
        page.wait_for_selector('#localModelControls', state='visible')
        wait_for_js(page, "!document.getElementById('runModelBtn').disabled && document.getElementById('savedCount').textContent === '1'")
        checks.append('Local model predictions persist after closing and reopening the viewer')
        wait_for_js(page, "document.getElementById('prioritySource').options.length >= 1")
        assert page.locator('#priorityCount').input_value() == str(heldout['frame_count'])
        page.locator('#priorityCount').fill('3')
        page.locator('#priorityMethod').select_option('score_diverse')
        page.get_by_role('button', name='Build review queue', exact=True).click()
        wait_for_js(page, "document.getElementById('prioritySelected').textContent === '3 selected'")
        assert page.locator('#priorityItems button').count() == 3
        message = page.locator('#prioritySummary').inner_text()
        assert '3 of ' in message and 'equal-K uniform' in message
        assert 'No pathology labels were consulted' in message
        page.locator('#priorityItems button').first.click()
        wait_for_js(page, "document.getElementById('frameImage').complete && document.getElementById('frameImage').naturalWidth > 0")
        assert page.locator('#savedCount').inner_text() == '1'
        checks.append('Browser builds scored, chronology-diverse exact-K queue; navigation preserves human review')
        wait_for_js(page, "document.querySelectorAll('#priorityComparison tbody tr').length === 6")
        assert 'Highest model scores' in page.locator('#priorityComparison').inner_text()
        assert 'Uniform baseline' in page.locator('#priorityComparison').inner_text()
        assert '3 of ' in page.locator('#priorityComparison').inner_text()
        inspectable = page.locator('#priorityComparison button')
        if inspectable.count():
            inspectable.first.click()
            wait_for_js(page, "document.getElementById('frameImage').complete && document.getElementById('frameImage').naturalWidth > 0")
            assert page.locator('#savedCount').inner_text() == '1'
        checks.append('Six equal-K policy gap comparisons render; omitted image inspection preserves reviews')
        page.locator('#priorityMethod').select_option('uniform')
        page.get_by_role('button', name='Build review queue', exact=True).click()
        wait_for_js(page, "document.getElementById('prioritySelected').textContent === '3 selected'")
        assert 'No pathology labels were consulted' in page.locator('#prioritySummary').inner_text()
        checks.append('Browser offers independent equal-budget uniform comparator without changing notes')
        page.set_viewport_size({'width':1440,'height':1050})
        page.locator('#toast').wait_for(state='hidden')
        page.screenshot(path=str(out/'local-model-software-test.png'), full_page=True)
    assert not errors,errors
    checks.append('No JavaScript errors observed')
    browser.close()
result={'transport':args.transport, 'browser':args.browser or 'Playwright Chromium','checks':checks,'javascript_errors':errors}
(out/'browser-results.json').write_text(json.dumps(result,indent=2))
print(json.dumps({'passed':len(checks),'checks':checks},indent=2))

if server is not None:
    server.terminate(); server.wait(timeout=10)
