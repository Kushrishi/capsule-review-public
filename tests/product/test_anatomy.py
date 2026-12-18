"""Reviewer landmarks, section counts and per-section queue placement.

Synthetic image bytes and generated scores only; no medical data.
"""

import io
import json
import math
import random
import zipfile

from fastapi.testclient import TestClient

from capsule_review.anatomy import (POSITION_LABELS, SECTIONS, TESTED_POSITION_WEIGHTS, _largest_gap,
                                    crossing_certainty, ordered_crossings, section_of,
                                    small_bowel_tertiles)
from capsule_review.app import create_app
from capsule_review.importer import import_sources
from capsule_review.project_package import export_project


def make_study(app, image_bytes, n=30, reference=None):
    names = [(f'frame_{i:06d}.PNG', image_bytes) for i in range(n)]
    return import_sources(app.state.store, names, title='Generated anatomy fixture',
                          source='Test-generated image bytes; not clinical data', reference=reference)


def mark(client, headers, study, position, label):
    frame = client.get(f"/api/studies/{study['id']}/frames/{position}").json()
    response = client.put(f"/api/studies/{study['id']}/frames/{position}/review", headers=headers,
                          json={'revision': frame['review']['revision'], 'bookmarked': False,
                                'note': '', 'label': label})
    assert response.status_code == 200, response.text


def anatomy(client, study, **params):
    response = client.get(f"/api/studies/{study['id']}/anatomy", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_section_assignment_handles_unmarked_boundaries():
    assert [section_of(p, [5, 10, 20]) for p in (0, 4, 5, 9, 10, 19, 20, 29)] == [0, 0, 1, 1, 2, 2, 3, 3]
    # Without a Z-line, images before the pylorus could be oesophagus or stomach.
    assert section_of(3, [None, 10, 20]) is None
    assert section_of(12, [None, 10, 20]) == 2
    # Without the ileocaecal valve, images after the pylorus are unplaced.
    assert section_of(12, [5, 10, None]) is None
    assert section_of(7, [5, 10, None]) == 1


def test_tertiles_and_gap_are_exact():
    assert small_bowel_tertiles([None, 10, 22]) == [
        {'tertile': 1, 'start_position': 10, 'end_position': 14},
        {'tertile': 2, 'start_position': 14, 'end_position': 18},
        {'tertile': 3, 'start_position': 18, 'end_position': 22}]
    assert small_bowel_tertiles([None, 10, 12]) is None
    assert _largest_gap(10, 20, [0, 12, 15, 25]) == 4   # 16..19
    assert _largest_gap(10, 20, []) == 10


def test_empty_landmarks_then_full_summary(client, headers, app, image_bytes):
    study = make_study(app, image_bytes)
    empty = anatomy(client, study)
    assert [x['position'] for x in empty['landmarks']] == [None, None, None]
    assert empty['colon_reached_by_reviewer'] is False and empty['small_bowel_images'] is None
    assert 'reference' not in empty

    mark(client, headers, study, 3, 'Landmark: Z-line')
    mark(client, headers, study, 8, 'Landmark: pylorus')
    mark(client, headers, study, 26, 'Landmark: ileocaecal valve')
    summary = anatomy(client, study)
    assert summary['problems'] == []
    assert [x['source_index'] for x in summary['landmarks']] == [3, 8, 26]
    assert [s['imported_images'] for s in summary['sections']] == [3, 5, 18, 4]
    assert summary['gastric_images'] == 5 and summary['small_bowel_images'] == 18
    assert summary['colon_reached_by_reviewer'] is True
    assert [t['end_position'] for t in summary['small_bowel_tertiles']] == [14, 20, 26]

    # Clearing a landmark label removes it; landmarks survive in review history.
    mark(client, headers, study, 26, '')
    assert anatomy(client, study)['colon_reached_by_reviewer'] is False


def test_duplicate_and_out_of_order_landmarks_are_reported(client, headers, app, image_bytes):
    study = make_study(app, image_bytes)
    mark(client, headers, study, 10, 'Landmark: pylorus')
    mark(client, headers, study, 12, 'Landmark: pylorus')
    report = anatomy(client, study)
    assert report['problems'] == ['pylorus is marked on 2 images; keep one.']
    assert report['sections'] == [] and report['small_bowel_images'] is None
    mark(client, headers, study, 12, '')
    mark(client, headers, study, 5, 'Landmark: ileocaecal valve')
    assert 'out of anatomical order' in anatomy(client, study)['problems'][0]


def import_position_run(client, headers, study, places, run_id='generated-position', score=.8, **model):
    """places: the generated place (0 upper, 1 small bowel, 2 colon) of every image."""
    frames = client.get(f"/api/studies/{study['id']}/manifest").json()['frames']
    return client.post(f"/api/studies/{study['id']}/predictions", headers=headers, json={
        'schema_version': 1, 'study_id': study['id'],
        'model': {'name': 'Generated position', 'version': '1', 'run_id': run_id,
                  'description': 'Not a trained model.', **model},
        'predictions': [{'position': p, 'image_sha256': frames[p]['source_sha256'], 'label': label,
                         'score': score if place == k else (1 - score) / 2}
                        for p, place in enumerate(places) for k, label in enumerate(POSITION_LABELS)]})


def test_ordered_crossings_match_every_possible_split():
    rng = random.Random(3)
    for _ in range(200):
        rows = [tuple(rng.uniform(.01, 1) for _ in range(3)) for _ in range(rng.randrange(1, 8))]

        def value(first, second, rows=rows):
            return sum(math.log(row[0 if i < first else 1 if i < second else 2]) for i, row in enumerate(rows))

        found = ordered_crossings(rows)
        best = max(value(a, b) for a in range(len(rows) + 1) for b in range(a, len(rows) + 1))
        assert found[0] <= found[1] and abs(value(*found) - best) < 1e-9


def test_suggestions_are_shown_but_never_counted(client, headers, app, image_bytes):
    study = make_study(app, image_bytes, n=12)
    assert 'suggested' not in anatomy(client, study)
    # One stray "colon" image early on does not move the crossing.
    assert import_position_run(client, headers, study, [0, 0, 0, 1, 2, 1, 1, 1, 2, 2, 2, 2]).status_code == 201
    report = anatomy(client, study)
    assert [(s['landmark'], s['position']) for s in report['suggested']['suggestions']] == [
        ('pylorus', 3), ('ileocecal valve', 8)]
    assert all(x['position'] is None for x in report['landmarks'])
    assert report['small_bowel_images'] is None


def test_a_place_the_capsule_never_reaches_has_no_suggestion(client, headers, app, image_bytes):
    study = make_study(app, image_bytes, n=6)
    import_position_run(client, headers, study, [1] * 6)
    assert [s['position'] for s in anatomy(client, study)['suggested']['suggestions']] == [None, None]


def test_certainty_matches_every_possible_split():
    rng = random.Random(5)
    for _ in range(50):
        rows = [tuple(rng.uniform(.01, 1) for _ in range(3)) for _ in range(rng.randrange(4, 9))]
        value = {(a, b): sum(math.log(row[0 if i < a else 1 if i < b else 2]) for i, row in enumerate(rows))
                 for a in range(len(rows) + 1) for b in range(a, len(rows) + 1)}
        top = max(value, key=value.get)
        moved = max(v for k, v in value.items() if any(abs(k[i] - top[i]) > 1 for i in (0, 1)))
        assert abs(crossing_certainty(rows) - (value[top] - moved)) < 1e-9


def test_only_the_tested_model_can_warn(client, headers, app, image_bytes):
    study = make_study(app, image_bytes, n=12)
    places = [0] * 4 + [1] * 4 + [2] * 4

    def unsure(run_id, score, **model):
        assert import_position_run(client, headers, study, places, run_id, score, **model).status_code == 201
        return anatomy(client, study)['suggested']['unsure']

    assert unsure('other-model', .4) is None
    assert unsure('vague', .4, weights_sha256=TESTED_POSITION_WEIGHTS) is True
    assert unsure('clear', .98, weights_sha256=TESTED_POSITION_WEIGHTS) is False


def test_queue_placement_counts_every_selected_image(client, headers, app, image_bytes):
    study = make_study(app, image_bytes, n=40)
    # Generated scores that peak in the "stomach" segment.
    manifest = client.get(f"/api/studies/{study['id']}/manifest").json()['frames']
    imported = client.post(f"/api/studies/{study['id']}/predictions", headers=headers, json={
        'schema_version': 1, 'study_id': study['id'],
        'model': {'name': 'Generated scores', 'version': '1', 'run_id': 'generated-anatomy',
                  'description': 'Not a medical classifier.'},
        'predictions': [{'position': p, 'image_sha256': manifest[p]['source_sha256'],
                         'label': 'example', 'score': 0.9 if 5 <= p < 10 else 0.1}
                        for p in range(40)]})
    assert imported.status_code == 201, imported.text
    run = imported.json()['run_id']
    for position, label in ((2, 'Landmark: Z-line'), (10, 'Landmark: pylorus'),
                            (34, 'Landmark: ileocaecal valve')):
        mark(client, headers, study, position, label)
    placement = anatomy(client, study, run=run, label='example', selected_count=5)['queue_placement']
    by_method = {m['method']: m for m in placement['methods']}
    assert sum(by_method['score']['selected_by_section'].values()) == 5
    assert by_method['score']['selected_by_section']['stomach'] == 5
    assert by_method['score']['largest_unselected_small_bowel_span'] == 24
    uniform = by_method['uniform']
    assert uniform['unplaced'] == 0 and sum(uniform['selected_by_section'].values()) == 5
    assert uniform['selected_by_section']['small bowel'] == 3
    assert set(uniform['selected_by_section']) == set(SECTIONS)

    bad = client.get(f"/api/studies/{study['id']}/anatomy", params={'run': run})
    assert bad.status_code == 422


def test_reference_comparison_only_on_request(client, headers, app, image_bytes):
    reference = {i: {'z-line': '1' if i == 4 else '0', 'pylorus': '1' if i in (9, 10) else '0',
                     'ileocecal valve': None,
                     'stomach': '1' if 4 <= i < 9 else '0',
                     'small intestine': '1' if i >= 9 else '0'} for i in range(20)}
    study = make_study(app, image_bytes, n=20, reference=reference)
    assert 'reference' not in anatomy(client, study)
    shown = anatomy(client, study, reference='true')['reference']
    assert shown['first_positive_position'] == {'z-line': 4, 'pylorus': 9, 'ileocecal valve': None}
    assert shown['section_positive_images']['stomach'] == 5
    assert shown['section_positive_images']['small intestine'] == 11


def test_landmarks_survive_project_save_and_reopen(client, headers, app, image_bytes, tmp_path):
    study = make_study(app, image_bytes, n=12)
    mark(client, headers, study, 2, 'Landmark: pylorus')
    mark(client, headers, study, 9, 'Landmark: ileocaecal valve')
    archive = tmp_path / 'anatomy.zip'
    saved = export_project(app.state.store, study['id'], archive)
    with zipfile.ZipFile(archive) as bundle:
        assert any(n.endswith('.json') for n in bundle.namelist())
    other = create_app(tmp_path / 'second-workspace')
    with TestClient(other, base_url='http://127.0.0.1:8765') as second:
        token = {'X-Review-Token': second.get('/api/config').json()['token']}
        with archive.open('rb') as handle:
            opened = second.post('/api/projects/open', headers=token,
                                 data={'expected_sha256': saved['sha256']},
                                 files={'file': ('anatomy.zip', handle, 'application/zip')})
        assert opened.status_code == 201, opened.text
        reopened = opened.json()
        study_id = reopened.get('id') or reopened['study']['id']
        summary = second.get(f'/api/studies/{study_id}/anatomy').json()
        assert summary['small_bowel_images'] == 7
        assert summary['colon_reached_by_reviewer'] is True
