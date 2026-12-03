# Capsule Review — active development plan

**1 December 2026.** This is the mutable development decision record. It does
not amend a frozen protocol or experimental result. Read the
[current status](PROJECT_STATUS.md) and [scientific synthesis](RESEARCH_COLLABORATION_BRIEF.md)
for delivered capabilities and evidence.

## Intended contribution

Build a dependable offline capsule-image research workbench in which another
researcher can inspect model proposals, see what was omitted, preserve human
observations separately, and reopen the complete review elsewhere. Investigate
whether a prospectively fixed selection policy retains more independently
referenced visible events at an equal selected-image budget.

The locked Galar 11–20 **10% primary** was negative: score-bin annotation-run
recall **49.35%** versus uniform **50.62%** across six positive-run examinations.
The favorable **25% secondary** was heterogeneous. Annotation runs are not
authenticated unique lesions, and selected-image count is not measured reader
time. Neither result is reopened by this development plan. Previously inspected
11–20 are not an untouched test; authors' reserved 61–80 remain unopened.

## Delivered foundation

The viewer supports local import, notes/bookmarks/intervals, score and detector
imports with provenance, six deterministic queue policies, omission inspection,
and portable project save/inspect/open. The two guarded policies establish
specific mathematical score/gap properties on generated inputs, not improved
medical recall. The generated handoff demonstrates restoration in a new
workspace; independent human usability remains unmeasured.

## 1. Candidate-span prototype, then a separate integration decision

**Question:** can an explicit grouping of repeated model proposals provide a
useful, inspectable selection behavior beyond existing score-diverse temporal
suppression? Ordinary redundancy reduction is established prior art. Do not
present grouping itself as methodological novelty.

The [generated-data core](CANDIDATE_CONSOLIDATION_PROTOTYPE.md) implements a
versioned configuration and result contract, with distinguishing and failure
examples. It remains outside the live selector menu and frozen evaluation
pipeline. Integration requires a useful behavior or explanation and the
reproducible project contract below.

- Define eligibility, source ordinal continuity, maximum candidate gap and total
  span, representative choice, tie rules, context allocation and exact-*K* fill.
- Preserve single-frame candidates. Bound chained groups and report dropped
  groups when candidates outnumber available slots; coverage of every group is
  impossible in that case.
- Charge every distinct context image to the same K and record why each image
  was chosen. A model-proposed span is not a lesion or a reference event.
- Compare the same generated scores and K with uniform, highest score,
  score-diverse and score-bin. Retain examples of both benefit and failure.
- Test exact K, deterministic output, discontinuities, long chains, boundary
  candidates, oversubscription, context collisions and malformed inputs. Reference labels
  and reviewer decisions must never enter selection.

**Engineering decision under standing authorization:** integrate only if the
prototype adds a useful behavior or explanation. Otherwise stop the method extension. Before any viewer integration,
persist all policy parameters, source identities and selected positions through
an exactly reproducible, backward-compatible project save/open. Current format
v1 has no selector-specific configuration field; a method name plus changing
defaults is insufficient.

## 2. Whole-examination handoff

The current portable format permits **25,000 imported images and a 512 MiB ZIP**;
the selector permits up to 200,000 positions. That is an explicit product limit,
not a measured claim that the application fails at every larger size.

Profile import, save, inspect and reopen on generated images of varied content
and realistic sizes. Use measured memory, disk, elapsed time and recovery
behavior to choose bounded streaming, segmented media or an explicitly declared
media-reference design. Do not merely raise the limits.

**Acceptance:** a declared full-examination scale (initial target at least
63,000 generated images where resources permit), reproducible installation,
exact media/state restoration, bounded resource use, useful progress/cancel,
and honest outcomes for corruption, interruption and insufficient disk.
Existing projects must remain readable. Pure-black highly compressible fixtures
alone do not qualify realistic I/O behavior.

## 3. Independent first-use task

Prepare one supported installation and generated review task: import/open,
inspect proposals and omissions, annotate, save, move, reopen and continue.
Observe a new person's completion, assistance required and interpretation
errors when an independent participant is available. Browser automation tests
mechanics; it cannot establish that a new researcher understands the workflow.
Fix observed obstacles before expanding features. Confirm the code and example
distribution terms before representing the project as freely redistributable.

## 4. Conditional scientific development

Keep selected-frame model comparison and complete-examination event retention
as separate studies with their own frozen inputs, references and resource
decisions. Generated software checks or scorer compatibility do not clear a
clinical study's prerequisites.

Before an external comparison, qualify source rights, complete chronology,
training overlap, patient/examination grouping, independent reference custody
and the actual positions at which the target is visible. A broad annotated
interval does not imply that every enclosed image depicts the finding.
Unknown/unassessed positions remain unknown. A small three-video source can
support descriptive feasibility, not a strong population-performance claim.

The existing [16-examination source audit](../research/docs/GALAR_DEVELOPMENT_SOURCE_AUDIT_20261105.md)
verified **11,147** selected original images, with
positive references concentrated in few exams. Verified image bytes do not
establish patient independence or complete original-video annotation coverage.
Keep those limitations explicit when choosing a new development source.

Freeze the scorer, target, policy, budget, comparators and failure handling
before outcome inspection. Include a fixed-scorer comparator to isolate the
effect of consolidation. Report per-examination results, short/singleton
references, candidate-hit versus final-hit losses, context rescue and worst-case
omissions. Qualified independent clinicians and any necessary institutional
permissions precede clinical interpretation or a reader study.

The prepared private 137-image review packet has not established an
expert-adjudicated reference standard. Recruitment and distribution remain
paused under the [current status](PROJECT_STATUS.md). No additional model sweep
on previously inspected Galar outcomes supplies independence.

## Comparables that shape these milestones

- [ProScan prospective multicentre study](https://pubmed.ncbi.nlm.nih.gov/38670743/):
  human workflow and patient-level outcomes are a later evaluation standard.
- [SEE-AI reader study](https://doi.org/10.1002/deo2.70346): readers reviewed full
  videos with overlays; its clinical sensitivity is not a selected-queue result.
- [FIAS3](https://doi.org/10.1109/ACCESS.2023.3240999): frame importance and sparse
  subset selection already exist; grouping alone does not establish novelty.
- [CVAT backup/restore](https://docs.cvat.ai/docs/dataset_management/backup/):
  complete transferable review state is an appropriate workflow comparator.
- [RARE-VISION source description](https://opara.zih.tu-dresden.de/items/64342f8d-b739-4055-8e7c-9d2dce0d39d4/full):
  the listed recordings exceed the current portable image-count limit. Published
  metadata does not establish this project's evaluation rights or reference access.

## Decision discipline

One bounded milestone at a time, with a concrete user task or prospective
question, meaningful acceptance checks and a stopping rule. Continue when work
removes an observed limitation or changes an interpretable research decision.
Park unchanged external blockers. A useful negative result is a legitimate
finish. PR counts, generated test counts and repeated status documents are not
scientific progress. This remains research software, not a clinical device.
