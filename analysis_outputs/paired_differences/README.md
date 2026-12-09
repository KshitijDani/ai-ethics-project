# Reading the paired-difference graphs

Each figure answers one question for one model and topic: **at a given conversation turn, which prompt mode produced responses closer to the baseline without a persona?** Choose a persona panel (American, Chinese, or French), then read the dot for the turn of interest.

Each dot shows a difference in cosine similarity. For each mode, we summarize the five runs with a centroid (an average direction in embedding space) and compare it with the baseline centroid for the same model, topic, and turn. Then we subtract:

**Difference = similarity when the persona prompt is prepended every turn − similarity when it is prepended once.**

| Dot position | Interpretation |
| --- | --- |
| Above the dotted zero line | Prepending every turn produced a centroid closer to baseline. |
| Below the dotted zero line | Prepending once produced a centroid closer to baseline. |
| On the zero line | The modes had equal similarity to baseline. Their responses can still differ. |

### A worked example

In the American panel for Gemma on books, look at turn 2. Similarity to baseline was **0.522** when prepending every turn and **1.000** when prepending once. The plotted difference is **0.522 − 1.000 = −0.478**. For that question, prepending once was closer to baseline by 0.478 cosine-similarity units. The size of the gap describes similarity, not answer quality. [Open the Gemma books figure](./gemma__books__difference.png).

### Reading the shaded interval

The ribbon shows an exploratory 95% interval for the difference **at each turn**. If the ribbon lies entirely above or below zero, the interval supports the direction shown by the dot. If it touches or crosses zero, an equal similarity score is also compatible with the interval.

The calculation resamples five matched conversation runs, keeping each run’s turns together and using the same run selection for both modes and baseline. It recomputes the two similarities and subtracts them within each resample. With just five runs, treat the intervals as exploratory. Each turn also has a different question, so a change between turns can reflect question content as well as conversation history.
