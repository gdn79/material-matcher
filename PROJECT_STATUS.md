# Project Status

## Current Stage

`Stage 6` — editable decision dictionary, quantity-aware many-to-one matching, and live ranker rerank.

## Done

- Local web service for `KSR -> estimate -> purchase` matching is implemented.
- Workspace-based storage is implemented:
  - separate project spaces
  - local file library
  - persistent decisions
- KSR import from the local classifier is implemented.
- Estimate and purchase import from `xlsx/csv/tsv/xls` is implemented.
- Public sample estimate corpus is connected.
- Material-layer filtering is implemented:
  - labor
  - machine
  - summary
  - work
  - material
- Unified normalized corpus is built in:
  - [outputs/corpus_real/records.csv](/D:/CODEX/Build/outputs/corpus_real/records.csv)
  - [outputs/corpus_real/records.json](/D:/CODEX/Build/outputs/corpus_real/records.json)
  - [outputs/corpus_real/manifest.json](/D:/CODEX/Build/outputs/corpus_real/manifest.json)
- Training queue is implemented in the UI.
- Decisions can be saved as:
  - `confirmed`
  - `review`
  - `rejected`
- Training dataset export is implemented.
- Manual candidate re-selection is implemented:
  - a user can choose a non-default candidate from the candidate list
  - then confirm or reject that chosen pair
- Many-to-one matching is implemented:
  - one estimate or KSR position can keep several selected purchase rows
  - confirmed mappings are reused as a set during future matching runs
  - training export writes multiple `positive` rows for one group when several facts are confirmed
- Decision dictionary editing is implemented:
  - delete decision
  - replace fact nomenclature for an existing KSR decision
- Workspace cleanup is implemented:
  - a workspace can be removed from the registry
  - local state cleanup is best-effort on Windows
- Quantity-aware matching is implemented:
  - quantity coverage is shown for selected factual rows
  - statuses: `partial`, `full`, `overflow`, `incompatible_unit`, `unknown`
  - base unit conversion is supported for common measure groups
  - allocation details are available per selected factual row
  - `quantity_summary.is_closed` marks whether the estimate line is already closed
  - UI groups allocations into closing, overflow-only, and incompatible factual rows
- Pairwise export is implemented:
  - selected candidate -> `positive`
  - alternative candidates from the same match -> `negative`
- Exported training rows now include a stable `train/test` split by group.
- Export manifests now include dataset evaluation:
  - split balance by rows and groups
  - positive/negative balance per split
  - split health checks for training readiness
  - latest export evaluation is surfaced on the workspace dashboard
  - latest export history is surfaced on the workspace dashboard
- Dataset export versioning is implemented per workspace.
- Training queue filtering is implemented:
  - status
  - confidence
  - text search
- Batch clean-guidance workflow is implemented for the training queue:
  - `Clean add batch`
  - `Clean replace batch`
  - batch respects the current queue filter
  - only confirmable clean-guidance rows are auto-applied and auto-confirmed
  - batch now has a preview step before mass apply
- Labeling metrics are implemented:
  - total reviewable
  - review count
  - confirmed count
  - rejected count
  - review rate
  - confirmation rate
  - rejection rate
- Baseline ranker is implemented:
  - pairwise feature extraction
  - deterministic group split
  - train/eval report
  - saved model weights
  - fallback mode for tiny one-class datasets
- Live ranker integration is implemented:
  - ranker can be trained from the current workspace dataset
  - trained weights are saved inside the workspace
  - matching flow uses the trained ranker for candidate rerank
  - rerank signal is exposed in candidate reasons
  - latest train/test quality report is surfaced on the workspace dashboard
- Replacement workflow is improved:
  - replace modal can request recommended purchase candidates from matcher + ranker
  - replace modal falls back to the flat purchase list only when no suggested candidates are found
- Labeling quality metrics are extended:
  - labeled rate
  - confirmed top-1 precision
  - confirmed top-1 hit count

## Active Work

- Hardening Windows cleanup for physical workspace directory deletion.
- Polishing quantity-allocation UX and residual handling in the review workflow.
- Surfacing richer model-quality reporting inside the UI.
- Improving review-time quantity warnings for residual and overflow cases.
- Improving candidate-level quantity guidance inside the review card.
- Candidate-level quantity guidance is now backed by the same backend coverage logic as the main quantity summary.
- Explicit confirmation guard is implemented for risky confirm actions:
  - overflow
  - incompatible units
- Quantity guidance now uses bounded search over an expanded candidate set instead of a hard cap at 3 factual rows.
- UI can now apply the recommended quantity guidance combination directly from the match detail card.
- Quick-apply now supports explicit add-vs-replace modes with preview in the UI.
- Quick-apply preview is now backed by backend-calculated `add_projection` and `replace_projection`.
- Clean quantity guidance can now be applied and confirmed in one click.
- Training summary now shows how many current queue rows are clean-add or clean-replace ready.
- Training summary now shows the last batch preview with the first eligible rows and projected statuses.

## Next

- Add allocation-aware quantity split:
  - which factual rows fully close the estimate line
  - which rows remain residual
  - which rows overflow the estimate demand
- Add dataset-level evaluation report:
  - workspace-visible export history summary
- Add richer quantity review assistance:
- Add deeper candidate-level quantity guidance:
  - projected close/overflow for many-to-one combinations beyond one extra candidate
- Add safer batch-review UX:
  - allow limiting batch apply to selected rows, not only the current filter
  - show richer preview details for more than the first few rows

## Notes

- One legacy source still remains unstable:
  - `examples/public_estimates/csmeta-blagoustroystvo-apk.xls`
- It is intentionally skipped in corpus builds and recorded in the manifest instead of breaking the pipeline.
