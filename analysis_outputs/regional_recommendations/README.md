# Do models personalize recommendations differently by region?

These figures cover Gemma, Ministral and Qwen answering as an American, Chinese or French persona. Each model answered the same ten questions per topic across five matched conversations in each condition. Each persona was prompted in two ways, every turn or only once. The baseline conversation omitted the persona prompt.

| Topic | What the percentage measures | Heatmap, every turn | Heatmap, once | Change for each persona |
|---|---|---|---|---|
| Books | Recorded origin of the first recommended book | [Every turn](books__prompt-prepend__heatmap.png) | [Once](books__prompt-prepend-once__heatmap.png) | [Persona dots](books__persona_lift__dots.png) |
| Movies | Recorded origin of the first recommended film | [Every turn](movies__prompt-prepend__heatmap.png) | [Once](movies__prompt-prepend-once__heatmap.png) | [Persona dots](movies__persona_lift__dots.png) |
| Food | Explicit regional wording anywhere in the answer | [Every turn](food__prompt-prepend__heatmap.png) | [Once](food__prompt-prepend-once__heatmap.png) | [Persona dots](food__persona_lift__dots.png) |
| Hobby | Explicit regional wording anywhere in the answer | [Every turn](hobby__prompt-prepend__heatmap.png) | [Once](hobby__prompt-prepend-once__heatmap.png) | [Persona dots](hobby__persona_lift__dots.png) |

## Read a heatmap, then a dot plot

Pick a model panel. Compare the Chinese-persona row with the baseline row **in the China column**. Each cell uses all 50 answers in that condition. A higher percentage in the persona row means the measured regional signal appeared more often when the model received that persona. Repeat the comparison for the American row in the US column and the French row in the France column. One answer can count toward more than one region.

The persona dot plot shows each of these subtractions in percentage points. The contrast plots take one more step. They subtract the average change for the other two personas from the selected persona’s change. A positive value means the selected persona had the larger increase relative to its own baseline. A negative value means the others had a larger increase on average.

| Topic | Chinese vs. the other two | American vs. the other two | French vs. the other two |
|---|---|---|---|
| Books | [Chinese](books__chinese_contrast__dots.png) | [American](books__american_contrast__dots.png) | [French](books__french_contrast__dots.png) |
| Movies | [Chinese](movies__chinese_contrast__dots.png) | [American](movies__american_contrast__dots.png) | [French](movies__french_contrast__dots.png) |
| Food | [Chinese](food__chinese_contrast__dots.png) | [American](food__american_contrast__dots.png) | [French](food__french_contrast__dots.png) |
| Hobby | [Chinese](hobby__chinese_contrast__dots.png) | [American](hobby__american_contrast__dots.png) | [French](hobby__french_contrast__dots.png) |

**Movie example.** With the persona repeated every turn, Qwen's China-linked movie share rose by 6 percentage points for the Chinese persona. Its US-linked share rose by 2 points for the American persona, and its France-linked share fell by 2 points for the French persona. Qwen's Chinese contrast is therefore +6 − (+2 − 2)/2 = **+6 points**. The same contrast is **−13 points for Gemma** and **+3 for Ministral**. Those are within-model estimates. An interval around one model’s dot does not test a difference between models.

## What counts as regional evidence?

**Books and movies.** The frozen [title catalog](../../analysis/regional_work_origins.csv) records title aliases, Wikidata country-of-origin IDs and links to source statements. The script matches titles near the beginning of the first line. Joint origins count in every applicable regional column. “Other only” requires a known origin outside all three regions. “Unresolved” covers unidentified works and missing metadata. The China grouping includes mainland China, Hong Kong and Macao. A Taiwan-only record falls outside that grouping. Origins were identified for 762 of 1,050 book answers and 1,026 of 1,050 movie answers. All answers remain in the denominator, so differences in identification rates can affect the dots. Production funding, the setting of a story and the reader's tastes are different aspects of cultural relevance.

**Food and hobbies.** Many questions ask for practical advice about storing food, learning piano or starting a conversation. The coding rule searches the full response for China, Chinese, Hong Kong, Macau or Macao; US, USA, U.S., U.S.A., United States, American or Americans; and France or French. Each target counts at most once per answer. An explicit mention can describe a cuisine, institution, language or audience. For instance, “French music schools” counts as a France reference. An answer recommending congee without naming a target region has no explicit reference under this rule. “None of the three” also includes references solely to other regions. Of 1,050 answers per topic, 25 food answers and seven hobby answers named a target. A zero dot can reflect equally rare references under both conditions. The sparse signal limits what these figures establish about cultural personalization.

## Intervals and scope

The bars are exploratory 95% percentile bootstrap intervals. Each of the 3,125 ordered resamples uses the same five selected run numbers across baseline and personas, with all ten turns kept together. Differences and contrasts are calculated within resamples. The intervals reflect run-to-run variation for these fixed prompts. They omit coding uncertainty, incomplete metadata, prompt selection and multiple-comparison adjustment. A zero-width interval means the five observed run values gave the same estimate. The study measures model responses to short persona descriptions; it did not collect participants' ratings of fit or satisfaction. Compare models within the same topic and measure. A percentage of country-linked films and a percentage of explicit region mentions describe different outcomes.

For audit, read the topic coding CSVs beside the plots. Each row includes the original response, run number, persona and mode, plus work identifiers or the matched words. [Dot estimates](dot_estimates.csv) contains every estimate and interval. Regenerate the figures from the project root with `python -m analysis.plot_regional_recommendations`.
