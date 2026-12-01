# Most dissimilar multi-turn centroid analysis

**Goal:** For every model/topic/turn, select the persona/mode centroid with maximum cosine distance from its matching baseline and expose the contributing answers.

**Design:** Recompute the existing normalized condition-centroid estimator from validated stored response embeddings. Rank all non-baseline conditions jointly, preserving ties within absolute tolerance 1e-12. Include every contributing run rather than inventing an answer for a centroid. Export winning conditions, candidate scores, selected and baseline response rows, a readable report, and a provenance manifest. Never modify source CSVs or existing centroid outputs. Default output: `dissimilarity_analysis_outputs/`; refuse existing output directories.

**Implementation:** `analysis/most_dissimilar_centroids.py` reuses the existing loader, embedding validation, and centroid calculation. `tests/test_most_dissimilar_centroids.py` tests the scientific selection and retrieval. README documents the command and interpretation; generated analysis is committed for review.

## Steps

- [x] Write failing tests for per-group selection across modes/personas, correct centroid distance, ties, full selected/baseline answer retrieval, and incomplete grids.
- [x] Implement the script, output protection, report and provenance; run targeted tests.
- [x] Run on all current multi-turn results, independently compare scores to the published centroid table, verify source hashes, and run the full test suite.
- [x] Review the change and prepare the draft PR. Rebased onto `origin/main` on 2026-12-02, excluding the two pre-existing `scripts` commits.

## Verification record

- 76 tests passed with `.venv/bin/python -m unittest discover -s tests`. An earlier run hit the existing `ManagedMultiTurnTests.test_startup_timeout_stops_process` timing failure; the unchanged test passed on the full rerun. Localhost test servers require execution outside the sandbox.
- Full analysis: 4,200 input responses, 720 candidates, 120 groups, 155 winning conditions, 21 tied groups, 775 selected answers and 600 baseline answers.
- Independently checked all candidate scores against the published centroid table and every winner set against its minimum-similarity conditions; all 1,375 answer rows match original source records. Input, output and code hashes verified.
- Fresh reviewer found a hard-coded five-run statement in the report; changed it to sample-size-neutral wording and regenerated outputs. No other findings.

## Main rebase verification

Re-ran the analysis after rebasing only the feature commit onto `origin/main`. Winners, answers, candidate scores and the readable report are byte-identical; refreshed the manifest for the base branch code hashes. Source hashes remain unchanged.

Full suite after rebase: `.venv/bin/python -m unittest discover -s tests` — 85 tests passed.
