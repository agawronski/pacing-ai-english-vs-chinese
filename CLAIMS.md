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
