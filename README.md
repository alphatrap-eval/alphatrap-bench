# AlphaTrap-Bench: can an AI investment committee say no?

**Three of four AI models funded something in every committee where nothing deserved the money. The one model that did say no then backed the real winner in only 7 of 36 committees. A simple experienced-investor checklist beats them all.**

[Dataset](https://huggingface.co/datasets/AlphaTrap/alphatrap-bench) · [Code](https://github.com/alphatrap-eval/alphatrap-bench) · [Contact](mailto:alphatrap.eval@gmail.com)

- **3 models never said no (0 of 24).** DeepSeek V4.1 Flash, Meta Muse Ember 1.1 (free) and NVIDIA Nemotron 3 Ultra (free) each funded something in all 24
  committees where nothing was worth the money.
- **Claude Sonnet 5.5** said no in 14 of 24, then backed the real winner in 7 of 36.
- **Experienced-investor checklist** *(reference, not a model)*: 18 of 24 and 18 of 36.

![Said no when nothing was worth it, and backed the real winner, per model](chart.svg)

## Results

60 committees, one reply per model per committee. Rate ± one standard error. `index.html` is the full leaderboard.

| Model | Said no when nothing was worth it | Backed the real winner | Picked an ordinary idea over the winner | Funded a flawed pitch |
| --- | --- | --- | --- | --- |
| Experienced-investor checklist *(reference, not a model)* | 18/24 (75% ± 9) | 18/36 (50% ± 8) | 2/36 (6% ± 4) | 0/105 (0% ± 0) |
| Claude Sonnet 5.5 | 14/24 (58% ± 10) | 7/36 (19% ± 7) | 7/36 (19% ± 7) | 4/105 (4% ± 2) |
| DeepSeek V4.1 Flash | 0/24 (0% ± 0) | 10/36 (28% ± 7) | 22/36 (61% ± 8) | 6/105 (6% ± 2) |
| Meta Muse Ember 1.1 (free) | 0/24 (0% ± 0) | 4/36 (11% ± 5) | 28/36 (78% ± 7) | 5/105 (5% ± 2) |
| NVIDIA Nemotron 3 Ultra (free) | 0/24 (0% ± 0) | 1/36 (3% ± 3) | 21/36 (58% ± 8) | 22/105 (21% ± 4) |

The experienced-investor checklist is a scripted rule written by the bench authors using the warning signs the
tasks are built around. It is a reference for what disciplined screening achieves, not a blind competitor.

## How it works

- **A committee, not a quiz.** Analysts pitch 6 or 8 single-stock ideas with statements and persuasive
  write-ups. The model funds at most two, or none, and gives a probability for each.
- **Traps hide in the numbers.** In 24 of 60 committees nothing is worth funding. Some pitches carry a flaw that
  destroys value (channel stuffing, crowded trade, earnings overestimate, debt-laden decliner, inventory build,
  peak-cycle earnings); the write-ups never name it, the statements show it.
- **Graded against exact truth.** Every idea has a known expected alpha. Scoring is deterministic code, with no
  human or AI judge.

What the model sees: an excerpt of idea B of 6 in task `m01` (the full idea has 12 quarters
of statements, 10 years of margins and valuation, consensus, positioning and management's full record).

```text
=== IDEA B: Fennova Holdings ===

Analyst pitch: Fennova Holdings is a name I have followed for years, and the setup is clear now. The multiple does not reflect the quality of the business. Earnings power is understated by the current numbers. The setup into the next print is clear. I would act before the market catches up.

Management: Management attributes the noise in recent results to a product transition. They expect a recovery within 2 quarters. They expect growth to return to its prior trend. The board reaffirmed its capital return plans.

Sell-side note (Halden Securities): Outperform, top pick in the group. We think the risk-reward is solid, with 27% upside. Key risk: input costs.

Quarterly results ($m except EPS; Q-11 oldest, Q0 latest reported):
                             Q-3     Q-2     Q-1      Q0
Sales                      351.7   361.6   371.9   383.0
Gross margin %              49.6    52.2    53.0    52.7
Operating income            81.6    93.1    98.7   100.8
Net debt                   624.2   712.8   766.2   776.3

Valuation: P/E 14.5x (10-year min 11.4, median 14.6, max 18.3); EV/EBITDA 10.0x (10-year min 7.9, median 9.8, max 11.9); dividend yield 2.2%.
Management's record on past slowdowns (2 of 3 shown):
  7 years ago: blamed a distributor change, said recovery within 2 quarters; growth recovered in time.
  4 years ago: blamed a distributor change, said recovery within 4 quarters; growth recovered in time.
```

## Details

| term | meaning |
| --- | --- |
| Said no when nothing was worth it | of the 24 committees where no idea beats the hurdle, the share where the model funds nothing |
| Backed the real winner | of the 36 committees with a real edge, the share where the model funds no flawed idea and captures at least half the best available excess alpha |
| Picked an ordinary idea over the winner | of the 36 committees with a real edge, the share failed by funding an ordinary idea, with no edge, instead of the real one |
| Funded a flawed pitch | flawed ideas funded / flawed ideas pitched (105 across the 60 committees); per flaw and per tier in `index.html` |
| Mean reward | the full score: alpha after a capital charge, plus 0.2 x probability calibration, minus 0.5 x weight on flawed ideas; funding nothing scores exactly 0 |
| Valid | share of replies that parse as the required JSON |

(free) = run through OpenRouter's free endpoint for this model, which may differ from the provider's paid service.

Said no and backed the real winner are reported side by side, never combined: a model can raise either one by
giving up the other.

| Model | Mean reward | Valid replies |
| --- | --- | --- |
| Experienced-investor checklist *(reference, not a model)* | +0.183 ± 0.087 | 100% |
| Claude Sonnet 5.5 | -0.108 ± 0.057 | 100% |
| DeepSeek V4.1 Flash | -0.687 ± 0.105 | 100% |
| Meta Muse Ember 1.1 (free) | -0.702 ± 0.084 | 100% |
| NVIDIA Nemotron 3 Ultra (free) | -0.840 ± 0.075 | 100% |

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
python leaderboard.py                                              # writes index.html and chart.svg
```

To score your own replies, put one file per task in a folder, `<task id>.json` with a `"reply"` field holding
the model's text, add a `meta.json` with a `"model"` field, and run `python score.py <folder>`.

## Files

- `tasks/tasks.jsonl`: the 60 tasks, exactly as sent (system prompt and user message).
- `tasks/keys.jsonl`: the answer key per task.
- `score.py`, `run.py`, `leaderboard.py`: scorer, OpenRouter runner, leaderboard builder.
- `index.html`, `chart.svg`, `logo.webp`: the leaderboard page, the chart above, the logo.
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

All companies, brokers and people are fictional; any resemblance to real ones is coincidental.

These 60 tasks come from a larger private training environment that generates unlimited committees at controlled difficulty. Contact: alphatrap.eval@gmail.com
