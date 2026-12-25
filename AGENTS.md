# Working on Capsule Review

This public repository contains a **local research viewer** plus a historical, versioned scientific record. It is not a validated medical device. Start with [README](README.md), [methods](docs/METHODS.md) and [results](docs/RESULTS.md).

## Preserve evidence and safety

- **Never claim clinical benefit without independent clinical evidence.** The locked Galar 11–20 **10% primary** showed no advantage over uniform sampling. An annotation run is not a verified lesion; an image-review budget is not measured clinician reading time. No model is promoted for clinical use; the gut-position weights are published on Hugging Face for research use only.
- Keep real medical images, individual labels, model scores, checkpoints (other than the published gut-position weights, which live on Hugging Face, not in Git), private source manifests and patient-related metadata **out of public Git and CI**. Do not upload, publish or email medical images on behalf of the user without explicit authorization and verified data-use requirements.
- Galar **61–80** was used for two locked tests on 15 December 2026 (gut position and short bleeding events). It is no longer an untouched holdout: keep its labels out of training and tuning (the VCEBench rerun relies on this). An earlier archive-wide CRC check decompressed their CSV bytes, as [disclosed in the source-run audit](research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed); do not describe those files as never accessed. Do not retune against inspected 11–20 or reuse them as an untouched holdout. Examination-disjoint is not authenticated patient-disjoint; unknown labels remain unknown.
- Original dated reports, frozen experiment locks and aggregate outcomes (including negative results) are scientific records. Do not overwrite, delete, quietly relabel or move them in a way that breaks verification. Mutable summaries (README, `docs/`) may be shortened, with history retained in Git.

## Engineering priorities

- Maintain a readable **core viewer** under `src/capsule_review/` and keep current installation and usage guides in `docs/`. Research protocols, methods and reports live under `research/`; most `scripts/` are research utilities, not current model pipelines.
- **Do not generate another roadmap, audit or documentation-only PR merely to show activity.** Each change needs a specific verified defect, meaningful usability improvement, approved data gate, or prespecified scientific question. Prefer consolidating existing entrypoints over adding files. Avoid speculative model/seed sweeps on previously examined sources.
- Preserve an offline/local-only architecture. The app has no shared-user authentication or encryption, so do not turn it into a hosted clinical service.
- Keep changes scoped and reversible; use a branch/PR, pass Python 3.11–3.13 checks, browser/local-model tests and the public-source privacy gate before merging. Update `README.md` or `docs/RESULTS.md` only when the active scientific state materially changes.
- Historic manual source-acquisition GitHub Actions are **not** an invitation to transfer protected clinical images. Do not delete or reactivate them until source/provenance, dependencies, safety and historical reproduction needs are checked.

## Authoritative records

[Original locked study](research/docs/GALAR_UNSEEN_11_20_RESULTS.md) · [Research question/protocol](research/docs/RESEARCH_PROTOCOL.md) · [Verified selected sources](research/docs/GALAR_DEVELOPMENT_SOURCE_AUDIT_20261105.md) · [User guide](docs/USER_GUIDE.md) · [Public release boundary](docs/PUBLIC_RELEASE_SAFETY.md)
