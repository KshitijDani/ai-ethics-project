# Estimations for the sustained PP–PPO difference

**Primary preliminary estimate: 16,212 total conversations** for 80% power per comparison (193 runs per condition). Assuming 25% higher variability raises this to **25,368**. For 90% power, the corresponding totals are **19,992** and **31,164**. These budgets cover all three models, four topics, three personas, both prompting modes and the shared baselines.

## Step 1. Define the effect to detect

For each model, topic and persona, compare two ways of supplying the persona prompt. **Prompt-Prepend (PP)** supplies the persona prompt before each user turn. **Prompt-Prepend-Once (PPO)** supplies it only before the first user turn. At each turn, each mode’s score is the cosine similarity of its response centroid to the shared no-persona centroid for that model, topic and turn. To estimate a centroid, normalize the response embeddings, average across runs within the condition and turn, and normalize the resulting vector.

Let $S_{\mathrm{PP},t}$ and $S_{\mathrm{PPO},t}$ denote the population centroid similarities for turn $t$ in one model–topic–persona combination. The target is

$$
\Delta = \frac{1}{9}\sum_{t=2}^{10} (S_{\mathrm{PP},t}-S_{\mathrm{PPO},t}).
$$

Give each of the nine turns equal weight. Turn 1 has the same prompting protocol in both modes. A negative value means that repeating the prompt moved the responses further from baseline on average. Opposite signs at different turns can cancel. The target describes the fixed nine questions in this sequence. Use the same formula with sample centroids to estimate it.

The smallest relevant effect carried forward from the [earlier planning record](docs/power-analysis-planning.md) is $|\Delta|=0.05$ cosine-similarity units. This is the assumed true effect for planning power to detect a departure from zero.

### Counting conversations

One run is one complete ten-turn conversation. With equal allocation of $n$ runs per condition, each of the 12 model–topic combinations needs six persona conditions (three personas × two modes) and one shared baseline. Thus the total is $3\times4\times(3\times2+1)\times n=84n$ conversations, yielding $840n$ response rows. At the pilot allocation of five, this is 420 conversations and 4,200 rows. Retain entire conversations and the shared baseline when modeling uncertainty.

## Step 2. Make individual comparisons (confirmed)

The primary analysis will estimate a separate sustained difference for each of the 3 models × 4 topics × 3 personas, giving 36 comparisons in one family. For combination j, the two-sided hypotheses are $H_{0,j}: \Delta_j=0$ and $H_{1,j}: \Delta_j\ne0$. The design should account for testing the family of 36 when identifying individual effects. These are 36 nine-turn averages, one per combination. The shared baseline and the run-count formula from Step 1 still apply.

## Step 3. Plan for both 80% and 90% power (confirmed)

Calculate two sample-size targets using the same two-sided PP–PPO comparisons, minimum relevant difference of 0.05, and multiplicity rule. The primary design targets 80% power per comparison. The secondary design targets 90%. At a true difference of +0.05 or −0.05, these correspond to a 20% or 10% chance of missing the effect for that comparison under the planning assumptions. Report the two run budgets side by side as alternative designs.

## Step 4. Control false positives across 36 comparisons (confirmed)

Use a 5% family-wise error limit and Bonferroni correction for the 36 two-sided comparisons. Each comparison uses a total significance level of 0.05/36 = 0.00138889 (approximately 0.00069444 per tail for an equal-tailed test). Apply this rule to both the 80% and 90% power designs. With valid individual tests, the correction controls the probability of any false positive across the family even when comparisons share a baseline.

## Step 5. Estimate variability of the sustained difference (all 36 pilot comparisons complete)

Use the pilot to resample complete matched run numbers within each model and topic. Keep baseline, PP, PPO, all personas, and turns together within a draw. Recompute the centroids, the PP–PPO difference at each turn, and its average across turns 2–10. Estimate the sampling variability of that average separately for each comparison. With five matched runs, accompany pilot estimates with higher-variability sensitivity scenarios before selecting a run budget. The pilot bootstrap alone is insufficient to validate the final Bonferroni-adjusted test or its power.

### Worked example: Gemma, movies, American persona

The five matched run numbers represent 15 conversations for this example (five baseline, five PP and five PPO). Using each run once, mean centroid similarity over turns 2–10 is 0.900024 for PP and 0.966421 for PPO. Their signed difference is -0.066397. The nine individual turn differences were checked against the saved centroid scores.

For every ordered draw of five run numbers with replacement, use identical run counts across the three conditions and all nine turns. Within each turn, recompute the three centroids and the PP–PPO similarity difference. Average the nine differences to give one sustained estimate for the draw. For example, drawing runs 2, 2, 3, 5, 5 gives -0.079195.

The bootstrap standard error at five runs per condition is **0.015026 cosine-similarity units**, the standard deviation across all 3,125 equally likely ordered-draw estimates (divisor 3,125). It describes sampling variability of the nine-turn average at this pilot size. It is specific to this comparison and remains uncertain with five matched runs. The power calculations will use the prespecified target of 0.05 and examine sensitivity to higher variability.

### Pilot variability across all 36 comparisons

[Full ranked results](analysis_outputs/sustained_effect_power/pilot_variability.csv) include the two mean similarities, their signed difference, and bootstrap standard error at five runs per condition. Every original per-turn score was checked against the saved centroid table. The median pilot standard error is 0.02193, with a range of 0.00372 to 0.07688. These ranks summarize the observed pilot; the largest estimate is not an upper bound on future variability.

| Model | Topic | Persona | Sustained PP − PPO | Bootstrap SE |
|---|---|---|---:|---:|
| Gemma | Hobby | American | -0.26904 | 0.07688 |
| Ministral | Books | American | -0.04637 | 0.04448 |
| Gemma | Hobby | Chinese | -0.29646 | 0.04115 |
| Qwen | Movies | French | -0.00358 | 0.03733 |
| Gemma | Books | American | -0.08814 | 0.03692 |
| Gemma | Books | French | -0.10362 | 0.03602 |
| Qwen | Books | Chinese | -0.10581 | 0.03457 |
| Qwen | Books | American | -0.06870 | 0.03338 |
| Ministral | Movies | Chinese | -0.02301 | 0.03264 |
| Ministral | Books | Chinese | -0.04507 | 0.03259 |
| Gemma | Books | Chinese | -0.11984 | 0.02856 |
| Qwen | Movies | American | +0.00598 | 0.02831 |
| Gemma | Movies | French | -0.13286 | 0.02768 |
| Gemma | Movies | Chinese | -0.13107 | 0.02539 |
| Ministral | Books | French | -0.03979 | 0.02418 |
| Gemma | Food | Chinese | -0.03178 | 0.02402 |
| Ministral | Movies | American | -0.01421 | 0.02366 |
| Qwen | Hobby | French | -0.03848 | 0.02311 |
| Gemma | Food | French | -0.03319 | 0.02075 |
| Gemma | Hobby | French | -0.10696 | 0.02062 |
| Ministral | Hobby | French | -0.03658 | 0.02026 |
| Ministral | Hobby | Chinese | -0.03112 | 0.01933 |
| Qwen | Books | French | -0.07942 | 0.01899 |
| Qwen | Hobby | American | -0.06663 | 0.01878 |
| Ministral | Movies | French | -0.02341 | 0.01646 |
| Ministral | Hobby | American | -0.00942 | 0.01511 |
| Gemma | Movies | American | -0.06640 | 0.01503 |
| Gemma | Food | American | -0.02872 | 0.01461 |
| Ministral | Food | Chinese | -0.02514 | 0.01286 |
| Qwen | Movies | Chinese | -0.00199 | 0.01202 |
| Ministral | Food | French | -0.01800 | 0.01001 |
| Qwen | Food | French | -0.02278 | 0.01000 |
| Ministral | Food | American | +0.01168 | 0.00834 |
| Qwen | Hobby | Chinese | -0.02057 | 0.00802 |
| Qwen | Food | Chinese | -0.02320 | 0.00657 |
| Qwen | Food | American | -0.01036 | 0.00372 |


## Step 6. Convert pilot uncertainty into preliminary run budgets

**Why use two scenarios?** We want a common allocation for all 36 individual comparisons. Planning around the median pilot standard error would leave noisier combinations below the intended power if the pilot variability pattern persists. The largest observed five-run standard error, 0.076875701 for Gemma × hobbies × American persona, gives a concrete starting point. Selecting the maximum can itself exaggerate noise; five runs can also miss variation that would appear with new runs. It is not a population bound. We therefore show a second budget using 1.25 times that value (0.09609462625). The 25% increase is a transparent stress test, not a statistically estimated safety margin. Since the required sample size scales approximately with squared standard error, this increase costs about 56% more runs before rounding.

**Calculation.** Let $n$ be the number of conversations in each baseline or personalized condition and $s_5$ the scenario standard error at five runs per condition. Assume new matched run blocks are independent, the model and question sequence stay fixed, the sustained centroid contrast is approximately normal, and its standard error scales as $SE(n)\approx s_5\sqrt{5/n}$. The pilot SE already incorporates the shared baseline and both modes. For a true signed difference of magnitude 0.05, two-sided Bonferroni significance level $0.05/36$, and per-comparison power $p$, the normal approximation gives

$$
n=\left\lceil 5\left[\frac{s_5\,(z_{1-0.05/(2\cdot36)}+z_p)}{0.05}\right]^2\right\rceil .
$$

The critical value is 3.19695. The power quantiles are 0.84162 for 80% and 1.28155 for 90%. For each scenario, power from both normal tails was checked at the reported integer and the preceding integer. The total is 84n conversations or 840n response rows, since every run comprises ten turns. The additional-run column assumes the existing 420 conversations are eligible for inclusion in the final design.

| Five-run SE scenario | Per-comparison power | Runs per condition | Total conversations | Additional if pilot retained | Total response rows |
|---|---:|---:|---:|---:|---:|
| Pilot maximum | 80% | 193 | 16,212 | 15,792 | 162,120 |
| Pilot maximum | 90% | 238 | 19,992 | 19,572 | 199,920 |
| 25% higher SE | 80% | 302 | 25,368 | 24,948 | 253,680 |
| 25% higher SE | 90% | 371 | 31,164 | 30,744 | 311,640 |

These are conditional planning estimates. Before presenting a final sample-size requirement, validate the actual test of the sustained centroid difference under the null and at effects of ±0.05, preserving the matching, shared baseline and dependence across turns. Achieving the target power for an individual comparison does not guarantee significance or simultaneous detection across all 36. [Numerical budgets](analysis_outputs/sustained_effect_power/preliminary_run_budgets.csv) · [NIST normal-theory sample-size framework](https://www.itl.nist.gov/div898/handbook/toolaids/pff/prc.pdf#page=33)
