"""Mark landmarks, read section counts and per-section queue placement in Chromium.

Generated nonmedical images and example scores only. Landmarks are reviewer
labels; nothing here detects anatomy or evaluates clinical benefit.
"""
from __future__ import annotations

import argparse
import io
from pathlib import Path
import tempfile

from PIL import Image
from playwright.sync_api import sync_playwright

from capsule_review.anatomy import POSITION_LABELS, TESTED_POSITION_WEIGHTS
from capsule_review.importer import import_sources
from capsule_review.store import Store
from tests.browser.browser_project_roundtrip import open_page, ready_frame, server, wait_for
from tests.browser.controls import open_sections
from tests.product.test_project_api import checked


def go(page, position):
    page.locator('#jumpInput').fill(str(position + 1))
    page.locator('#jumpInput').press('Tab')
    wait_for(page, f"state.frame?.position === {position} && !state.busy")


def answer_until_done(page, place):
    """Answer each image like a reader who sees place(position); return the positions shown."""
    shown = []
    while True:
        wait_for(page, "crossing.step && crossing.step.looks === crossing.answers.length && "
                       "(crossing.step.look === null || !document.querySelector('#crossingPlaces button').disabled)")
        look = page.evaluate('crossing.step.look')
        if look is None:
            return shown
        shown.append(look)
        page.locator(f'#crossingPlaces [data-place="{place(look)}"]').click()


def reader_check(page, output):
    """Settle suggested crossings by answering images. The suggestions are images 13 and 31."""
    dialog = page.locator('#crossingDialog')
    page.get_by_role('button', name='Check Pylorus with a few images').click()
    wait_for(page, "!document.querySelector('#crossingPlaces button').disabled")
    for width, height, name in ((1440, 900, 'desktop'), (390, 844, 'phone')):
        page.set_viewport_size({'width': width, 'height': height})
        page.screenshot(path=str(output / f'reader-check-{name}.png'))
        assert dialog.evaluate('d => d.scrollWidth <= d.clientWidth')
    # One answer can be taken back. The suggestion is wrong here: the reader sees small bowel from image 11.
    page.locator('#crossingPlaces [data-place="unclear"]').click()
    wait_for(page, "crossing.step.looks === 1 && !document.getElementById('crossingUndo').disabled")
    page.locator('#crossingUndo').click()
    wait_for(page, 'crossing.step.looks === 0')
    shown = answer_until_done(page, lambda p: 'upper' if p < 10 else 'small')
    assert shown[0] == 11 and 9 in shown and 10 in shown, shown
    assert 'the small bowel starts at image 11' in page.locator('#crossingText').inner_text()
    wait_for(page, "[...document.querySelectorAll('#crossingImages img')].every(i => i.complete)")
    for width, height, name in ((1440, 900, 'desktop'), (390, 844, 'phone')):
        page.set_viewport_size({'width': width, 'height': height})
        page.screenshot(path=str(output / f'reader-check-settled-{name}.png'))
        assert dialog.evaluate('d => d.scrollWidth <= d.clientWidth')
    page.set_viewport_size({'width': 1100, 'height': 1050})
    # Nothing is saved until the reader marks it.
    assert page.locator('#anatomyStatus').inner_text() == 'None marked'
    page.locator('#crossingMark').click()
    wait_for(page, "document.getElementById('anatomyStatus').textContent === '1 of 3 marked'")
    wait_for(page, "!document.getElementById('crossingDialog').open && state.frame.position === 10")
    # A colon the capsule never reaches, and images nobody can place, leave nothing to mark.
    for place, words in ((lambda p: 'small', 'no colon to mark'), (lambda p: 'unclear', 'Nothing is marked')):
        page.get_by_role('button', name='Check Ileocaecal valve with a few images').click()
        answer_until_done(page, place)
        assert words in page.locator('#crossingText').inner_text()
        assert page.locator('#crossingMark').is_hidden()
        page.get_by_role('button', name='Close without marking').click()
    assert page.locator('#anatomyStatus').inner_text() == '1 of 3 marked'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Optional Chromium executable')
    parser.add_argument('--output', type=Path, default=Path('test-results/anatomy'))
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    errors = []
    with tempfile.TemporaryDirectory(prefix='capsule-anatomy-') as temporary:
        workspace = Path(temporary) / 'workspace'
        store = Store(workspace)
        sources = []
        for position in range(40):
            image = io.BytesIO()
            Image.new('RGB', (64, 48), (position * 6, 90, 120)).save(image, 'PNG')
            sources.append((f'frame_{position:04d}.png', image.getvalue()))
        study = import_sources(store, sources, title='Generated landmark example',
                               source='Generated nonmedical images and example scores', synthetic=True)
        with server(workspace, output / 'server.log') as (origin, client):
            token = checked(client.get('/api/config'))['token']
            frames = checked(client.get(f'/api/studies/{study["id"]}/manifest'))['frames']
            checked(client.post(f'/api/studies/{study["id"]}/predictions',
                headers={'X-Review-Token': token}, json={
                    'schema_version': 1, 'study_id': study['id'],
                    'model': {'name': 'Generated ranking example (not AI)', 'version': '1',
                              'run_id': 'anatomy-generated-v1',
                              'description': 'Generated scores concentrated before the pylorus.'},
                    'predictions': [{'position': f['position'], 'image_sha256': f['source_sha256'],
                                     'label': 'generated-score',
                                     'score': .9 if 5 <= f['position'] < 10 else .1}
                                    for f in frames],
                }), 201)
            # Generated place scores that cross at images 13 and 31, beside the true marks at 11 and 35.
            place = [0 if p < 12 else 1 if p < 30 else 2 for p in range(40)]
            checked(client.post(f'/api/studies/{study["id"]}/predictions',
                headers={'X-Review-Token': token}, json={
                    'schema_version': 1, 'study_id': study['id'],
                    'model': {'name': 'Generated positions (not AI)', 'version': '1',
                              'run_id': 'position-generated-v1', 'description': 'Generated place scores.',
                              'weights_sha256': TESTED_POSITION_WEIGHTS},
                    'predictions': [{'position': f['position'], 'image_sha256': f['source_sha256'],
                                     'label': label, 'score': .4 if place[f['position']] == k else .3}
                                    for f in frames for k, label in enumerate(POSITION_LABELS)],
                }), 201)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=args.browser, headless=True,
                                                     args=['--no-sandbox'])
                try:
                    context = browser.new_context(viewport={'width': 1100, 'height': 1050})
                    page = open_page(context, origin, errors)
                    ready_frame(page, 0)
                    open_sections(page)
                    assert page.locator('#anatomyStatus').inner_text() == 'None marked'
                    assert 'The model is unsure about this examination.' in page.locator('#anatomySummary').inner_text()
                    page.locator('.anatomy-section').screenshot(path=str(output / 'anatomy-warning.png'))
                    # A suggestion takes the reader to the image and marks nothing.
                    page.get_by_role('button', name='Open suggested Pylorus at image 13').click()
                    wait_for(page, 'state.frame?.position === 12')
                    assert page.locator('#anatomyStatus').inner_text() == 'None marked'
                    assert page.locator('#reviewLabel').input_value() == ''
                    reader_check(page, output)
                    for position, button in ((2, '#markZline'), (10, '#markPylorus'), (34, '#markValve')):
                        go(page, position)
                        page.locator(button).click()
                        wait_for(page, f"document.getElementById('saveStatus').textContent === 'Saved' "
                                       f"&& document.getElementById('reviewLabel').value.startsWith('Landmark: ')")
                    wait_for(page, "document.getElementById('anatomyStatus').textContent === '3 of 3 marked'")
                    summary = page.locator('#anatomySummary').inner_text()
                    assert 'Stomach: 8 imported images' in summary, summary
                    assert 'Small bowel: 24 imported images (60.0% of the examination)' in summary, summary
                    assert 'Colon reached' in summary
                    assert page.locator('#anatomyBand').is_visible()
                    assert page.locator('#anatomyBand span').count() == 4
                    page.locator('.tertile-actions button', has_text='T2').click()
                    wait_for(page, 'state.frame?.position === 18')
                    page.locator('#priorityCount').fill('5')
                    page.locator('#priorityMethod').select_option('score')
                    page.locator('#priorityBuild').click()
                    wait_for(page, "document.querySelectorAll('#anatomyPlacement tbody tr').length === 6")
                    rows = {r.locator('th').inner_text(): [c.inner_text() for c in r.locator('td').all()]
                            for r in page.locator('#anatomyPlacement tbody tr').all()}
                    # Before Z-line, stomach, small bowel, colon, unplaced, longest small-bowel gap.
                    assert rows['Highest scores'] == ['0', '5', '0', '0', '0', '24'], rows
                    assert rows['Uniform'][2] == '3', rows
                    page.locator('.anatomy-section').screenshot(path=str(output / 'anatomy-panel.png'))
                    # Removing a landmark label is reflected immediately.
                    go(page, 34)
                    page.locator('#reviewLabel').fill('')
                    page.get_by_role('button', name='Save review', exact=True).click()
                    wait_for(page, "document.getElementById('anatomyStatus').textContent === '2 of 3 marked'")
                    assert 'not marked' in page.locator('#anatomySummary').inner_text()
                finally:
                    browser.close()
    if errors:
        raise AssertionError(errors)
    print('PASS landmarks, section counts, tertile navigation and queue placement in Chromium')


if __name__ == '__main__':
    main()
