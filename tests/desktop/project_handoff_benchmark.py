"""Opt-in, bounded portable-project profile using varied nonmedical images.

Run on Linux or macOS from a source checkout after installing ``.[dev]``.
The measurements use POSIX resource and filesystem counters. This exercises the core
import/package functions and HTTP review edits, not desktop rendering or a human
usability study. Each invocation uses a fresh temporary workspace. Peak RSS is
cumulative for the process; disk measurements are end-of-phase allocated bytes,
not a sampled peak. Fixture generation is excluded from import time.

    python -m tests.desktop.project_handoff_benchmark --frames 512
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import platform
import random
import resource
import shutil
import tempfile
import time

from fastapi.testclient import TestClient
from PIL import Image

from capsule_review.app import create_app
from capsule_review.importer import import_sources
from capsule_review import project_package as packages
from capsule_review.store import Store
from tests.product.test_project_api import checked, normalized_snapshot


def allocated_bytes(root):
    # Do not double-count the same inode if publication temporarily uses a link.
    files = { (s.st_dev, s.st_ino): s for p in root.rglob('*') if p.is_file()
              for s in [p.stat()] }
    return sum(s.st_blocks * 512 for s in files.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frames', type=int, default=512)
    args = parser.parse_args()
    if not 16 <= args.frames <= 1500:
        parser.error('Use 16–1500 frames for this bounded profile (under 4 GiB fixture disk).')
    report = {'frames': args.frames, 'generated_only': True,
              'resolutions': ['256x256', '384x384', '512x512'],
              'fixture': 'Unique seeded RGB noise encoded as JPEG at qualities 65, 85 and 95.',
              'python': platform.python_version(), 'platform': platform.platform(), 'phases': {}}
    with tempfile.TemporaryDirectory(prefix='capsule-handoff-profile-') as temporary:
        root = Path(temporary)
        sources = root / 'source'
        sources.mkdir()
        source_bytes = 0
        for index in range(args.frames):
            side = (256, 384, 512)[index % 3]
            pixels = random.Random(index).randbytes(side * side * 3)
            output = io.BytesIO()
            Image.frombytes('RGB', (side, side), pixels).save(
                output, 'JPEG', quality=(65, 85, 95)[index % 3])
            data = output.getvalue()
            (sources / f'frame_{index:06}.jpg').write_bytes(data)
            source_bytes += len(data)
        report['source_bytes'] = source_bytes

        def measure(name, operation):
            start = time.perf_counter()
            try:
                return operation()
            finally:
                peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                report['phases'][name] = {
                    'seconds': round(time.perf_counter() - start, 3),
                    'process_peak_rss_bytes': int(peak if platform.system() == 'Darwin' else peak * 1024),
                    'workspace_allocated_bytes_after_phase': allocated_bytes(root),
                }

        store = Store(root / 'original')
        study = measure('import', lambda: import_sources(
            store, ((p.name, p.read_bytes()) for p in sorted(sources.iterdir())),
            title='Generated handoff measurement', source='Seeded nonmedical software fixture',
            synthetic=True, total=args.frames))
        key = study['id']
        with TestClient(create_app(store.root), base_url='http://127.0.0.1') as client:
            headers = {'X-Review-Token': checked(client.get('/api/config'))['token']}
            for position in (0, args.frames // 2, args.frames - 1):
                checked(client.put(f'/api/studies/{key}/frames/{position}/review', headers=headers,
                    json={'revision': 0, 'bookmarked': True, 'label': 'Generated',
                          'note': f'Generated review at {position}'}))
            checked(client.post(f'/api/studies/{key}/intervals', headers=headers,
                json={'start_position': 1, 'end_position': args.frames - 2, 'note': 'Generated interval'}), 201)
            checked(client.put(f'/api/studies/{key}/position', headers=headers,
                json={'position': args.frames - 1}))
        expected = normalized_snapshot(store, key)
        media = {}
        for path in (store.images / key).iterdir():
            if path.suffix in {'.png', '.jpg'}:
                with path.open('rb') as handle:
                    media[path.name] = hashlib.file_digest(handle, 'sha256').hexdigest()
        def verify_media(folder):
            for name, digest in media.items():
                with (folder / name).open('rb') as handle:
                    assert hashlib.file_digest(handle, 'sha256').hexdigest() == digest
        report['normalized_media_bytes'] = sum(p.stat().st_size for p in (store.images / key).iterdir())
        archive = root / 'handoff.zip'
        try:
            saved = measure('save_including_verification', lambda: packages.export_project(store, key, archive))
        except ValueError as error:
            if '512 MiB' not in str(error):
                raise
            assert not archive.exists() and not list(root.glob('capsule-project-*'))
            assert normalized_snapshot(store, key) == expected
            verify_media(store.images / key)
            report.update(outcome='rejected_at_512_mib_limit', original_state_unchanged=True,
                          partial_archive_removed=True, roundtrip_completed=False)
        else:
            assert measure('inspect', lambda: packages.inspect_project(archive)) == saved
            report['archive_bytes'] = saved['archive_bytes']
            shutil.rmtree(store.root)
            shutil.rmtree(sources)
            target = Store(root / 'restored')
            restored = measure('reopen', lambda: packages.import_project(target, archive, saved['sha256']))
            restored_id = restored['study']['id']
            assert normalized_snapshot(target, restored_id) == expected
            verify_media(target.images / restored_id)
            with TestClient(create_app(target.root), base_url='http://127.0.0.1') as client:
                headers = {'X-Review-Token': checked(client.get('/api/config'))['token']}
                changed = checked(client.put(f'/api/studies/{restored_id}/frames/0/review', headers=headers,
                    json={'revision': 1, 'bookmarked': True, 'label': 'Continued', 'note': 'Edited after handoff'}))
                assert changed['revision'] == 2
            report.update(outcome='passed', roundtrip_completed=True, exact_media_and_state=True,
                          original_workspace_removed=True, continued_edit_revision=2)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
