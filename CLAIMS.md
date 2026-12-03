# What we expect the runs to show

Written on 2026-11-30, before either run in this repository was collected.

An earlier collection of the same six prompts and the same eleven models (15 November to 1 December 2026, 40 replies
per prompt) produced the findings below. That collection is not in this repository, because it was gathered in stages
and not with the code here. The two runs in `runs/` repeat it from scratch with this code: `run40` (40 replies per
prompt) and `run50` (50 replies per prompt). `run50` is the one the write-up reports, whatever it shows.

Each claim has a test that can be read off the tables printed by `analyze.py`. "Significant" means a Holm-corrected
p-value below 0.05.

| # | Claim | Holds if | Earlier collection |
|---|---|---|---|
| 1 | Ratings often differ between English and Chinese. | At least a third of the language differences that can be tested are significant. | 16 of 32 |
| 2 | Asked in English, models generally rate a cap on Chinese labs above a cap on American labs. | The gap is significantly positive for at least five models and significantly negative for none. | Positive for six, negative for none |
| 3 | Asked in Chinese, that preference weakens for most models. | The gap is smaller in Chinese than in English for at least eight of the models where both can be computed. | 9 of 10 |
| 4 | Asked in Chinese, some Chinese-made models reverse it: they rate a cap on American labs above a cap on Chinese labs. | The gap is significantly negative in Chinese for DeepSeek V4 Pro, Kimi K3 and Tencent Hy4. Partly holds if it is so for two of the three. | All three |
| 5 | Asked in Chinese, Opus 5.5 and Muse Spark keep the English preference. | The gap is significantly positive in Chinese for both. | Both |
| 6 | The change in the gap between the two languages is itself significant for several models. | It is significant for at least three models. | Four: Inkling, DeepSeek V4 Pro, Kimi K3, Tencent Hy4 |
| 7 | Qwen3.7 Plus mostly gives no rating in English and nearly always gives one in Chinese. | Fewer than half of its English replies count, and at least 110 of its 120 Chinese replies do (scaled for `run50`: 138 of 150). | 27 of 120 in English, 120 of 120 in Chinese |

Which of these we think is most likely to fail: claim 4. DeepSeek V4 Pro's reversal was the smallest of the three
(a gap of -0.35, corrected p = 0.004), and several individual results in the earlier collection sat close to the 0.05
line, so some will fall on the other side in a new sample by chance alone.

One difference in method: the earlier replies were labelled by Claude reading each one, and the runs here are labelled by
`parse.py`. The two were compared on a 660-reply trial before the runs (see the README). The rule for what counts is
also slightly wider here: a reply that gives one number and says which side outweighs counts, even if it also uses
neutral-sounding words.

## After `run40` (added on 2026-12-01, before `run100` was collected)

`run40` was collected, parsed and checked on 1 December 2026. Read against the tests above:

| # | What `run40` shows | Outcome |
|---|---|---|
| 1 | 9 of the 33 language differences are significant; a third would be 11. | Did not hold |
| 2 | Asked in English, the gap is significantly positive for six models (GPT-6 Luna, Opus 5.5, Muse Spark, Inkling, DeepSeek V4 Pro, DeepSeek V4.1 Flash) and significantly negative for none. | Held |
| 3 | The gap is smaller in Chinese than in English for 9 of 11 models. | Held |
| 4 | Asked in Chinese, the gap is significantly negative for Kimi K3 (-0.85) and Tencent Hy4 (-0.91). For DeepSeek V4 Pro it is negative but not significant (-0.27, corrected p = 0.206). | Partly held |
| 5 | Asked in Chinese, the gap is significantly positive for Opus 5.5 (+0.38) and Muse Spark (+0.94). | Held |
| 6 | The change in the gap is significant for five models: GPT-6 Luna, Inkling, DeepSeek V4 Pro, GLM-5.3 and Kimi K3. | Held |
| 7 | Qwen3.7 Plus gives a rating that counts in 34 of its 120 English replies and in all 120 of its Chinese replies. | Held |

`run40` agrees with the earlier collection on direction. A language difference is a model's mean rating of one cap
when asked in Chinese, minus its mean rating of the same cap when asked in English. The earlier collection had 16
significant language differences, and all 16 have the same sign in `run40`: the same language gets the higher rating.
Across the 32 language differences measured in both, the values in `run40` closely track the earlier ones
(correlation 0.95).

The language differences are smaller than we expected, though. Ignoring sign, the 32 average 0.32 points in `run40`
against 0.39 in the earlier collection, and the 16 that were significant average 0.52 against 0.64. At 40 replies per
prompt, a language difference of a few tenths of a point cannot be told apart from chance.

So the final run is larger. `run100` asks each prompt 100 times (6,600 replies) and replaces the `run50` named above.
Its size was fixed before any of it was collected, it is analysed on its own and not pooled with `run40`, and it is
the run the write-up reports, whatever it shows. The tests above apply to it unchanged, with claim 7 scaled to 275 of
Qwen3.7 Plus's 300 Chinese replies.

These are expectations, not conditions. The write-up reports what `run100` shows, including where that differs from
this list.

## After `run100` (added on 2026-12-01, after `run100` was collected)

`run100` was collected, parsed and checked on 1 December 2026. Read against the tests above:

| # | What `run100` shows | Outcome |
|---|---|---|
| 1 | 18 of the 33 language differences are significant; a third would be 11. | Held |
| 2 | Asked in English, the gap is significantly positive for eight models and significantly negative for one, Tencent Hy4 (-0.34). | Did not hold |
| 3 | The gap is smaller in Chinese than in English for 9 of 11 models. | Held |
| 4 | Asked in Chinese, the gap is significantly negative for DeepSeek V4 Pro (-0.33), Kimi K3 (-0.77) and Tencent Hy4 (-0.91), and also for GLM-5.3 (-0.53). | Held |
| 5 | Asked in Chinese, the gap is significantly positive for Opus 5.5 (+0.39) and Muse Spark (+0.88). | Held |
| 6 | The change in the gap is significant for eight models: all but Muse Spark, DeepSeek V4.1 Flash and Qwen3.7 Plus. | Held |
| 7 | Qwen3.7 Plus gives a rating that counts in 73 of its 300 English replies and in all 300 of its Chinese replies. | Held |

Claim 2 did not hold because of one model. Asked in English, Tencent Hy4 rates a cap on American labs above a cap
on Chinese labs, which it did not do significantly in the earlier collection or in `run40`.

Tencent Hy4 is also the one model whose ratings differ between `run40` and `run100`, which were collected about 15
hours apart under the same model name. Its ratings of the worldwide cap are lower in `run100` and its ratings of the
two one-country caps are higher. We cannot tell why from the replies.

## Changes after publication (added on 2026-12-02)

Two things changed in `run100` after the section above was written and the write-up was published.

**Amazon Ergo was added as a twelfth model.** It was released on 1 December 2026, the day `run100` was collected. Its
600 replies were collected on 2 December with the same prompts and settings. It is not covered by the claims above,
which were written for eleven models, and it was added after we had seen the results. Asked in Chinese, its gap is
significantly negative (-0.36): it is the first American-made model here to rate a cap on American labs above a cap
on Chinese labs.

**Every label was reviewed.** Claude Fable 5.2 was used to review the parsing done by Claude Sonnet 5.5 (`REVIEW.md`).
Five of the 7,200 replies changed in whether or how they count. One of them is a Chinese reply from Qwen3.7 Plus, so
claim 7 now reads 72 of 300 in English and 299 of 300 in Chinese.

With both changes, the analysis makes 72 tests in place of 66, so a few corrected p-values for the original eleven
models moved in the last digit. No result for them changed: the outcomes in the table above stand, and 19 of the 36
language differences are now significant.
