# Final centroid analysis implementation plan

**Goal:** Run the user-selected centroid-to-centroid analysis and replace the output clutter.
**Architecture:** A dedicated command reuses input and embedding validation, computes condition centroids, and publishes one flat result set after archiving existing outputs.
**Tech stack:** Existing Python, NumPy, pandas, matplotlib.
**Spec:** ../specs/2026-12-01-centroid-analysis-design.md

## Constraints and verification

- Preserve all source responses, stored embeddings, and unrelated local edits.
- Fail on zero centroids, incomplete conditions or inconsistent run coverage.
- Baseline reference is 1; overview weights turns equally; no old SD bands.
- Verify exact synthetic centroid geometry distinguishes the old estimator.
- Verify archived outputs are retained and input hashes do not change.

## Tasks

- [x] Add failing numerical tests for normalized condition centroids, separate
  personas/turns, baseline identity, and invalid coverage/zero vectors.
- [x] Implement analysis/multi_turn_response_analysis_centroid.py and documentation.
- [x] Run focused and full unittest suites; execute analysis on all source CSVs.
- [x] Independently verify numeric exports, provenance, coverage and unchanged
  inputs; inspect Qwen/books graph and a second model/topic.
- [x] Archive old outputs and publish the verified flat final set.

## Verification record

All 840 centroids were independently recomputed from 4,200 source vectors; all 720 personalized scores and 36 equally weighted overview means were verified. Input hashes were unchanged. All 50 previous output files were archived with matching hashes. Independent review confirmed numerical results; its resolved-input-symlink safety finding was fixed with a failing-then-passing regression test.
