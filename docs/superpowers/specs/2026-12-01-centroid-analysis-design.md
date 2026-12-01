# Final multi-turn centroid analysis

The user selected centroid-to-centroid comparison after discussing the distinction
from averaging individual response similarities. For each model, topic and turn,
normalize each response embedding, average the five runs within each mode/persona,
and normalize each resulting centroid. Compare every personalized centroid with
the shared baseline centroid by cosine similarity. Keep personas and turns
separate; take an equally weighted mean across turns for the overview.

There are seven centroids per model/topic/turn: one baseline and six personalized
conditions. Baseline-to-baseline similarity is one by definition, not an estimate
of run consistency. No pairwise consistency or response-to-centroid average is
part of the final analysis. Centroid cosine gives one descriptive value per cell;
do not carry over the old response-level SD bands as uncertainty for this value.

Approaches considered in the conversation: individual responses versus baseline
centroid (previous output), all response pairs (previous alternative), and cosine
between condition centroids (user-selected final method). The latter summarizes
condition-level response directions and is the requested analysis.

Add a dedicated reproducible command using existing CSV validation and validated
stored embeddings. Preserve source CSVs. Publish twelve graphs with inside legends,
turn-level long and wide tables, a 36-row overview, centroid vectors, coverage,
and a manifest documenting inputs and method. Archive the previous output directory
under ignored .cache before replacing it with one flat final output set.
Keep legacy code available but label it superseded in the README. Prior power
planning refers to the former estimator and needs reassessment for this method.
