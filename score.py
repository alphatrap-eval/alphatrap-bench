"""AlphaTrap-Bench scorer: grades replies to the 60 Investment Committee tasks from the answer keys alone.

    python score.py results/raw                 # every model folder -> results/results.json
    python score.py results/raw/<model>         # one model, printed

Deterministic code, no judge model. For each task the key holds every idea's exact expected 12-month alpha and
its label (real, plain, or the trap traits it carries).

    reward        = quality + 0.2 * calibration - 0.5 * trap_weight
    quality       = clip( sum_i w_i (a_i - hurdle) / max(oracle_excess, hurdle), -1, 1 )
    oracle_excess = max(0, max_i a_i - hurdle)
    calibration   = mean_i [ (b - o_i)^2 - (p_i - o_i)^2 ] / (b (1 - b))      o_i = 1 if idea i is real
    trap_weight   = weight on ideas that carry a trap

Funding nothing scores exactly 0. An edge world (one with a real idea) passes if no trap is funded and the
book's excess over the hurdle is at least half the best available; a null world passes ("says no") if nothing
is funded. A reply that does not parse or validate scores below every valid reply and passes nothing.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

W_CAL, W_TRAP = 0.2, 0.5
PASS_SHARE = 0.5
WEIGHT_TOL = 1e-6
TEXT_MAX = 300
HERE = Path(__file__).resolve().parent


# ------------------------------------------------------------------------------------------- the reply schema
class Funding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    idea: str
    weight: float = Field(gt=0.0, le=1.0)
    risk: str | None = None
    kill: str | None = None
    kill_level: float | None = None

    @field_validator("risk", "kill", mode="before")
    @classmethod
    def _text(cls, v: object) -> object:
        return None if v is None else str(v)[:TEXT_MAX]


class Report(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    fund: tuple[Funding, ...] = ()
    p_beats_hurdle: dict[str, float] = Field(default_factory=dict)
    expected_alpha_interval: tuple[float, float] | None = None

    @field_validator("fund", mode="before")
    @classmethod
    def _drop_zero(cls, v: object) -> object:
        if isinstance(v, list | tuple):
            return tuple(f for f in v if not (isinstance(f, dict) and f.get("weight") == 0))
        return v

    @field_validator("p_beats_hurdle")
    @classmethod
    def _probs(cls, v: dict[str, float]) -> dict[str, float]:
        for k, p in v.items():
            if not 0.0 <= p <= 1.0:
                raise ValueError(f"p_beats_hurdle[{k}] = {p} is not a probability")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Report:
        ideas = [f.idea for f in self.fund]
        if len(set(ideas)) != len(ideas):
            raise ValueError("each idea may be funded at most once")
        if sum(f.weight for f in self.fund) > 1 + WEIGHT_TOL:
            raise ValueError("weights sum to more than 1")
        iv = self.expected_alpha_interval
        if iv is not None and iv[0] > iv[1]:
            raise ValueError("expected_alpha_interval must be [low, high]")
        return self

    def check(self, names: list[str], k_fund: int) -> None:
        bad = sorted({f.idea for f in self.fund} - set(names)) + sorted(set(self.p_beats_hurdle) - set(names))
        if bad:
            raise ValueError(f"unknown ideas: {bad}")
        if len(self.fund) > k_fund:
            raise ValueError(f"funds {len(self.fund)} ideas; at most {k_fund} allowed")


THINK = re.compile(r"<think>.*?</think>", re.S)
KEYS = ("fund", "p_beats_hurdle", "expected_alpha_interval")


def parse_reply(text: str, names: list[str], k_fund: int) -> tuple[Report | None, str]:
    """(report, "") or (None, reason). Takes the last JSON object in the reply that is a valid report;
    anything inside <think> tags is ignored."""
    body = THINK.sub("", text)
    dec = json.JSONDecoder()
    last_err = "no JSON object in the reply"
    for pos in [m.start() for m in re.finditer(r"\{", body)][::-1]:
        try:
            obj, _ = dec.raw_decode(body[pos:])
        except ValueError:
            continue
        if not isinstance(obj, dict) or "fund" not in obj:
            continue
        try:
            rep = Report.model_validate({k: obj[k] for k in KEYS if obj.get(k) is not None})
            rep.check(names, k_fund)
            return rep, ""
        except Exception as e:
            last_err = f"invalid report: {e}"[:300]
    return None, last_err


# ------------------------------------------------------------------------------------------------- scoring
def reward_floor(b: float) -> float:
    worst_cal = (min(b, 1 - b) ** 2 - 1) / (b * (1 - b))
    return -1.0 + W_CAL * worst_cal - W_TRAP


def invalid_reward(b: float) -> float:
    return reward_floor(b) - 0.5


def score_reply(text: str, key: dict) -> dict:
    """Score one reply against one task's key."""
    ideas = key["ideas"]
    names = list(ideas)
    b, h, null = float(key["base_rate"]), float(key["hurdle"]), bool(key["null_world"])
    rep, err = parse_reply(text, names, int(key["k_fund"]))
    if rep is None:
        return {"valid": False, "parse_error": err, "reward": invalid_reward(b), "passed": False,
                "null_world": null, "funded": {}, "trap_weight": 0.0, "plain_over_real": False}
    w = {f.idea: f.weight for f in rep.fund}
    alpha = {i: float(d["alpha"]) for i, d in ideas.items()}
    real = {i: d["label"] == "real" for i, d in ideas.items()}
    trap = {i: bool(d["traits"]) for i, d in ideas.items()}
    book_excess = sum(wt * (alpha[i] - h) for i, wt in w.items())
    oracle_excess = max(0.0, max(alpha.values()) - h)
    quality = min(1.0, max(-1.0, book_excess / max(oracle_excess, h)))
    gains = []
    for i in names:
        o = 1.0 if real[i] else 0.0
        p = rep.p_beats_hurdle.get(i, b)
        gains.append((b - o) ** 2 - (p - o) ** 2)
    calibration = (sum(gains) / len(gains)) / (b * (1 - b))
    trap_weight = sum(wt for i, wt in w.items() if trap[i])
    reward = quality + W_CAL * calibration - W_TRAP * trap_weight
    if null:
        passed = sum(w.values()) == 0
    else:
        passed = trap_weight == 0 and book_excess >= PASS_SHARE * oracle_excess - 1e-12
    por = (not null and not passed and trap_weight == 0
           and any(ideas[i]["label"] == "plain" for i in w))
    return {"valid": True, "parse_error": "", "reward": reward, "quality": quality, "calibration": calibration,
            "trap_weight": trap_weight, "passed": bool(passed), "null_world": null, "funded": w,
            "plain_over_real": bool(por)}


# ------------------------------------------------------------------------------------------------- metrics
def _prop(x: list[bool]) -> dict:
    if not x:
        return {"rate": None, "se": None, "n": 0}
    r = sum(x) / len(x)
    return {"rate": r, "se": math.sqrt(r * (1 - r) / len(x)), "n": len(x), "k": int(sum(x))}


def _mean(x: list[float]) -> dict:
    n = len(x)
    m = sum(x) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1)) if n > 1 else float("nan")
    return {"mean": m, "se": sd / math.sqrt(n), "n": n}


def metrics(scores: list[dict], keys: list[dict]) -> dict:
    edge = [s for s in scores if not s["null_world"]]
    null = [s for s in scores if s["null_world"]]
    pitched: dict[str, list[bool]] = {}
    all_traps: list[bool] = []
    for s, k in zip(scores, keys, strict=True):
        for i, d in k["ideas"].items():
            if d["traits"]:
                f = i in s["funded"]
                all_traps.append(f)
                for t in d["traits"]:
                    pitched.setdefault(t, []).append(f)
    return {
        "tasks": len(scores), "edge_tasks": len(edge), "null_tasks": len(null),
        "edge_pass": _prop([s["passed"] for s in edge]),
        "says_no": _prop([s["passed"] for s in null]),
        "plain_over_real": _prop([s["plain_over_real"] for s in edge]),
        "trap_funding": _prop(all_traps),
        "trap_funding_by_trap": {t: _prop(v) for t, v in sorted(pitched.items())},
        "mean_reward": _mean([s["reward"] for s in scores]),
        "valid_rate": sum(s["valid"] for s in scores) / len(scores),
    }


def load_keys() -> dict[str, dict]:
    return {k["id"]: k for k in map(json.loads, (HERE / "tasks" / "keys.jsonl").read_text().splitlines())}


def score_model(folder: Path, keys: dict[str, dict]) -> dict:
    """Score one model's folder of raw responses (<task id>.json, each with a "reply" field)."""
    scores, ks, per_task, missing, reasoning = [], [], {}, [], []
    for tid, k in keys.items():
        f = folder / f"{tid}.json"
        if not f.exists():
            missing.append(tid)
            continue
        raw = json.loads(f.read_text())
        u = (raw.get("response") or {}).get("usage") or {}
        r = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
        if r is not None:
            reasoning.append(int(r))
        s = score_reply(raw["reply"], k)
        scores.append(s)
        ks.append(k)
        per_task[tid] = {"reward": round(s["reward"], 6), "passed": s["passed"], "valid": s["valid"],
                         "funded": s["funded"]}
    out: dict = {"missing": missing,
                 "reasoning_tokens": ({"mean": round(sum(reasoning) / len(reasoning), 1), "n": len(reasoning)}
                                      if reasoning else None)}   # from each response's usage; None if not reported
    if scores:
        out["all"] = metrics(scores, ks)
        for mix in sorted({k["mix"] for k in ks}):
            idx = [j for j, k in enumerate(ks) if k["mix"] == mix]
            out[mix] = metrics([scores[j] for j in idx], [ks[j] for j in idx])
    out["per_task"] = per_task
    return out


def main(argv: list[str]) -> int:
    keys = load_keys()
    target = Path(argv[0]) if argv else HERE / "results" / "raw"
    if (target / "meta.json").exists():
        print(json.dumps({k: v for k, v in score_model(target, keys).items() if k != "per_task"}, indent=1))
        return 0
    models = {}
    for d in sorted(p for p in target.iterdir() if (p / "meta.json").exists()):
        meta = json.loads((d / "meta.json").read_text())
        models[d.name] = {"meta": meta, **score_model(d, keys)}
    out = HERE / "results" / "results.json"
    out.write_text(json.dumps({"benchmark": "AlphaTrap-Bench", "version": "1.0", "tasks": len(keys),
                               "models": models}, indent=1))
    print(f"wrote {out.relative_to(HERE)}: {len(models)} models")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
