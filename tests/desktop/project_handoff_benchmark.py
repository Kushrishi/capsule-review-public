"""Opt-in, bounded portable-project profile using varied nonmedical images.

Run on Linux or macOS from a source checkout after installing ``.[dev]``.
The measurements use POSIX resource and filesystem counters. This exercises the core
import/package functions and HTTP review edits, not desktop rendering or a human
usability study. Each invocation uses a fresh temporary workspace. Peak RSS is
cumulative for the process; disk measurements are end-of-phase allocated bytes,
not a sampled peak. Fixture generation is excluded from import time.

Two generated fixtures bracket image compressibility. ``noise`` is unique RGB
noise at 256, 384 and 512 pixels: an incompressible worst case. ``smooth`` is a
smoothly varying colour field with mild grain at 336x336, saved as JPEG: much
easier to compress than noise, but still not a validated stand-in for capsule
frames. The report gives normalized bytes per frame and the frame counts that
the measured average would allow under each project limit, so a reader can
repeat the projection with the per-frame size of their own images.

    python -m tests.desktop.project_handoff_benchmark --frames 512
    python -m tests.desktop.project_handoff_benchmark --fixture smooth --frames 4000 --format-version 2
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
from capsule_review.importer import PORTABLE_JPEG_SUFFIX, import_sources
from capsule_review import project_package as packages
from capsule_review.store import Store
from tests.product.test_project_api import checked, normalized_snapshot


def allocated_bytes(root):
    # Do not double-count the same inode if publication temporarily uses a link.
    files = { (s.st_dev, s.st_ino): s for p in root.rglob('*') if p.is_file()
              for s in [p.stat()] }
    return sum(s.st_blocks * 512 for s in files.values())


FIXTURES = {
    'noise': {'max_frames': 1500, 'resolutions': ['256x256', '384x384', '512x512'],
              'description': 'Unique seeded RGB noise encoded as JPEG at qualities 65, 85 and 95.'},
    'smooth': {'max_frames': 8000, 'resolutions': ['336x336'],
               'description': ('Seeded 6x6 colour field resized bicubically to 336x336, blended '
                               '8% with seeded uniform RGB grain, encoded as JPEG at quality 90.')},
}


def generated_frame(fixture, index):
    if fixture == 'noise':
        side = (256, 384, 512)[index % 3]
        image = Image.frombytes('RGB', (side, side), random.Random(index).randbytes(side * side * 3))
        quality = (65, 85, 95)[index % 3]
    else:
        seeded = random.Random(index)
        field = Image.frombytes('RGB', (6, 6), bytes(seeded.randrange(60, 220) for _ in range(108)))
        grain = Image.frombytes('RGB', (336, 336), seeded.randbytes(336 * 336 * 3))
        image = Image.blend(field.resize((336, 336), Image.BICUBIC), grain, 0.08)
        quality = 90
    output = io.BytesIO()
    image.save(output, 'JPEG', quality=quality)
    return output.getvalue()


def capacity(bytes_per_frame):
    """Frames the measured average would allow under each limit, capped at 25,000.

    Normalized bytes per frame (PNG plus thumbnail) bound versions 1 and 2. For
    version 3 use archive bytes per frame, which reflect stored source JPEGs.
    """
    limits = {'version_1_archive': packages.MAX_UPLOAD_BYTES, 'version_2_archive': packages.MAX_V2_BYTES,
              'expanded': packages.MAX_EXPANDED_BYTES}
    return {name: min(packages.MAX_FRAMES, int(limit // bytes_per_frame)) for name, limit in limits.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frames', type=int, default=512)
    parser.add_argument('--fixture', choices=sorted(FIXTURES), default='noise')
    parser.add_argument('--format-version', type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    fixture = FIXTURES[args.fixture]
    if not 16 <= args.frames <= fixture['max_frames']:
        parser.error(f"Use 16–{fixture['max_frames']} frames for the {args.fixture} fixture "
                     '(bounded to keep fixture disk under 4 GiB).')
    limit_mib = (packages.MAX_UPLOAD_BYTES if args.format_version == 1 else packages.MAX_V2_BYTES) // 1024**2
    report = {'frames': args.frames, 'generated_only': True, 'fixture_name': args.fixture,
              'format_version': args.format_version,
              'resolutions': fixture['resolutions'], 'fixture': fixture['description'],
              'python': platform.python_version(), 'platform': platform.platform(), 'phases': {}}
    with tempfile.TemporaryDirectory(prefix='capsule-handoff-profile-') as temporary:
        root = Path(temporary)
        sources = root / 'source'
        sources.mkdir()
        source_bytes = 0
        for index in range(args.frames):
            data = generated_frame(args.fixture, index)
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
        files = [p for p in (store.images / key).iterdir() if p.suffix in {'.png', '.jpg'}]
        portable = [p for p in files if p.name.endswith(PORTABLE_JPEG_SUFFIX)]
        report['normalized_media_bytes'] = sum(p.stat().st_size for p in files if p not in portable)
        report['portable_source_frames'] = len(portable)
        report['portable_source_bytes'] = sum(p.stat().st_size for p in portable)
        report['normalized_bytes_per_frame'] = round(report['normalized_media_bytes'] / args.frames)
        report['source_bytes_per_frame'] = round(source_bytes / args.frames)
        report['projected_frame_capacity_at_this_average'] = capacity(report['normalized_bytes_per_frame'])
        archive = root / 'handoff.zip'
        try:
            saved = measure('save_including_verification', lambda: packages.export_project(
                store, key, archive, format_version=args.format_version))
        except ValueError as error:
            if f'{limit_mib} MiB' not in str(error) and '2 GiB' not in str(error):
                raise
            assert not archive.exists() and not list(root.glob('capsule-project-*'))
            assert normalized_snapshot(store, key) == expected
            verify_media(store.images / key)
            report.update(outcome=f'rejected_at_{limit_mib}_mib_limit' if f'{limit_mib} MiB' in str(error)
                          else 'rejected_at_2_gib_expanded_limit', original_state_unchanged=True,
                          partial_archive_removed=True, roundtrip_completed=False)
        else:
            assert measure('inspect', lambda: packages.inspect_project(archive)) == saved
            report['archive_bytes'] = saved['archive_bytes']
            report['archive_bytes_per_frame'] = round(saved['archive_bytes'] / args.frames)
            report['projected_frame_capacity_at_this_archive_size'] = capacity(report['archive_bytes_per_frame'])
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
