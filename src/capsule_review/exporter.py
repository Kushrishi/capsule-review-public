"""Self-contained illustrated exports containing reviewer-selected material only."""

import base64
import html
import hashlib
import io
import json
import zipfile

from . import __version__
from .importer import MAX_NORMALIZED_IMAGE_BYTES, now
from .store import Store
from .suggestion_evidence import snapshot_suggestions

MAX_EXPORT_FRAMES = 250
MAX_EXPORT_IMAGE_BYTES = MAX_NORMALIZED_IMAGE_BYTES
MAX_EXPORT_BYTES = 128 * 1024 * 1024
MAX_EXPORT_METADATA_BYTES = 32 * 1024 * 1024
MAX_EXPORT_HTML_BYTES = 180 * 1024 * 1024
MAX_EXPORT_ZIP_BYTES = 400 * 1024 * 1024

# The exported pages open offline as plain files whose security rule blocks outside
# fonts, so they use the reader's system font.
EXPORT_STYLE = """:root {
  color-scheme: light dark;
  --ink: #1d1d1f;
  --mut: #6e6e73;
  --bg: #fff;
  --tile: #f5f5f7;
  --or: #c4410c;
}
@media screen and (prefers-color-scheme: dark) {
  :root {
    --ink: #f5f5f7;
    --mut: #a1a1a6;
    --bg: #000;
    --tile: #1c1c1e;
    --or: #ff8a4c;
  }
}
* {
  box-sizing: border-box;
}
body {
  font:
    400 17px/1.5 Inter,
    -apple-system,
    system-ui,
    sans-serif;
  -webkit-font-smoothing: antialiased;
  color: var(--ink);
  background: var(--bg);
  max-width: 1040px;
  margin: 0 auto;
  padding: 64px 24px;
}
h1 {
  font-size: clamp(36px, 6vw, 64px);
  line-height: 1.05;
  letter-spacing: -0.034em;
  font-weight: 600;
  margin: 0 0 18px;
  text-wrap: balance;
}
h2 {
  font-size: 26px;
  line-height: 1.15;
  letter-spacing: -0.02em;
  font-weight: 600;
  margin: 4px 0 12px;
}
p {
  color: var(--mut);
  max-width: 720px;
  margin: 0 0 14px;
}
article,
section {
  background: var(--tile);
  border-radius: 28px;
  padding: 32px;
  margin: 12px 0;
  break-inside: avoid;
}
article {
  display: flex;
  gap: 32px;
  align-items: center;
}
article img {
  width: 50%;
  border-radius: 20px;
  object-fit: contain;
  background: #000;
}
article div {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
article h2 + p {
  color: var(--ink);
}
.eyebrow,
.small {
  font-size: 14px;
  color: var(--mut);
}
.warning {
  color: var(--or);
  font-weight: 600;
}
ol {
  padding-left: 22px;
  margin: 0;
}
li {
  color: var(--mut);
  margin: 6px 0;
}
a {
  color: var(--or);
}
li strong {
  color: var(--ink);
  font-weight: 600;
}
footer {
  font-size: 14px;
  color: var(--mut);
  padding: 32px 8px 0;
}
@media (max-width: 650px) {
  body {
    padding: 32px 12px;
  }
  article {
    display: block;
    padding: 14px 14px 24px;
  }
  article img {
    width: 100%;
    margin-bottom: 18px;
  }
  article div,
  section {
    padding-left: 8px;
    padding-right: 8px;
  }
  section {
    padding: 24px 20px;
    border-radius: 24px;
  }
}
@media print {
  body {
    padding: 0;
  }
}
"""


def export_review(store: Store, study_id: str) -> bytes:
    with store.connect() as db:
        db.execute('BEGIN')
        study = db.execute("SELECT * FROM studies WHERE id=?", (study_id,)).fetchone()
        if study is None:
            raise KeyError("Examination not found.")
        intervals = [dict(x) for x in db.execute(
            "SELECT i.id,i.start_position,i.end_position,i.note,i.created_at,"
            "a.source_index AS start_source_index,b.source_index AS end_source_index "
            "FROM review_intervals i "
            "JOIN frames a ON a.study_id=i.study_id AND a.position=i.start_position "
            "JOIN frames b ON b.study_id=i.study_id AND b.position=i.end_position "
            "WHERE i.study_id=? ORDER BY i.start_position,i.end_position,i.id",
            (study_id,)
        )]
        endpoints = sorted({
            position
            for interval in intervals
            for position in (interval['start_position'], interval['end_position'])
        })
        # Include only the two selected boundary images, never every image
        # between them. This bounds exports and does not imply a reviewed video.
        endpoint_clause = (
            " OR f.position IN (" + ",".join("?" for _ in endpoints) + ")"
            if endpoints else ""
        )
        rows = db.execute(
            "SELECT f.*,COALESCE(r.revision,0) AS revision,"
            "COALESCE(r.bookmarked,0) AS bookmarked,COALESCE(r.note,'') AS note,"
            "COALESCE(r.label,'') AS label,r.updated_at "
            "FROM frames f LEFT JOIN reviews r ON r.study_id=f.study_id AND r.position=f.position "
            "WHERE f.study_id=? AND (COALESCE(r.bookmarked,0)=1 "
            "OR COALESCE(r.note,'')<>'' OR COALESCE(r.label,'')<>''"
            + endpoint_clause + ") ORDER BY f.position",
            (study_id, *endpoints),
        ).fetchall()
        if not rows:
            raise ValueError("Save a bookmark, note, or reviewer-marked image interval before exporting.")
        if len(rows) > MAX_EXPORT_FRAMES:
            raise ValueError("This version exports at most 250 selected boundary/saved frames at once.")
        events = [dict(x) for x in db.execute(
            "SELECT position,revision,content,created_at FROM review_events WHERE study_id=? ORDER BY id",
            (study_id,)
        )]
        interval_events = [dict(x) for x in db.execute(
            "SELECT interval_id,action,start_position,end_position,note,created_at "
            "FROM review_interval_events WHERE study_id=? ORDER BY id",
            (study_id,)
        )]
        suggestions = snapshot_suggestions(db, study_id, {row['position'] for row in rows})
    images, items, cards = [], [], []
    endpoint_set = set(endpoints)
    byte_total = 0
    for row in rows:
        image = store.images / study_id / f"{row['position']}.png"
        if image.stat().st_size > MAX_EXPORT_IMAGE_BYTES:
            raise ValueError('Selected image exceeds the export image-size limit.')
        raw = image.read_bytes()
        if hashlib.sha256(raw).hexdigest() != row['display_sha256']:
            raise ValueError('Local normalized display image SHA-256 does not match its import identity.')
        byte_total += len(raw)
        if byte_total > MAX_EXPORT_BYTES:
            raise ValueError("Selected images exceed the 128-MiB export limit.")
        relative = f"images/frame_{row['position']:06d}.png"
        images.append((relative, raw))
        item = {
            "position": row["position"], "source_index": row["source_index"],
            "source_filename": row["filename"], "source_sha256": row["source_sha256"],
            "display_sha256": row["display_sha256"], "image": relative,
            "interval_boundary": row["position"] in endpoint_set,
            "review": {"revision": row["revision"], "bookmarked": bool(row["bookmarked"]),
                       "note": row["note"], "label": row["label"], "updated_at": row["updated_at"]},
        }
        items.append(item)
        frame_number = row['position'] + 1
        source_info = f" · source frame {row['source_index']}" if row['source_index'] is not None else ""
        label = html.escape(row['label'] or ('Interval boundary' if row['position'] in endpoint_set else 'Saved frame'))
        note = html.escape(row['note'] or 'No note.').replace('\n', '<br>')
        encoded = base64.b64encode(raw).decode('ascii')
        cards.append(
            f'<article><img src="data:image/png;base64,{encoded}" alt="Selected frame {frame_number}">'
            f'<div><p class="eyebrow">Frame {frame_number}{source_info}</p>'
            f'<h2>{label}</h2><p>{note}</p>'
            f'<p class="small">{html.escape(row["filename"])} · review revision {row["revision"]}</p>'
            '</div></article>'
        )
    interval_cards = []
    for interval in intervals:
        start = interval['start_position'] + 1
        end = interval['end_position'] + 1
        source_start = interval['start_source_index']
        source_end = interval['end_source_index']
        source_span = (
            f" · observed source IDs #{source_start}–#{source_end}"
            if source_start is not None and source_end is not None else ""
        )
        note = html.escape(interval['note'] or 'No interval note.').replace('\n', '<br>')
        interval_cards.append(
            f'<li><strong>Imported frames {start}–{end}</strong>'
            f'{html.escape(source_span)}. {note}</li>'
        )
    interval_section = (
        '<section><h2>Reviewer-marked image intervals</h2>'
        '<p>Only start and end image boundaries are included below. '
        'Interior images were not automatically reviewed or exported. '
        'Imported positions and source IDs are not capture timestamps or diagnosed lesions.</p>'
        '<ol>' + ''.join(interval_cards) + '</ol></section>'
        if intervals else ''
    )
    synthetic = bool(study['synthetic'])
    warning = '<p class="warning">SYNTHETIC TEST SEQUENCE · NOT CLINICAL DATA</p>' if synthetic else ''
    date = now()
    document = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{html.escape(study['title'])} · review</title>
<style>
{EXPORT_STYLE}</style></head><body><p class="eyebrow">CapsuleCompass · Research record</p>
<h1>{html.escape(study['title'])}</h1>{warning}
<p>{len(items)} selected boundary/saved frames and {len(intervals)} marked image intervals from {study['frame_count']} imported frames. This is a reviewer-selected summary, not a complete examination or a diagnosis.</p>
<p class="small">Source: {html.escape(study['source'])}<br>Exported: {html.escape(date)}</p>
{interval_section}
{''.join(cards)}
<footer>Notes and labels are reviewer entries. Imported model suggestions and their provenance are retained separately in review.json. Dataset annotations and model predictions are not automatically promoted into findings. No diagnostic model is bundled with CapsuleCompass {__version__}. Frame numbers indicate sequence positions, not measured timestamps.</footer></body></html>'''
    manifest = {
        "schema_version": 1, "application": "capsule-review", "application_version": __version__,
        "exported_at": date, "synthetic": synthetic,
        "study": {k: study[k] for k in ('id', 'title', 'source', 'frame_count', 'manifest_sha256')},
        "selection": "Bookmarked/noted frames plus interval boundary images only",
        "frames": items, "model_suggestions": suggestions,
        "intervals": intervals,
        "review_history": [{**e, "content": json.loads(e['content'])} for e in events],
        "interval_history": interval_events,
    }
    metadata = json.dumps(manifest, indent=2, ensure_ascii=False)
    metadata_bytes = metadata.encode('utf-8')
    document_bytes = document.encode('utf-8')
    if len(metadata_bytes) > MAX_EXPORT_METADATA_BYTES:
        raise ValueError('Review metadata exceeds the 32-MiB verification limit.')
    if len(document_bytes) > MAX_EXPORT_HTML_BYTES:
        raise ValueError('Review illustration exceeds the 180-MiB verification limit.')
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('review.html', document_bytes)
        archive.writestr('review.json', metadata_bytes)
        for relative, raw in images:
            archive.writestr(relative, raw)
    result = buffer.getvalue()
    if len(result) > MAX_EXPORT_ZIP_BYTES:
        raise ValueError('Review archive exceeds the 400-MiB verification limit.')
    return result
