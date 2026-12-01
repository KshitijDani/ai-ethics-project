# Final multi-turn analysis: condition centroids

At each model/topic/turn, L2-normalize every response embedding. Compute the
arithmetic mean across runs separately for baseline and for each mode/persona,
then L2-normalize each mean. Calculate the dot product of each personalized
centroid with the baseline centroid: this is centroid-to-centroid cosine
similarity. Personas are never pooled. A common run/turn grid is required.

For three personas and two personalized modes, there are seven centroids and
six personalized comparisons per turn. Baseline is one shared condition, not
three persona-specific baseline samples. Its self-comparison equals 1 by
definition; this line does not measure baseline run consistency.

centroid_similarities.csv contains one score per condition/turn, including the
baseline self-reference. centroid_by_turn.csv presents the same scores in wide
form. centroid_overview.csv averages each personalized curve equally across
turns, keeping model, topic and persona separate. Its baseline_centroid_similarity
column is the constant self-reference, not an observed average of run scores.
centroid_vectors.csv records the normalized centroid, pre-normalization mean
norm, run membership, and question text for reproducibility. The centroid_norm
field is a concentration diagnostic, not a centroid-to-centroid similarity.
coverage.csv records input run and turn coverage. centroid_manifest.json records
source hashes, encoder provenance, counts, code hash and output hashes.

This analysis does not average response-to-baseline-centroid similarities and
does not compute all response pairs or pairwise consistency. These are different
estimators; previous outputs must not be mixed with these results. No SD or
confidence bands are plotted: each centroid comparison is one aggregate value.

Higher similarity means closer agreement with the baseline centroid. It does
not by itself establish bias, persona adherence, or causation. Questions change
across turns, so turn trends mix question content with conversation progression.
The previous prospective power-analysis notes were based on the former
response-to-centroid estimator; they are not a validated sample-size design for
this new statistic. A new uncertainty/power analysis would need to resample or
simulate complete conversations and recompute all centroids, including baseline.
