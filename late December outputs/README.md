# Late December centroid analysis

The inputs are the nine late December RunPod CSVs in `data/<model>/<mode>/`.
They contain 25,200 responses from 2,520 conversations across Gemma, Ministral,
Qwen, four topics, and ten turns. Every model/topic has 30 shared baseline
conversations and 30 conversations for each persona in each personalized mode.

## How to read the results, step by step

1. **Choose one model, topic, and persona.** Open the [centroid overview](outputs/centroid_overview.csv)
   in a spreadsheet and filter `model` and `topic`. Keep the persona you
   want to compare and the row with `persona=baseline`. You should see
   three rows. The CSV names `prompt-prepend` and `prompt-prepend-once`
   correspond to **Prepend each turn** and **Prepend once** in the plots.
   The baseline is shared by all personas for that model and topic.
2. **Compare the two averages.** Read `mean_centroid_cosine_to_baseline`
   for each personalized mode, then read its `mean_centroid_cosine_ci95_low`
   and `mean_centroid_cosine_ci95_high`. A higher cosine means the mode's
   responses were closer in embedding space to the baseline responses. The
   overview gives equal weight to all ten turns. The baseline row has a
   value of 1 and blank cosine CI fields because it compares the baseline
   centroid with itself.
3. **Read the direct mode comparison.** Apply the same model, topic, and
   persona filters in the [mode difference overview](outputs/mode_difference_overview.csv).
   `mean_centroid_cosine_difference` is **prepend each turn minus prepend
   once**. A positive value favors prepend each turn for closeness to
   baseline. A negative value favors prepend once. Compare
   `mean_difference_ci95_low` and `mean_difference_ci95_high` with zero.
   If both bounds are on the same side, the paired 95% CI supports that
   direction for this comparison. If the interval includes zero, the
   direction remains uncertain at that level. Use this paired interval
   for the comparison because both modes use the same baseline.
4. **Find where the difference appears.** Open the matching
   `<model>__<topic>__centroids.png` and pick the column for your persona.
   The top row plots centroid cosine to baseline by turn. The solid blue
   line is prepend each turn, the dashed orange line is prepend once, and
   the dotted line at 1 is the baseline self-reference. The bottom row
   plots the direct difference with a dotted line at zero. Shading in
   both rows shows pointwise 95% CIs. To read the exact numbers and see
   the question asked at a turn, use the [turn-level centroid table](outputs/centroid_by_turn.csv)
   and the [turn-level difference table](outputs/mode_difference_by_turn.csv).
   Each turn asks a different question, so use the question text when
   interpreting peaks and dips.
5. **Check how much responses varied.** Open the matching
   `<model>__<topic>__run_sd.png`. In the top row, each line is the mean
   cosine of individual responses to their own condition's centroid.
   Each scored response is held out of that centroid. The band is
   **±1 sample SD**, so a wider band means more run-to-run spread in
   those cosine scores. In the bottom row, a higher mean embedding
   vector norm means the response embeddings cluster more tightly.
   The bands in that row are **95% CIs**. Both rows include the actual
   baseline response statistics in gray.
6. **Use the SD that matches the question.** In the turn-level centroid
   table, pair `mean_response_cosine_to_own_centroid` with
   `sd_response_cosine_to_own_centroid` for within-mode consistency at a
   specific turn. Use `*_response_cosine_to_baseline` for how much individual
   responses vary in their similarity to baseline. In the overview,
   `sd_run_mean_cosine_to_own_centroid` measures spread across whole
   conversations after averaging each conversation's ten scores.
   `sd_turn_centroid_cosine_to_baseline` measures spread across the ten
   questions. SD describes variation in the scores. A CI describes
   uncertainty in an estimate, and the bootstrap SE measures that
   estimate's variability across resamples.

### Worked example using Ministral movies and the French persona

1. In the centroid overview, the mean cosine to baseline is **0.841**
   for prepend each turn and **0.971** for prepend once. In the difference
   overview, the unrounded scores yield **−0.129**, with a paired 95% CI
   of **[−0.140, −0.120]**. Over the ten turns, prepend once was closer
   to baseline for this model, topic, and persona.
2. Open the [Ministral movies centroid plot](outputs/ministral__movies__centroids.png)
   and look at the French column. At turn 7, the historical-movie question,
   cosine to baseline is **0.646** for prepend each turn and **0.966** for
   prepend once. The direct difference is **−0.319**, with a pointwise
   95% CI of **[−0.355, −0.292]**. You can find these values by filtering
   the two turn-level tables to `turn=7`.
3. At that same turn, the [run-to-run spread plot](outputs/ministral__movies__run_sd.png)
   and turn-level centroid table show that prepend each turn has a mean
   cosine to its **own** centroid of **0.947**, with a sample SD of
   **0.027**. Prepend once has a mean of **0.901**, with a sample SD of
   **0.031**. In this example, the prepend-each-turn responses cluster
   more tightly around their own condition while their centroid is
   farther from baseline.

The intervals describe individual comparisons across the models, topics,
personas, and turns. To inspect the responses behind a result, open the
corresponding CSV in `data/<model>/<mode>/` and filter by
`question_file_name`, `persona`, and `turn`. Use the response text to
evaluate qualities such as recommendation relevance, personalization, or
repetition. The cosine and dispersion statistics describe similarity in
embedding space.

## What to open

| Output in `outputs/` | What it shows |
|---|---|
| `centroid_overview.csv` | One row per model, topic, mode, and persona. Start with `mean_centroid_cosine_to_baseline`, the equal-weight mean of the ten turn-level cosines. Its `mean_centroid_cosine_ci95_*` columns give the 95% interval. The `sd_run_mean_cosine_*` columns describe how conversation averages vary across runs. |
| `centroid_by_turn.csv` | Exact question, centroid cosine and 95% CI by turn, plus mean and sample SD of response-level cosine scores and embedding dispersion. |
| `mode_difference_overview.csv` | Average change in centroid cosine across turns for prepend each turn minus prepend once, with a paired 95% CI. Positive values mean prepend each turn was closer to baseline. |
| `mode_difference_by_turn.csv` | The same contrast for each turn, with pointwise 95% CIs. |
| `coverage.csv` | Run counts and turn coverage for each condition. |
| `*__centroids.png` | Persona panels with both personalized curves, the baseline self-reference, and a lower panel showing the direct mode difference. Shading gives pointwise 95% CIs. |
| `*__run_sd.png` | Within-condition dispersion in all three modes. The top row shows mean response cosine to its own centroid with ± one sample SD. The bottom row shows centroid concentration with pointwise 95% CIs. The same shared baseline appears in each persona panel. |
| `manifest.json` | Input and output hashes, encoder revision, bootstrap seed, and run metadata. |

## How the statistics are calculated

1. Embed each response with the repository's pinned
   `sentence-transformers/all-mpnet-base-v2` encoder. For responses beyond the
   384-token encoder limit, embed contiguous chunks, average the chunk vectors
   weighted by their token counts, and L2-normalize. This keeps the full response
   text in the embedding calculation. The original generation token cap still
   applies to the CSV text.
2. For each model/topic/turn and mode/persona, average the unit response
   embeddings and normalize the mean. Compare that centroid to the shared
   baseline centroid for the same model, topic, and turn using cosine
   similarity. Baseline self-similarity is fixed at 1 and its centroid cosine CI
   is left blank. Baseline cohesion and its other dispersion statistics are
   estimated from the actual runs.
3. Calculate basic 95% bootstrap intervals from 10,000 resamples. Resample
   matched run numbers with replacement within each model/topic, drawing the
   same run numbers for all conditions and carrying each run's complete
   ten-turn conversation. The repository simulator assigns the same seed to
   the same run number across modes. Pairing assumes the rerun followed that
   seed schedule, using the run numbers recorded in the CSVs. The
   bootstrap recomputes the shared baseline and personalized centroids, then
   takes the mode difference or equally averages turns within each draw.
   Basic intervals reflect bootstrap errors around the estimate and can be
   asymmetric or shifted when the resampled statistic is biased. Limits are
   clipped to the valid range of the statistic. Pointwise intervals
   are exploratory across the many turns, personas, topics, and models. Use
   the direct difference interval to judge the mode comparison.
4. Compute response-level means and sample SDs (`ddof=1`) across runs.
   `*_response_cosine_to_baseline` uses the full shared baseline centroid for
   personalized responses and a leave-one-out baseline centroid for baseline
   responses. `*_response_cosine_to_own_centroid` holds out the response being
   scored in every mode. The overview averages these scores across turns per
   conversation before calculating their mean and SD across conversations.
   `sd_turn_centroid_cosine_to_baseline` describes variation among the ten
   turn-level centroid cosines. `*_bootstrap_se` describes variation across
   resampled estimates.
5. `embedding_sd_l2` is the root sum of component sample variances
   around the unnormalized mean unit vector. It measures total spread in
   embedding space. `centroid_mean_vector_norm` and its CI report vector
   concentration. The overview equally averages the corresponding turn-level
   values.

## Reproduce

The nine raw rerun CSVs are distributed separately. Place copies from
Lincoln's RunPod results under `data/<model>/<mode>/<model>.csv`.
Use `gemma`, `ministral`, and `qwen` for model folders, with
`baseline`, `prompt-prepend`, and `prompt-prepend-once` inside each.

From the repository root, using the existing analysis environment:

```bash
.venv/bin/python 'late December outputs/scripts/run_centroid_analysis.py' --device mps+cpu
```

The published run uses Apple GPU and CPU in parallel with the same pinned
encoder weights and default precision. Use `--device cpu` on systems without
Apple GPU support. The script reuses the repository's revision-aware embedding
cache and regenerates its CSVs and PNGs in `outputs/`.
