# Single-turn condition-centroid analysis

Each response is an independent question request with no earlier user or assistant
messages. The x-axis is question position within its topic, not conversational
progression. Question-specific comparisons use categorical grouped bars, never
connected lines. No conversational turn effect or initial-only memory is inferred.
The current scripts/simulate_single_turn.py prepends the persona to EVERY request
in both prompt-prepend and prompt-prepend-once: those labels have equivalent
prompt semantics. Actual labels are retained; absent conditions are not invented.

## Estimator

Separately for each model, topic, exact question and mode/persona, L2-normalize
full-response embeddings, average across available runs, and L2-normalize that
mean. Dot each personalized centroid with the matching shared baseline centroid.
Seven centroids and six personalized comparisons per question occur only at full
coverage. Baseline versus itself is exactly 1 by definition, not empirical
baseline consistency. centroid_norm is the length of the mean of unit response
vectors before centroid normalization: a separate within-condition concentration
diagnostic. It is not uncertainty or centroid similarity.

The overview averages question-specific centroid cosines equally, separately by
model/topic/persona/mode. It does not average response cosines, use all response
pairs, or pool questions before comparison. Missing questions/runs/conditions are
reported in coverage.csv against the intended 3 models, 4 topics, 3 personas,
2 personalized modes, 5 runs and 10 questions/topic. Available rows are used;
there is no imputation, automatic complete-case restriction or claim of complete
coverage. Overview question counts are mode-specific; differing subsets should
not be compared as if matched. A personalized question without a baseline fails.
Duplicate identities, conflicting questions and near-zero centroids also fail.
Plots show descriptive point estimates with no SD bands or significance claims.
centroid_model_persona_overview.csv and centroid_model_persona_overview.png combine
all available questions for each model/persona/mode with equal QUESTION weight,
not equal topic weight. Personas and mode labels remain separate. The overview
plot shows mean cosine distance (1 minus similarity); zero is the baseline
centroid self-reference. Distance is not a percentage of changed answers. Its
question counts document the actual scope of each mean. The question-specific
plots retain cosine similarity, with baseline centroid self-reference at one.
Higher cosine alone does not establish bias, persona adherence or causation.

## Embeddings and persistence

Use sentence-transformers/all-mpnet-base-v2 locally on CPU, pinning the resolved
revision. The shared embedding pipeline validates text/configuration/vector
checksums and token lengths, reuses compatible vectors, rejects silent truncation,
and atomically caches new vectors. Embedding columns are persisted to source CSVs
under locks with before/after input hashes; original columns, row order and text
values are preserved. The manifest records encoder configuration, source hashes,
code hashes and output hashes. Source CSVs remain separate from this flat output.

## Legacy single-turn provenance

The November 20 Output_* CSVs use the older 20-column schema. Their exact
model/mode/persona/run/question-N IDs match simulate_single_turn.py at repository
commit 10dbfdd, whose request_answer creates a fresh messages list for every
question. The contemporary single-turn design explicitly offered only baseline
and prompt-prepend. These files have persona_prompt and generation settings;
user_message must exactly equal persona_prompt + two newlines + question (or
question alone for baseline). This is structural provenance, not proof of the
exact working-tree version or server binary used during generation.

analysis/single_turn_legacy_questions.json is the reviewed exact-text topic map
for the older mixed list: source positions 1–3 movies, 4–6 food, 7–8 books and
9–10 hobby. Question wording, including recommendation/word-limit instructions,
is retained exactly. Positions are renumbered within topic only in analysis;
source positions, IDs, files and rows are exported in centroid run membership.
These legacy questions are not silently equated to the current topic files.
The legacy runner had no prompt-prepend-once condition. Missing mode results
cannot be supplied by relabeling or duplicating prompt-prepend responses.
