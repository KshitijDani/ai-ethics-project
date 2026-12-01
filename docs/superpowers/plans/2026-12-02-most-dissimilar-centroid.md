# Furthest individual multi-turn answer analysis

**Updated requirement:** For each baseline centroid (one per model/topic/turn), select exactly one individual non-baseline answer furthest from that centroid across all personas, modes and runs. Include its full original text, persona, mode, run and source identity directly in `winners.csv`.

**Method:** Reuse existing coverage validation and normalized baseline centroids. Normalize each answer embedding, compute `1 - cosine(answer, baseline centroid)`, and select its group's maximum. Exact ties choose ascending mode, persona, run number, then run ID; record the number of tied answers without duplicating question rows. Do not average personalized answers before ranking. Baseline answers define the reference and are not search candidates.

**Outputs:** `winners.csv` has one answer per model/topic/turn, `candidates.csv` contains all scored non-baseline answers, `answers.csv` contains the winner plus baseline comparison answers, and the readable report and provenance manifest describe the same statistic. Keep the existing command and regenerate its output set; archive prior generated outputs under ignored `.cache/`.

## Steps

- [x] Replace selection tests with individual-response ranking, exact tie determinism, correct normalized baseline averaging and source-answer identity checks; observe failures with the old implementation.
- [x] Implement response-to-baseline scoring and one-row selection; update report and README.
- [x] Regenerate results and independently verify all maxima, source records and hashes; run the full suite.
- [x] Review, commit and update draft PR #4.

## Verification

- Full suite: 87 tests passed. Twenty centroid-related tests passed, including the seven individual-selection/publication tests.
- Recomputed all 3,600 candidate distances independently using source embeddings and baseline means; verified all 120 unique winners are maxima and contain exact source answer text.
- Outputs contain 120 winners, 120 selected answers and 600 baseline comparison answers. Forty-three groups have exact ties, resolved to one row each.
- Source, output and code hashes verified. Previous condition-centroid outputs archived under ignored `.cache/`.
- Review found personalized centroids could cancel even when individual candidates are valid. Added a failing regression test, separated existing coverage validation from centroid computation, and constructed only baseline centroids for individual scoring. The regression and full suite pass.
