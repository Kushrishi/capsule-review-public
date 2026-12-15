# Export evidence receipt

**Verify evidence** checks that a review export matches its saved history, and says plainly what the export leaves out. It is engineering verification, not clinical validation. Other export formats are in [Full-span and saved-image exports](FULL_SPAN_EVIDENCE_EXPORT.md).

**Export review** contains only explicitly saved (bookmarked, noted or labelled) images plus the start and end images of each marked interval. It does not contain interval interiors. The receipt rebuilds that fact from the ZIP, the saved event history and the complete local study manifest, and fails rather than reporting success if they disagree. It never reads reference labels, assumes an image was viewed, or infers capture time.

## In the viewer

**Verify evidence** becomes available once a frame is saved or an interval is marked. The local app writes the real review ZIP to a private temporary folder, reopens it with the same reader as the CLI, compares it with the complete manifest and history, then deletes it. The browser receives aggregate counts only: how many interval-interior images were omitted, and nearest-selection distances beside a uniform selection of the same size. Any change to a bookmark, note or interval invalidates the result. Failures say the evidence was not verified.

## From the command line

Use this to check an archived ZIP from another time. Save the complete manifest from `GET /api/studies/{study_id}/manifest` on the trusted original installation; it holds private identifiers, so never commit it.

```bash
python scripts/audit_review_evidence.py --review-zip /private/review.zip \
  --study-manifest /private/study.json --output /private/evidence-receipt-new.json
```

The output must not exist. The receipt is aggregate-only and deterministic: no study IDs, filenames, source indices, per-image hashes, notes or scores.

## What is checked

- ZIP members: every PNG is re-hashed against its stored display SHA-256; unexpected or duplicate members are rejected.
- Manifest: every imported row is present in order, and the importer's identity checksum (filename, source SHA-256, position, optional source index) is recomputed and compared with both manifest and export. Original source bytes are not re-read.
- History: saved-frame events replay with exact revision steps to the final state. The exported set must equal current saved images plus active interval endpoints. Dropped, inserted or forged entries are rejected.
- Intervals: creation and deletion history must reconcile with active intervals and source-index boundaries.
- Counts: saved images, interval boundaries and overlap, unique positions within spans, interior images not exported, and the longest run of omitted positions.
- Coverage: mean, 95th-percentile and maximum distance to the nearest selected image, and the share of positions within 1 and 5, against uniform midpoints at the same K. This is an ordinal comparison, not pathology recall.

## Limits

The receipt proves consistency between the supplied manifest and the export. It cannot authenticate where source images came from, re-hash unexported pixels, or detect a history that was replaced together with every other input; the export is not signed. Keep the original workspace and private source receipts when stronger provenance is needed. The corrected-label Galar evaluation is a separate frozen protocol ([interval evidence audit](../research/docs/INTERVAL_EVIDENCE_AUDIT.md)); this tool does not bypass its data gate or open examinations 11–20 or 61–80.

## Tests

```bash
python -m pytest -q tests/product/test_evidence_receipt.py tests/product/test_interval_evidence.py \
  tests/product/test_interval_evidence_export_integration.py
```

The tests build a real local study with revisions, a cleared review and an interval, export through the FastAPI route and generate a receipt. Dropping a saved frame, editing a note or revision, forging interval history, changing a manifest identity or adding a ZIP member must each fail. They run on Python 3.11–3.13 in CI.
