# Full-span and saved-image exports

Two opt-in exports complement **Export review** (saved images plus interval endpoints, described with its verifier in [Export evidence receipt](EXPORT_EVIDENCE_RECEIPT.md)). Neither replaces the other, and none reconstructs video frames that were never imported. All three are private: keep the ZIPs off public services.

| Export | Contains | Typical use |
| --- | --- | --- |
| Export review | Saved images and interval start/end images (250-image limit) | Illustrated summary; frozen research comparisons |
| **Export full spans** | Every imported image inside each active interval, plus all saved images, each once | Keep the evidence inside marked spans |
| **Export saved images** | Only images with a saved bookmark, note or label; intervals kept as context, not expanded | Larger saved sets without interval interiors |

## Why full spans exist

In the inspected 512-image Galar 23 replay, Export review kept 79 images and left out 216 imported interval-interior images. A later private replay on the original pixels confirmed that the full-span archive keeps 295 images, matches all 79 earlier images byte for byte, and retains 2 of the 4 blood-positive reference images that the boundary-only export missed. That used 295 rather than 79 images, so it is not a matched-workload comparison, and the private reconstruction did not call the production API. [Replay and limits](../research/docs/GALAR23_FULL_SPAN_REAL_PIXEL_REPLAY.md).

## Using them

Save any draft first (the buttons try automatically). The server writes the ZIP to a temporary folder, reopens and verifies it, streams it to the browser and deletes the folder. A failed check deletes the partial archive.

Extract the whole ZIP before opening `index.html`. `evidence.json` holds source identities, per-image retention reasons, review revisions, interval history and model-suggestion provenance; `images/` holds the normalised display PNGs. Suggestions stay model claims, separate from human entries. An export is an evidence selection, not a workspace backup or proof that anyone viewed an image.

## Verifying

Full-span archive, with the trusted complete manifest from `GET /api/studies/{id}/manifest`:

```bash
python scripts/verify_full_span_evidence.py --archive /private/full-span-evidence.zip \
  --study-manifest /private/complete-study.json --output /private/new-full-span-aggregate.json
```

It rejects missing, duplicated, modified or unexpected members, wrong image hashes, changed source identities or histories, omitted span positions and wrong retention reasons. The output is aggregate-only and never overwritten.

Saved-image archive, in Python: `capsule_review.full_span_evidence.verify_saved_evidence(archive_path, trusted_complete_study_manifest)`. The full-span verifier deliberately rejects this format.

Both check the exported display bytes against the trusted manifest; they do not re-hash unexported source files or prove provenance beyond that manifest. The restricted generated-review mode does not expose these routes.

## Limits

Both stream to disk instead of holding the archive in memory. Bounds: 50,000 images, 8 GiB of image bytes, 32 MiB per image and 64 MiB of metadata. Export review and Verify evidence keep their own limits: 250 images, 128 MiB of selected PNGs, 96 MiB per PNG, 32 MiB JSON, 180 MiB HTML and 400 MiB per ZIP. Normalised PNGs can be much larger than source JPEGs. These are safety bounds, not a scalability guarantee or a workload policy.

## Tests

Public tests drive the real import, bookmark, interval, all three exports and the verifiers. A generated 512-image sequence reproduces the Galar 23 plan: 79 boundary-only images versus 295 full-span images. Corrupted or missing PNGs, images changed after import, the no-interval case and temp-file cleanup are tested, and saved-image export is tested with exactly 251 saved images and mixed interval context. The browser smoke downloads both main formats and confirms an interior image appears only in the full-span ZIP. None of this measures model performance, run recall, patient independence or reading time.
