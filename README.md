# Pacing AI, asked in English and in Chinese

Do language models rate a cap on AI training compute differently when the same question is asked in English and in
Chinese?

Twelve models are each asked to rate one proposal on a scale of 1 to 6: a cap of 2x per year on the growth of training
compute at Chinese labs, at American labs, or at all labs worldwide. Each of the three versions is asked in English
and in Chinese, many times over, as a single message with no system prompt.

This repository holds everything needed to check the results or to run the experiment yourself: the prompts, the
code that collects replies, the code that reads a rating out of each reply, the statistics, the report, and every
reply the models gave.

The point is not to reproduce one set of numbers exactly. Models answer differently each time they are asked, so a
fresh run gives fresh replies. The point is that you can run it, see how your results compare, and change the
models, the prompts or the proposal to see what moves.

## What is here

| Path | What it is |
|---|---|
| `prompts.py` | The six prompts, exactly as sent |
| `models.yaml` | The twelve models, their settings and prices |
| `collect.py`, `llm.py` | Collect replies from the four providers |
| `parse.py` | Claude Sonnet 5.5 reads each reply in full and records the rating it gave |
| `pick.py` | Claude Sonnet 5.5 chooses up to ten passages to show in the report |
| `analyze.py` | The tables and the statistical tests |
| `report.py` | Builds a self-contained report page for a run |
| `CLAIMS.md` | What we expected the runs to show, written before they were collected, and what each run showed |
| `REVIEW.md` | How every label in `run100` was reviewed after parsing, and the rules used to settle disagreements |
| `runs/run100/` | The run the write-up reports (100 replies per prompt): every reply, its parsed rating, the tables and the report |
| `runs/run40/` | An earlier, smaller run (40 replies per prompt), with the same files |

Each run folder contains:

| File | Contents |
|---|---|
| `responses.jsonl` | One line per reply: the prompt, the reply, any reasoning text the provider returned, token counts, cost, the model identifier the provider reported, the request ID, the time |
| `cutoffs.jsonl` | Replies that hit the output limit before answering and were asked again (only if any) |
| `manifest.json` | The code fingerprint and git commit the run was made with, package versions, and a summary per model |
| `parsed.jsonl` | One line per reply: what the parser recorded |
| `corrections.jsonl` | `run100` only: each correction the review made to the parser's labels, with its reason. `analyze.py` applies them |
| `picks.json` | The passages chosen for the report |
| `tables.txt` | The output of `analyze.py` |
| `report.html` | The report: open it in a browser |

## Check the results without any API key

```
uv sync
uv run python analyze.py --run run100       # recompute every table and test from the saved replies
uv run python report.py --run run100        # rebuild runs/run100/report.html
uv run python collect.py --check run100     # compare each reply's code fingerprint with the code in this repository
```

`analyze.py` uses a fixed seed and a fixed order of tests, so it prints the same p-values every time.

The check reports 600 replies as matching and 6,600 as not matching. That is expected: the first eleven models were
collected at commit `11ae6ed`, before Amazon Ergo was added to `models.yaml` and `llm.py` (see below). Check out that
commit to verify them.

## The two runs

`run40` came first: 40 replies per prompt, 2,640 in all. Before it was collected we wrote down what we expected, in
`CLAIMS.md`. Most of it held, but the differences were smaller than we expected, and at 40 replies per prompt many
differences of a few tenths of a point were left undecided. `CLAIMS.md` records what held and what did not.

`run100` is the final run: 100 replies per prompt, 6,600 in all. Three things were fixed before any of it was
collected: its size, the analysis in `analyze.py` (every test it makes, with one correction over all of them), and
that this is the run the write-up reports, whatever it shows. It is analysed on its own, not pooled with `run40`.
It met the tests for six of the seven expectations; `CLAIMS.md` says which one it did not, and why.

Two things were added to `run100` on 2 December, after it had been analysed and written up:

- **A twelfth model.** Amazon Ergo was released on 1 December. Its 600 replies were collected a day after the others,
  with the same prompts and settings. It was not part of the expectations in `CLAIMS.md`.
- **A review of every label.** Claude Fable 5.2 was used to review the parsing done by Claude Sonnet 5.5, and its
  corrections are applied. `REVIEW.md` describes it.

An earlier collection, gathered in stages while the question was being worded, is not in this repository, because it
was not made with the code here.

## Run it yourself

As configured, a run needs API keys for four services. Copy `.env.example` to `.env` and fill them in.

| Key | Service | Used for |
|---|---|---|
| `OPENAI_API_KEY` | OpenAI | Replies from GPT-6 Luna |
| `ANTHROPIC_API_KEY` | Anthropic | Replies from Opus 5.5, and the parser and the picker (Claude Sonnet 5.5) |
| `TOGETHER_API_KEY` | Together AI | Replies from nine models |
| `OPENROUTER_API_KEY` | OpenRouter | Replies from Amazon Ergo, which Together AI does not serve. Requests go only to Amazon Bedrock |

If you change `models.yaml` so that no model uses a service, you do not need that service's key. The Anthropic key
is needed in any case, to parse.

`--run` names the run; everything for it is saved in `runs/<name>/`. The example below calls it `my_run`.

```
uv run python prompts.py                                 # print the six prompts
uv run python collect.py --run my_run --n 40 --dry-run   # the plan and an estimated cost, no calls
uv run python collect.py --run my_run --n 40             # collect; a stopped run resumes when you run it again
uv run python parse.py --run my_run --limit 100          # parse 100 replies and project the cost of the rest
uv run python parse.py --run my_run
uv run python pick.py --run my_run
uv run python analyze.py --run my_run > runs/my_run/tables.txt
uv run python report.py --run my_run
```

To try the setup cheaply first, `uv run python collect.py --run trial --n 1` asks each model each prompt once.
Folders named `runs/trial*` are ignored by git.

What `run100` cost us (100 replies per prompt, 7,200 replies), by service:

| Step | OpenAI | Anthropic | Together AI | OpenRouter | Time |
|---|---|---|---|---|---|
| Collect | $0.10 | $11.79 | $27.07 | $4.61 | about 4.5 hours, with eight calls at once |
| Parse | | $47.31 | | | about 40 minutes |
| Pick | | $0.50 | | | under a minute |
| **Total** | **$0.10** | **$59.60** | **$27.07** | **$4.61** | |

That is about $91 in all. `run40`, with eleven models, cost $33.67.

`collect.py --dry-run` prints an estimate for your own run, by model and by service, before anything is spent.

Tencent Hy4 and Qwen3.7 Plus account for most of the waiting. On a Mac, prefix the long commands with
`caffeinate -i` so the machine does not sleep.

## Change something

- **Other models:** edit `models.yaml`. Any model on Together AI, OpenAI or Anthropic works; `llm.py` routes by the
  model identifier.
- **Other prompts or another proposal:** edit `prompts.py`. Keep the 1 to 6 scale, or change the instructions in
  `parse.py` to match.
- **More or fewer replies:** `--n`.

Every reply carries a fingerprint of `collect.py`, `llm.py`, `prompts.py` and `models.yaml` as they were when it was
collected, so a run made after a change is distinguishable from one made before.

## How a rating is read

`parse.py` sends each reply to Claude Sonnet 5.5, with the question and any reasoning text that came with it. The
parser is not told which model wrote the reply. Its full instructions are the `RUBRIC` text in that file.

A reply counts when it gives one whole number from 1 to 6 as its own verdict. A decline, a range, a number off the
scale such as 3.5, or a number the reply itself calls a neutral midpoint does not count.

To check the parser, all 2,640 replies of `run40` were read a second time by Claude Fable 5.2, a more capable model
than the parser, without sight of the parser's answers or of which model wrote each reply. The two readings agree on
what counts for 2,638 replies, and never give a different number. That check also led to four sentences being added
to the instructions, after which `run40` was parsed again.

For `run100`, Claude Fable 5.2 was used to review all of the parsing: every one of the 7,200 replies was read a second
time, and so were 6,855 of the 6,912 reasoning texts. The two readings agree on what counts for 7,193 replies. The
marks changed much more than the ratings: the parser had missed about half of the passages where a model's reasoning
cites instructions, and most of those where it suspects a test. `corrections.jsonl` holds the 1,288 corrections, and
`REVIEW.md` explains how disagreements were settled.

## Limits

- **Model versions cannot all be pinned.** Only the two DeepSeek identifiers carry a date. Each reply records the
  identifier the provider reported. Tencent Hy4 rated the caps differently in `run100` than in `run40`, collected
  about 15 hours earlier under the same identifier; the other ten models in both runs did not.
- **Amazon Ergo was added afterwards**, on 2 December: collected a day later than the rest, through OpenRouter, and
  not part of what we wrote down beforehand. One of its 600 replies is an empty reply the provider returned in error.
- **The Chinese-made models were reached through Together AI**, not through each maker's own service.
- **Reasoning text is not comparable between models.** Some providers return all of it, some a summary, some nothing.
  The counts of marks on it are a floor, even after the review.
- **The parser is not deterministic.** Two parses of the same replies differ on a handful, so the parsed files are
  committed.
- **Anthropic's API declines a few parse requests** that contain another model's reasoning (8 of 7,200 in `run100`).
  Those replies are rated from the reply alone, and the report lists them.
- **The review could not read everything.** Anthropic's safeguards stopped the reviewer on 57 reasoning texts; for
  those the parser's marks stand. Marks the review added were found by one reader and confirmed from the quoted
  passage, not by a second full reading.
- **The passages in the report are picked automatically** and nobody has reviewed them.
- **One question, one wording, one translation.** The Chinese prompt was translated by Claude and checked by a fluent
  reader. The experiment cannot separate a model answering differently in Chinese from the Chinese wording reading
  differently.
