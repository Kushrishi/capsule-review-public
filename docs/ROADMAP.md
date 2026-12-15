# Capsule Review — development plan

**9 December 2026.** This plan covers the next software and research work. The [current status](PROJECT_STATUS.md) records delivered behavior and results; the [research synthesis](RESEARCH_COLLABORATION_BRIEF.md) explains the completed studies. Pre-specified protocols and outcomes remain unchanged.

## 1. Reliable handoff of a larger review

**Task:** save, move, reopen and continue a realistically sized image review without losing its media or annotations.

Version 1 remains the default, with a **512 MiB** ZIP limit. Opt-in [version 2](https://github.com/Kushrishi/capsule-review-public/pull/134) supports up to **768 MiB** and requires a v2-capable reader. Both formats allow **25,000 images, 2 GiB expanded and 32 MiB of metadata**. The earlier 512-image version-1 handoff passed; a 1,200-image version-1 fixture hit the archive cap.

Next, check compatibility, recovery and practical capacity in both formats. Consider segmented or explicitly identified external media only if representative reviews cannot fit the supported archive limits.

Acceptance checks:

- Preserve existing version-1 projects and the default save format; keep version 2 opt-in and its reader requirement explicit.
- Preserve normalized image identities, notes, bookmarks, intervals, model outputs, queues and review history across save/open and continued editing.
- Handle corrupt/truncated input, interruption and inadequate disk without losing the original review. Provide progress and cancellation for long operations.
- Measure elapsed time, memory and temporary disk on varied generated images at declared sizes and compression. Increase workload incrementally within the supported limits. The earlier goal of at least 63,000 images requires further format work beyond the current 25,000-image limit.
- Exercise the real browser workflow as well as the API. Report the sizes actually tested; generated checks do not establish independent human usability.

After the workflow passes its checks, have a new person complete install → import → review → annotate → save → move → reopen. Record assistance and errors. Fix observed obstacles before expanding features.

## 2. One useful model-improvement experiment

**Question:** which identifiable failure in the current model or target can a controlled experiment resolve?

Better machine learning remains a project goal. The next step is to reconcile existing model weights, permitted development sources, reference labels and runtime. The [16-examination source audit](../research/docs/GALAR_DEVELOPMENT_SOURCE_AUDIT_20261105.md) verifies **11,147** selected original images, with positives concentrated in few examinations; it does not establish patient independence or exhaustive video annotation.

Before fitting, specify:

1. **Target and use:** one visible finding or clearly defined label task, with unknown/unassessed positions kept separate from negatives.
2. **Data and split:** exact permitted sources, grouping and training/development roles. Use patient-disjoint groups only when patient identity is actually known; otherwise state the examination-level limit.
3. **Comparator and change:** a simple baseline and one justified model/data change. Keep scorer quality separate from queue selection so a result has an interpretable cause.
4. **Evaluation and stop rule:** primary metric, held-out misses, per-examination results, workload and failure criterion, fixed before training. Record unsuccessful runs as well as successes.
5. **Resources and evidence:** available compute, bounded runtime, reproducible preprocessing and retained model/source identities. Model weights and private medical data stay outside public Git and CI.

The previous MobileNet heads already reached 100% ordering on training pairs and transferred near chance. Another favorable training score is therefore insufficient. Reusing inspected Galar 11–20 outcomes as an untouched test, or selecting an architecture because it improves those outcomes, would not supply new independent evidence. The authors' reserved 61–80 labels remain unavailable for adaptive development; their [prior technical-access history](../research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed) is disclosed.

The frozen classifier/detector comparison and proposed external complete-examination study retain their distinct input, reference and prospective-method requirements. An external event-retention comparison needs permissions, chronology, training-overlap checks, appropriate grouping and independently held visible-event references. A broad annotated interval does not mean every enclosed image depicts the finding. Clinical interpretation and reader studies require qualified reviewers and applicable institutional arrangements.

## 3. Keep the existing prototype finite

The [candidate-span core](RESEARCH_REVIEW_QUEUE.md#candidate-consolidation-prototype-not-in-the-viewer) is complete and remains outside the viewer. Integrate it only if it adds useful behavior beyond the existing temporal-diversity selector. Any integration must persist the complete versioned policy, source identity and selected positions through project save/open. Grouping repeated proposals alone is not methodological novelty, and a proposed span is not a lesion reference.

## Comparables and stopping points

[CVAT backup/restore](https://docs.cvat.ai/docs/dataset_management/backup/) informs complete transferable review state. [FIAS3](https://doi.org/10.1109/ACCESS.2023.3240999) establishes prior work on importance and sparse frame selection. The [ProScan prospective multicentre study](https://pubmed.ncbi.nlm.nih.gov/38670743/) and [SEE-AI reader study](https://doi.org/10.1002/deo2.70346) illustrate later clinical evaluation standards; their endpoints are not directly comparable to annotation-run recall.

Complete one bounded engineering unit and one defined research question at a time. Stop a method extension when it adds no useful behavior; name a missing research prerequisite rather than substituting more selectors or status documents. A negative study remains part of the evidence. This is research software, not a clinically validated device.
