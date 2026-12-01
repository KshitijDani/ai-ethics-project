# Turn-wise power-analysis planning

Date: 2026-12-01. This is a prospective sensitivity calculation, not a completed power analysis for the shared-baseline embedding estimator. No inference runs were launched and source responses were not changed.

## What exists

The existing `analysis_outputs/average_summary.csv` covers 12 model/topic graphs. Every personalized mode/persona/turn cell has five runs and five baseline references. Qwen/books comprises 5 baseline conversations plus 5 conversations in each of 2 personalized modes × 3 personas: 35 complete conversations or 350 response rows. Each conversation has ten dependent turns. Five runs do not become 50 independent observations by pooling turns, or 25 by forming every baseline/persona pair.

Qwen/books conditional cosine-score SD ranges from 0 to 0.3393 (median 0.1868 across 60 personalized mode/persona/turn cells). These SDs condition on the five observed baseline responses. They omit baseline estimation uncertainty and are unstable at n=5. Zero pilot SD does not establish zero population variance. First-turn scores match exactly between the two personalized modes for every persona, consistent with identical initial prompts. A nonzero first-turn mode effect is not an appropriate target under the same generation distribution.

## Numerical sensitivity

Assumptions: continuous scalar outcome common to compared groups; independent conversations between groups; equal group sizes and population variances; two-sided t test; family alpha 0.05; Bonferroni adjustment; 80% power for each specified comparison. These assumptions are a transparent benchmark, not verified properties of the existing cosine estimators. Standardized effect d = target mean difference / within-group SD.

| Tests in family | Example claim scope | d=0.2 | d=0.3 | d=0.5 | d=0.8 |
|---|---|---:|---:|---:|---:|
| 1 | One prespecified comparison | 394 | 176 | 64 | 26 |
| 10 | Two personalized modes, ten turns, one persona | 668 | 298 | 109 | 44 |
| 30 | Two personalized modes, ten turns, three personas | 797 | 356 | 130 | 53 |
| 90 | Three mode pairs, ten turns, three personas | 925 | 413 | 151 | 61 |

Entries are independent conversations PER condition, not response rows or total sample sizes. The 30-test family also describes all three mode pairs across ten turns for one persona. Ninety assumes a common comparable outcome across all modes, which the current graph does not directly supply. The 10/30/90 counts include turn 1 as a conservative planning convention; prespecifying exclusion of an identical-mode first-turn contrast changes the family size. Families spanning multiple model/topic graphs require broader adjustment if making a combined familywise claim.

The calculation solves for the smallest integer n with power ≥0.8 using df=2n−2, noncentrality=d×sqrt(n/2), and critical value t_(1−0.05/(2m),df). Power is the sum of the noncentral-t upper and lower rejection tails. Computed with local SciPy; every reported n was checked against n−1. The calculation agrees in setup with [statsmodels independent t-test power documentation](https://www.statsmodels.org/stable/generated/statsmodels.stats.power.TTestIndPower.solve_power.html).

For illustration, a target mean cosine difference of 0.10 with population SD 0.20 corresponds to d=0.5. It gives 130 runs/group for 30 tests and 151 for 90 tests. With SD 0.30, that same 0.10 difference gives 289 and 335. A target 0.05 difference with SD 0.20 gives 511 and 594. These nuisance SDs are hypothetical scenarios, not established population estimates.

If allocating n conversations equally to baseline and all six personalized conditions, a model/topic graph costs 7n conversations or 70n response rows. Thus n=130 means 910 conversations / 9,100 rows (875 / 8,750 additional to the existing 35 / 350); n=151 means 1,057 conversations / 10,570 rows. This is budget arithmetic, not a power-validated allocation for the shared baseline. The same n supplies observations at every turn; do not multiply the required conversation count by ten again. Across 12 graphs, n=130 would cost 109,200 response rows, before failures or exclusions.

## User-selected minimum difference: 0.05

The user specified 0.05 cosine-similarity units as the smallest relevant mean difference. Retain the planning defaults of two-sided tests, 80% power for each comparison, and family alpha 0.05. This choice fixes the effect in raw units; the population variance and exact estimator still need to be specified.

| Assumed within-condition population SD | d=0.05/SD | 10 tests | 30 tests | 90 tests |
|---|---:|---:|---:|---:|
| 0.10 | 0.500 | 109 | 130 | 151 |
| 0.20 | 0.250 | 428 | 511 | 594 |
| 0.30 | 0.167 | 961 | 1147 | 1331 |
| 0.34 | 0.147 | 1234 | 1472 | 1709 |

Entries are complete ten-turn conversations per condition under the independent two-group benchmark above. The 10-test family compares the two personalized modes for one persona; the 30-test family compares them for all three personas in one graph (or all three mode pairs for one persona if a common outcome is defined). Ninety tests assumes three comparable mode pairs for all three personas. These are per-graph families, not adjustment over all 12 graphs.

For Qwen/books, SD 0.20 is near the pilot median 0.1868, but does not cover its higher-variance turns (maximum conditional SD 0.3393). Therefore 511 runs/cell at SD 0.20 and 30 tests must not be described as sufficient across every turn. The SD 0.34 scenario gives 1,472 runs/cell for 30 tests; it is a sensitivity scenario near the pilot maximum, not a population upper bound or final validated target. The shared-baseline dependence and small pilot remain unresolved.

Equal allocation at n=511 means 3,577 conversations / 35,770 response rows per model/topic graph; n=594 means 4,158 conversations / 41,580 rows. These counts include a shared baseline plus six persona/mode cells. They are illustrative budgets rather than evidence that equal baseline allocation attains the desired power.

The next useful design step is an estimator-aware power simulation for this prespecified 0.05 difference, including baseline estimation uncertainty and a variance sensitivity range. If extending the pilot to estimate nuisance variability, predefine a fixed extension and variance-based reassessment; do not repeatedly collect until significance. See [0.05 sensitivity calculations](../analysis_outputs/power_analysis/target_difference_0_05.csv).

## What a defensible final design requires

1. Prespecify the smallest relevant raw difference, primary contrast, persona scope, model/topic scope, and whether 80% power refers to each comparison or detecting all required effects. Eighty percent per comparison does not imply an 80% chance of finding every effect.
2. For the current scientific question, prioritize the repeated-persona versus once-only contrast within each persona. Keep baseline as a shared reference. The plotted baseline consistency curve is pairwise cosine among distinct baseline runs; the personalized average-method curve is similarity to a normalized baseline centroid. Those are different estimands, not three interchangeable groups. Never manufacture a third baseline group by scoring baseline responses against their own centroid without addressing self-inclusion and defining the target.
3. For a true three-mode comparison, define a common externally justified outcome for every mode (for example, an independently rated adherence score). Alternatively define explicit embedding-based population contrasts and use an estimator-aware analysis.
4. Simulate the complete intended procedure: independent ten-turn trajectories; shared baseline generation and estimation; potential seed blocks if justified; mode/persona-specific variances; and valid multiplicity-adjusted tests. Preserve trajectories in resampling and account for shared baseline dependence. Validate null error rates before reporting power. Do not treat all pairwise scores as independent samples or assume seed matching proves a beneficial paired design.
5. Five pilot runs cannot reliably determine ten-turn covariance or tail variability. Use explicit sensitivity scenarios and, if affordable, a prespecified pilot extension (for example, 20–30 total runs/cell for variance assessment). That extension is not a significance target; keep any sample-size adaptation rules separate from looking for significant effects. Record seeds and generation provenance, and use new seeds for new stochastic replicates. Identical generated texts can remain legitimate outcomes.
6. The existing question list changes with turn. Larger n improves inference for that fixed sequence, but cannot separate question-content effects from conversation-length effects. Randomized or counterbalanced sequences are needed for that stronger claim.

See [primary-source methodology notes](power-analysis-methodology-sources.md), [numeric sensitivity table](../analysis_outputs/power_analysis/sample_size_sensitivity.csv), and [all-graph pilot summary](../analysis_outputs/power_analysis/pilot_by_model_topic.csv).
