"""Generated joint-choice example through the real browser and portable project.

The objective is a raw score sum under an ordinal omission constraint. No model
is run and no medical images, outcome labels or clinical benefits are involved.
"""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import tempfile
import zipfile

from PIL import Image
from playwright.sync_api import sync_playwright

from capsule_review.importer import import_sources
from capsule_review.store import Store
from tests.browser.browser_project_roundtrip import choose_package, open_page, ready_frame, server, wait_for
from tests.browser.controls import open_sections
from tests.product.test_project_api import checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Optional Chromium executable')
    parser.add_argument('--output', type=Path, default=Path('test-results/joint-optimizer'))
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    package = output / 'Generated_Joint_Choice.capsule-project.zip'
    errors = []
    scores = [0.] * 20
    scores[5], scores[6], scores[15], scores[16] = .5, .4, .5, .9
    with tempfile.TemporaryDirectory(prefix='capsule-joint-choice-') as temporary:
        workspace = Path(temporary) / 'workspace'
        store = Store(workspace)
        sources = []
        for position in range(20):
            image = io.BytesIO()
            Image.new('RGB', (64, 48), (position * 11, 60, 120)).save(image, 'PNG')
            sources.append((f'frame_{position:04d}.png', image.getvalue()))
        study = import_sources(store, sources, title='Generated joint-choice example',
                               source='Generated nonmedical images and example scores', synthetic=True)
        with server(workspace, output / 'server.log') as (origin, client):
            token = checked(client.get('/api/config'))['token']
            frames = checked(client.get(f'/api/studies/{study["id"]}/manifest'))['frames']
            run = checked(client.post(f'/api/studies/{study["id"]}/predictions',
                headers={'X-Review-Token': token}, json={
                    'schema_version': 1, 'study_id': study['id'],
                    'model': {'name': 'Generated ranking example (not AI)', 'version': '1',
                              'run_id': 'joint-choice-generated-v1',
                              'description': 'A generated local-choice trap; no trained model.'},
                    'predictions': [{'position': frame['position'], 'image_sha256': frame['source_sha256'],
                                     'label': 'generated-score', 'score': scores[frame['position']]}
                                    for frame in frames],
                }), 201)['run_id']
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=args.browser, headless=True,
                                                     args=['--no-sandbox'])
                try:
                    context = browser.new_context(viewport={'width': 1100, 'height': 1050},
                                                  accept_downloads=True)
                    page = open_page(context, origin, errors)
                    ready_frame(page, 0)
                    assert page.locator('#priorityMethod').input_value() == 'score_bin'
                    open_sections(page)
                    page.locator('#priorityCount').fill('2')
                    results = {}
                    for method in ('score_guarded', 'score_guarded_optimal'):
                        page.locator('#priorityMethod').select_option(method)
                        page.locator('#priorityBuild').click()
                        wait_for(page, f"state.priorityQuery?.method === '{method}' && !state.priorityBusy")
                        results[method] = page.evaluate('state.priorityData')
                    greedy, joint = results['score_guarded'], results['score_guarded_optimal']
                    assert [item['position'] for item in greedy['items']] == [5, 15]
                    assert [item['position'] for item in joint['items']] == [16, 6]
                    assert greedy['selected_images'] == joint['selected_images'] == 2
                    assert greedy['selected_score_sum'] == 1.0 and joint['selected_score_sum'] == 1.3
                    assert greedy['largest_unselected_span']['imported_images_not_in_queue'] == 9
                    assert joint['largest_unselected_span']['imported_images_not_in_queue'] == 9
                    assert joint['selected_ordinal_coverage']['maximum_nearest_selected_imported_positions'] == 6
                    assert joint['uniform_ordinal_coverage_at_equal_workload']['maximum_nearest_selected_imported_positions'] == 5
                    assert page.locator('#priorityComparison tbody tr').count() == 6
                    assert page.locator('#priorityComparison thead').get_by_text('Raw score sum', exact=True).count() == 1
                    active = page.locator('#priorityComparison tr.comparison-active')
                    assert 'Joint gap-guarded (experimental)' in active.inner_text()
                    assert active.get_by_role('cell', name='1.3', exact=True).count() == 1
                    assert 'optimality applies only within those cells' in page.locator('#prioritySummary').inner_text()
                    assert not page.locator('#bookmark').is_checked()
                    assert page.locator('#reviewNote').input_value() == ''
                    page.screenshot(path=str(output / 'joint-choice.png'), full_page=True)
                    page.set_viewport_size({'width': 850, 'height': 1050})
                    page.locator('#priorityComparison').screenshot(path=str(output / 'joint-choice-comparison.png'))
                    page.set_viewport_size({'width': 1100, 'height': 1050})
                    with page.expect_download() as download:
                        page.locator('#saveProjectBtn').click()
                    download.value.save_as(str(package))
                    wait_for(page, '!state.projectBusy')
                    with zipfile.ZipFile(package) as archive:
                        saved = json.loads(archive.read('project.json'))['queue']
                    assert saved == {'run': run, 'label': 'generated-score', 'selected_count': 2,
                                     'method': 'score_guarded_optimal', 'ordered_positions': [16, 6]}
                    choose_package(page, package)
                    page.locator('#projectConfirmOpen').click()
                    page.locator('#projectDialog').wait_for(state='hidden')
                    wait_for(page, f"state.study?.id !== {json.dumps(study['id'])} && !state.switching && "
                             "state.priorityQuery?.method === 'score_guarded_optimal' && "
                             "!state.projectBusy && !state.priorityBusy")
                    assert page.evaluate('state.study.id') != study['id']
                    assert page.evaluate('state.priorityQuery.run') != run
                    assert page.locator('#priorityMethod').input_value() == 'score_guarded_optimal'
                    assert page.locator('#priorityCount').input_value() == '2'
                    assert page.evaluate('state.priorityData.items.map(item => item.position)') == [16, 6]
                    assert page.evaluate('state.priorityData.selected_score_sum') == 1.3
                    assert len(checked(client.get('/api/studies'))) == 2
                    assert not errors, errors
                    context.close()
                finally:
                    browser.close()
    evidence = {'generated_only': True, 'frames': 20, 'selected_count': 2,
                'greedy_positions': [5, 15], 'joint_positions_in_review_order': [16, 6],
                'greedy_raw_score_sum': 1.0, 'joint_raw_score_sum': 1.3,
                'longest_omitted_span_both': 9, 'default_unchanged': 'score_bin',
                'nearest_position_distance_joint': 6, 'nearest_position_distance_uniform': 5,
                'project_roundtrip_preserves_method_and_order': True, 'javascript_errors': errors}
    (output / 'joint-choice-results.json').write_text(json.dumps(evidence, indent=2) + '\n')
    print(json.dumps(evidence, indent=2))


if __name__ == '__main__':
    main()
