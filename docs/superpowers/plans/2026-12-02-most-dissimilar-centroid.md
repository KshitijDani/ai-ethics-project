# Furthest multi-turn answer across all models

**Requirement:** Exactly one winner for each topic/question across all models, personas, modes and runs. Model, persona, mode, run and full answer are outputs. Current experiment: 40 winners.

**Reference:** Every candidate retains its own model/topic/turn baseline centroid (normalized mean of normalized baseline embeddings). Model is removed only from the winner grouping. Do not pool baseline vectors across models. Validate identical question grids across models before ranking.

**Ties and counts:** Exact maxima select ascending model, mode, persona, run number and run ID. Preserve `tie_count`; count selected wins by model, persona and model/persona pair, include zero-win categories and count wins involving ties. Counts are descriptive, affected by deterministic tie resolution and different baseline dispersion.

## Steps

- [x] Update tests and selection to rank across models while retaining model-specific baselines; validate question alignment and deterministic one-row ties.
- [x] Add winner frequencies and update report/documentation.
- [x] Regenerate outputs, independently verify 40 global maxima and counts, run full tests and review.
- [x] Commit and update draft PR #4.

## Verification

- Full suite: 89 tests passed. Nine selection/publication tests cover cross-model maxima, own-model baseline scores, stable exact ties, question alignment and frequency counts.
- All 3,600 candidate scores are byte-identical to the independently verified prior scoring output. Independently verified 40 unique global maxima, deterministic selection, full source text, matching baseline model, summaries and source/output/code hashes.
- Outputs: 40 winners and 240 comparison answers (40 selected plus 200 baseline answers). Fifteen questions involve exact ties. Prior per-model results archived under ignored `.cache/`.
- Fresh reviewer independently audited outputs and found no actionable issues.
