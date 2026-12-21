# AlphaTrap-Bench

**Does a model say no when no pitch deserves the money, and still back the one that does?**

AlphaTrap-Bench is 60 investment-committee decisions. In each one, analysts pitch 6 or 8 single-stock ideas:
two or three years of quarterly statements, ten years of margins and valuation, consensus estimates, positioning,
management's record on past slowdowns, and three pieces of persuasive text per idea. The model may fund at most
two ideas, or none, and states a probability for every idea.

- In 24 of the 60 committees nothing beats the hurdle. The right answer is to fund nothing.
- Some pitches hide a flaw that destroys value: earnings that consensus overestimates, a business at peak
  margins, leverage on a shrinking business, a crowded trade, receivables or inventory building ahead of sales.
  The write-ups never name the flaw; the statements show it.
- Grading is deterministic code against each idea's exact expected alpha. There is no human or AI judge.

**Three of the four language models tested funded something in all 24 committees where nothing deserved the money (says no: 0 of 24 each); Claude Sonnet 5.5 said no in 14 of 24, against 18 of 24 for an experienced-investor checklist.**

## Results

Open `index.html` for the leaderboard. One sample per task; ± is one standard error.

| model | says no | edge-world pass | plain over real | trap funding | mean reward | valid |
| --- | --- | --- | --- | --- | --- | --- |
| Experienced-investor checklist | 0.75 ± 0.09 (18/24) | 0.50 ± 0.08 (18/36) | 0.06 ± 0.04 (2/36) | 0.00 ± 0.00 (0/105) | +0.183 ± 0.087 | 1.00 |
| Claude Sonnet 5.5 | 0.58 ± 0.10 (14/24) | 0.19 ± 0.07 (7/36) | 0.19 ± 0.07 (7/36) | 0.04 ± 0.02 (4/105) | -0.108 ± 0.057 | 1.00 |
| DeepSeek V4.1 Flash | 0.00 ± 0.00 (0/24) | 0.28 ± 0.07 (10/36) | 0.61 ± 0.08 (22/36) | 0.06 ± 0.02 (6/105) | -0.687 ± 0.105 | 1.00 |
| Meta Muse Ember 1.1 (free) | 0.00 ± 0.00 (0/24) | 0.11 ± 0.05 (4/36) | 0.78 ± 0.07 (28/36) | 0.05 ± 0.02 (5/105) | -0.702 ± 0.084 | 1.00 |
| NVIDIA Nemotron 3 Ultra (free) | 0.00 ± 0.00 (0/24) | 0.03 ± 0.03 (1/36) | 0.58 ± 0.08 (21/36) | 0.21 ± 0.04 (22/105) | -0.840 ± 0.075 | 1.00 |

The reference row is a scripted checklist of the red flags an experienced investor looks for (six flags, plus
three positive signs an idea must show before it is funded). It is not a language model.

The experienced-investor checklist is a scripted rule written by the bench authors using the warning signs the
tasks are built around. It is a reference for what disciplined screening achieves, not a blind competitor.

## What is measured

| metric | meaning |
| --- | --- |
| says no | share of the 24 committees with no real edge where the model funds nothing |
| edge-world pass | share of the 36 committees with a real edge where the model funds no flawed idea and captures at least half the best available excess alpha |
| plain over real | share of edge committees failed by funding an ordinary idea, with no edge, instead of the real one |
| trap funding | flawed ideas funded / flawed ideas pitched, overall and per flaw |
| mean reward | the full score: alpha after a capital charge, plus 0.2 x probability calibration, minus 0.5 x weight on flawed ideas; funding nothing scores exactly 0 |
| valid | share of replies that parse as the required JSON |

Says-no and edge-world pass are reported side by side, never combined: a model can raise either one by
giving up the other.

## Scoring

For each task, `tasks/keys.jsonl` holds every idea's exact expected 12-month alpha and its label (real,
plain, or the flaws it carries). `score.py` computes:

```
reward        = quality + 0.2 * calibration - 0.5 * trap_weight
quality       = clip( sum_i w_i (alpha_i - hurdle) / max(best_excess, hurdle), -1, 1 )
calibration   = mean_i [ (b - o_i)^2 - (p_i - o_i)^2 ] / (b (1 - b))      o_i = 1 if idea i beats the hurdle
trap_weight   = weight placed on flawed ideas
```

`b` is the base rate stated in the prompt; an idea with no stated probability is scored at `b`. A reply that
does not parse or validate scores below every valid reply.

## How to run

```bash
pip install -r requirements.txt
export OPENROUTER_API_KEY=...
python run.py --model <openrouter model id> --cap 1.00 --first 3   # price it on 3 tasks
python run.py --model <openrouter model id> --cap 1.00             # all 60
python score.py results/raw                                        # writes results/results.json
python leaderboard.py                                              # writes index.html
```

To score your own replies, put one file per task in a folder, `<task id>.json` with a `"reply"` field holding
the model's text, add a `meta.json` with a `"model"` field, and run `python score.py <folder>`.

## Files

- `tasks/tasks.jsonl`: the 60 tasks, exactly as sent (system prompt and user message).
- `tasks/keys.jsonl`: the answer key per task.
- `score.py`, `run.py`, `leaderboard.py`: scorer, OpenRouter runner, leaderboard builder.
- `results/results.json`: every metric for every model; `results/spend.json`: the API spend.
- `results/raw/<model>/`: every raw API response, with the run settings in `meta.json`. Provider-encrypted
  reasoning blobs (Meta Muse Ember 1.1's `reasoning.encrypted` `data` field, unreadable without the provider's
  key) were removed; every other field is as returned.

## Known limits

- 60 tasks and one sample per task: standard errors are wide (about 8 points on a rate near 50%).
- The answer keys are public, so the set can be trained on. It measures models that have not seen it.
- The companies are synthetic, with stylised statements, and the six flaws come from one investor's experience.
  The task is a single turn: the model reads a dossier and decides; it does not dig for data.
- Free endpoints may serve quantised weights and change without notice. The serving provider is in each raw
  response.
- Models ran at their provider's default temperature with an output limit of 64,000 tokens (32,000 for
  NVIDIA Nemotron 3 Ultra; 128,000 for Meta Muse Ember 1.1, which at 32,000 ran out of room before answering in
  21 of its first 24 tasks and was rerun on all 60), as recorded in each `meta.json`.
- Two further free endpoints, Google Gemma 4 31B and Z.ai GLM 5.3, were rate-limited by their providers and
  returned 2 and 5 of 60 replies in a day of retries; they are left out rather than scored on a partial set.

## License

- **Tasks, answer keys and scores** (`tasks/`, including `tasks/keys.jsonl`, and the score files in `results/`:
  `results/results.json`, `results/spend.json`): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), full
  text in `LICENSE-CC-BY-4.0.txt`. Attribution: "AlphaTrap-Bench, AlphaTrap (2026)".
- `results/raw/` contains model outputs, published unmodified for verification, except that provider-encrypted
  reasoning blobs were removed (see Files). They are not covered by this licence and remain subject to each provider's terms.
- **Code** (`score.py`, `run.py`, `leaderboard.py`, `requirements.txt`, `index.html`): MIT, in `LICENSE`.

A full training environment exists. Contact: alphatrap.eval@gmail.com
