"""Independent HTTP acceptance for complete, editable project handoffs.

All inputs are generated, nonmedical fixtures. The table/byte comparison here
does not reuse the package reader's normalization or validation code.
"""

from __future__ import annotations

import copy
import hashlib
import io
import json
import shutil
import zipfile

import pytest
from fastapi.testclient import TestClient

from capsule_review.app import create_app
from capsule_review.store import Store
from tests.detection_fixture import fixture as detection_fixture


def checked(response, expected=200):
    assert response.status_code == expected, response.text
    return response.json()


def seed_project(client, store: Store, study=None):
    """Build editable revisions, removed/live intervals and two kinds of runs."""
    headers = {'X-Review-Token': checked(client.get('/api/config'))['token']}
    study = study or checked(client.post('/api/demo', headers=headers), 201)
    base = '/api/studies/' + study['id']
    for position, edits in {
        0: [('Initial generated review', False), ('Revised generated review', True)],
        4: [('Bookmark retained across project handoff', True)],
        8: [('', False)],
    }.items():
        for revision, (note, bookmarked) in enumerate(edits):
            checked(client.put(f'{base}/frames/{position}/review', headers=headers, json={
                'revision': revision, 'bookmarked': bookmarked, 'note': note,
                'label': 'Generated research note' if note else '',
            }))
    removed = checked(client.post(base + '/intervals', headers=headers, json={
        'start_position': 1, 'end_position': 4, 'note': 'Removed generated span',
    }), 201)
    checked(client.delete(base + '/intervals/' + str(removed['id']), headers=headers))
    checked(client.post(base + '/intervals', headers=headers, json={
        'start_position': 6, 'end_position': 12, 'note': 'Retained generated image span',
    }), 201)
    frames = checked(client.get(base + '/manifest'))['frames']
    prediction = checked(client.post(base + '/predictions', headers=headers, json={
        'schema_version': 1, 'study_id': study['id'],
        'model': {'name': 'Generated portability fixture (not AI)', 'version': '1',
                  'run_id': 'portability-generated-v1',
                  'description': 'Generated numbers; no model or clinical inference.'},
        'predictions': [
            {'position': frame['position'], 'image_sha256': frame['source_sha256'],
             'label': 'generated-order', 'score': round((24 - frame['position']) / 25, 3)}
            for frame in frames
        ],
    }), 201)
    detector = detection_fixture(store, study['id'])
    checked(client.post(base + '/detections', headers=headers, json=detector), 201)
    second_detector = copy.deepcopy(detector)
    second_detector['run_id'] = 'generated-boxes-second'
    second_detector['frames'][2]['boxes'] = []
    checked(client.post(base + '/detections', headers=headers, json=second_detector), 201)
    checked(client.put(base + '/position', headers=headers, json={'position': 4}))
    queue = {'run': prediction['run_id'], 'label': 'generated-order',
             'selected_count': 6, 'method': 'score_diverse'}
    return checked(client.get(base)), headers, queue


def normalized_snapshot(store: Store, study_id: str) -> dict:
    """Preserve all values, substituting only database-local identity numbers."""
    result = {}
    with store.connect() as db:
        study = dict(db.execute('SELECT * FROM studies WHERE id=?', (study_id,)).fetchone())
        study.pop('id')
        result['studies'] = study
        predictions = list(db.execute(
            'SELECT id,run_id FROM prediction_runs WHERE study_id=? ORDER BY id', (study_id,)))
        detectors = list(db.execute(
            'SELECT id,run_id FROM detection_runs WHERE study_id=? ORDER BY id', (study_id,)))
        prediction_ids = {row['id']: row['run_id'] for row in predictions}
        detection_ids = {row['id']: row['run_id'] for row in detectors}
        interval_ids = {
            row['interval_id']: index for index, row in enumerate(db.execute(
                'SELECT DISTINCT interval_id FROM review_interval_events '
                'WHERE study_id=? ORDER BY interval_id', (study_id,)))
        }
        for table in ('frames', 'reviews', 'prediction_runs', 'predictions',
                      'review_events', 'review_intervals', 'review_interval_events',
                      'detection_runs'):
            rows = []
            for record in db.execute(f'SELECT * FROM {table} WHERE study_id=?', (study_id,)):
                row = dict(record)
                row.pop('study_id')
                if table in {'prediction_runs', 'detection_runs', 'review_events',
                             'review_interval_events'}:
                    row.pop('id')
                if table == 'predictions':
                    row['run_id'] = prediction_ids[row['run_id']]
                if table == 'review_intervals':
                    row['id'] = interval_ids[row['id']]
                if table == 'review_interval_events':
                    row['interval_id'] = interval_ids[row['interval_id']]
                for field in ('reference_labels', 'model_json', 'content', 'provenance'):
                    if field in row:
                        row[field] = json.loads(row[field])
                rows.append(row)
            result[table] = sorted(rows, key=lambda row: json.dumps(row, sort_keys=True))
        for table in ('detection_frames', 'detection_category_frames', 'detection_indexed_runs'):
            rows = []
            for run_id, external_id in detection_ids.items():
                for record in db.execute(f'SELECT * FROM {table} WHERE run_id=?', (run_id,)):
                    row = dict(record)
                    row['run_id'] = external_id
                    if 'record' in row:
                        row['record'] = json.loads(row['record'])
                    rows.append(row)
            result[table] = sorted(rows, key=lambda row: json.dumps(row, sort_keys=True))
    result['image_bytes'] = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((store.images / study_id).iterdir())
        if path.is_file() and path.suffix in {'.png', '.jpg'}
    }
    return result


def workspace_identity(store: Store):
    """Every study and owned file, excluding mutable SQLite/WAL bookkeeping."""
    with store.connect() as db:
        studies = [row['id'] for row in db.execute('SELECT id FROM studies ORDER BY id')]
    return {study_id: normalized_snapshot(store, study_id) for study_id in studies}, {
        str(path.relative_to(store.images)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in store.images.rglob('*') if path.is_file()
    }


def upload(client, path, archive, headers, expected_sha256=None):
    data = {} if expected_sha256 is None else {'expected_sha256': expected_sha256}
    return client.post(path, headers=headers, data=data,
                       files={'file': ('generated.capsule-project.zip', archive, 'application/zip')})


def rewrite_zip(archive: bytes, *, mutate_image=False, extra=None):
    """Modify transport bytes independently, without package implementation calls."""
    output = io.BytesIO()
    mutated = False
    with zipfile.ZipFile(io.BytesIO(archive)) as source, zipfile.ZipFile(output, 'w') as target:
        for info in source.infolist():
            content = source.read(info)
            if mutate_image and not mutated and info.filename.endswith('.png'):
                content = b'not the retained image'
                mutated = True
            target.writestr(info, content)
        if extra:
            target.writestr(*extra)
    assert not mutate_image or mutated
    return output.getvalue()


@pytest.fixture
def generated_package(tmp_path):
    source = create_app(tmp_path / 'original')
    with TestClient(source, base_url='http://127.0.0.1:8765') as client:
        study, headers, queue = seed_project(client, source.state.store)
        before = normalized_snapshot(source.state.store, study['id'])
        response = client.post(f"/api/studies/{study['id']}/project", headers=headers,
                               json={'queue': queue})
        assert response.status_code == 200, response.text
        assert response.headers['content-type'] == 'application/zip'
        assert '.capsule-project.zip' in response.headers['content-disposition']
        assert normalized_snapshot(source.state.store, study['id']) == before
        assert not list(source.state.store.root.glob('.project-*'))
        archive = response.content
    shutil.rmtree(source.state.store.root)
    assert not source.state.store.root.exists()
    return archive, before, queue, study['id']


def test_project_http_handoff_preserves_complete_state_and_next_revision(tmp_path, generated_package):
    archive, expected, original_queue, original_id = generated_package
    destination = create_app(tmp_path / 'destination')
    with TestClient(destination, base_url='http://127.0.0.1:8765') as client:
        # Existing unrelated generated data forces integer-ID remapping and must
        # survive the import unchanged. A fresh-workspace browser test is separate.
        seed_project(client, destination.state.store)
        preexisting = workspace_identity(destination.state.store)
        headers = {'X-Review-Token': checked(client.get('/api/config'))['token']}
        summary = checked(upload(client, '/api/projects/inspect', archive, headers))
        assert summary['frame_count'] == 24
        assert summary['saved_reviews'] == 3
        assert summary['review_events'] == 4
        assert summary['intervals'] == 1
        assert summary['prediction_runs'] == summary['detection_runs'] == 2
        assert summary['synthetic'] is True and summary['queue_included'] is True
        assert summary['title'] == expected['studies']['title']
        assert summary['sha256'] == hashlib.sha256(archive).hexdigest()
        assert summary['format_version']
        assert workspace_identity(destination.state.store) == preexisting
        opened = checked(upload(client, '/api/projects/open', archive, headers,
                                summary['sha256']), 201)
        study_id = opened['study']['id']
        assert study_id != original_id
        assert normalized_snapshot(destination.state.store, study_id) == expected
        assert opened['queue']['run'] != original_queue['run']
        assert {k: v for k, v in opened['queue'].items() if k != 'run'} == {
            k: v for k, v in original_queue.items() if k != 'run'}
        for existing_id, state in preexisting[0].items():
            assert normalized_snapshot(destination.state.store, existing_id) == state
        queue_result = checked(client.get(f'/api/studies/{study_id}/priority', params=opened['queue']))
        assert queue_result['selected_images'] == 6
        assert len(queue_result['items']) == 6
        assert opened['receipt']
        for position in (0, 4, 23):
            image = client.get(f'/api/studies/{study_id}/frames/{position}/image')
            assert image.status_code == 200
            assert hashlib.sha256(image.content).hexdigest() == expected['image_bytes'][f'{position}.png']
        review = checked(client.get(f'/api/studies/{study_id}/frames/0'))['review']
        updated = checked(client.put(f'/api/studies/{study_id}/frames/0/review', headers=headers,
                                    json={'revision': review['revision'], 'bookmarked': True,
                                          'note': 'Edited once after moving the project',
                                          'label': review['label']}))
        assert updated['revision'] == review['revision'] + 1
        after = normalized_snapshot(destination.state.store, study_id)
        assert len(after['review_events']) == len(expected['review_events']) + 1
        assert all(event in after['review_events'] for event in expected['review_events'])
        assert [row for row in after['reviews'] if row['position'] != 0] == [
            row for row in expected['reviews'] if row['position'] != 0]
        for table in expected.keys() - {'reviews', 'review_events'}:
            assert after[table] == expected[table], table
        assert not list(destination.state.store.root.glob('.project-*'))


@pytest.mark.parametrize('attack', ['wrong-confirmation', 'bad-image', 'traversal', 'not-zip'])
def test_rejected_project_never_creates_a_partial_study(tmp_path, generated_package, attack):
    archive, _, _, _ = generated_package
    target = create_app(tmp_path / 'target')
    with TestClient(target, base_url='http://127.0.0.1:8765') as client:
        headers = {'X-Review-Token': checked(client.get('/api/config'))['token']}
        before = workspace_identity(target.state.store)
        if attack == 'bad-image':
            archive = rewrite_zip(archive, mutate_image=True)
        elif attack == 'traversal':
            archive = rewrite_zip(archive, extra=('../project-escaped.txt', b'generated sentinel'))
        elif attack == 'not-zip':
            archive = b'not a project archive'
        digest = '0' * 64 if attack == 'wrong-confirmation' else hashlib.sha256(archive).hexdigest()
        response = upload(client, '/api/projects/open', archive, headers, digest)
        assert response.status_code == 422, response.text
        assert workspace_identity(target.state.store) == before
        assert not list(target.state.store.root.glob('.project-*'))
        assert not list(target.state.store.root.glob('.import-*'))
        assert not (tmp_path / 'project-escaped.txt').exists()
        if attack != 'wrong-confirmation':
            assert upload(client, '/api/projects/inspect', archive, headers).status_code == 422
            assert workspace_identity(target.state.store) == before


def test_project_routes_require_same_origin_token_and_are_absent_when_restricted(tmp_path):
    paths = ('/api/studies/missing/project', '/api/projects/inspect', '/api/projects/open') + (
        '/api/projects/stream/inspect', '/api/projects/stream/open')
    ordinary = create_app(tmp_path / 'ordinary')
    with TestClient(ordinary, base_url='http://127.0.0.1:8765') as client:
        token = checked(client.get('/api/config'))['token']
        for path in paths:
            assert client.post(path).status_code == 403
            assert client.post(path, headers={'X-Review-Token': 'incorrect'}).status_code == 403
            assert client.post(path, headers={'X-Review-Token': token,
                                             'Origin': 'https://foreign.example'}).status_code == 403
            assert client.post(path, headers={'X-Review-Token': token,
                                             'Host': 'foreign.example'}).status_code == 400
        assert checked(client.get('/api/studies')) == []
    restricted = create_app(tmp_path / 'restricted', restricted_generated=True)
    with TestClient(restricted, base_url='http://127.0.0.1:8765') as client:
        token = checked(client.get('/api/config'))['token']
        for path in paths:
            response = client.post(path, headers={'X-Review-Token': token})
            assert response.status_code == 403, response.text
            assert 'restricted generated prototype' in response.text


def test_project_open_requires_the_preview_digest(tmp_path, generated_package):
    archive, _, _, _ = generated_package
    target = create_app(tmp_path / 'target')
    with TestClient(target, base_url='http://127.0.0.1:8765') as client:
        headers = {'X-Review-Token': checked(client.get('/api/config'))['token']}
        assert upload(client, '/api/projects/open', archive, headers).status_code == 422
        assert upload(client, '/api/projects/open', archive, headers, 'not-a-sha256').status_code == 422
        assert checked(client.get('/api/studies')) == []
        assert not list(target.state.store.root.glob('.project-*'))


def test_streamed_project_limits_and_confirmation(tmp_path, generated_package, monkeypatch):
    from capsule_review import app as review_app

    archive, _, _, _ = generated_package
    digest = hashlib.sha256(archive).hexdigest()
    app = create_app(tmp_path / 'target')
    inspect = '/api/projects/stream/inspect'
    opening = '/api/projects/stream/open'
    with TestClient(app, base_url='http://127.0.0.1:8765') as client:
        _, headers, _ = seed_project(client, app.state.store)
        before = workspace_identity(app.state.store)
        monkeypatch.setattr(review_app, 'MAX_V2_BYTES', len(archive))
        assert client.post(inspect, headers={**headers, 'Content-Length': 'invalid'}).status_code == 400
        assert client.post(inspect, headers=headers, content=archive + b'x').status_code == 413
        chunked = client.build_request('POST', inspect, headers=headers, content=iter([archive, b'x']))
        assert 'content-length' not in chunked.headers
        assert client.send(chunked).status_code == 413
        for params in ({}, {'expected_sha256': '0' * 64}, {'expected_sha256': 'invalid'}):
            assert client.post(opening, headers=headers, params=params, content=archive).status_code == 422
        assert workspace_identity(app.state.store) == before
        assert not list(app.state.store.root.glob('.project-upload-*'))
        assert not list(app.state.store.root.glob('.import-*'))
        assert checked(client.post(inspect, headers=headers, content=archive))['sha256'] == digest
        restored = checked(client.post(opening, headers=headers, params={'expected_sha256': digest},
                                       content=archive), 201)
        assert restored['receipt']['sha256'] == digest
