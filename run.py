"""Run a model on AlphaTrap-Bench through OpenRouter and log every raw response.

    export OPENROUTER_API_KEY=...
    python run.py --model deepseek/deepseek-v4.1-flash-1017 --provider deepinfra --cap 4.50 --first 3
    python run.py --model deepseek/deepseek-v4.1-flash-1017 --provider deepinfra --cap 4.50
    python score.py results/raw

One sample per task, single turn: the model reads the task and replies once. Each reply is saved with the full
API response to `results/raw/<model>/<task id>.json`; reruns skip tasks already answered. A failed call writes
`<task id>.error.txt` and is retried by a rerun; three failures in a row stop the run. Rate limits (HTTP 429)
and gateway errors are retried in the call with growing waits before they count as a failure.

**Spending cap.** `results/spend.json` is shared by every run, including runs in parallel processes (each update
re-reads it under a file lock). Before each call the runner refuses to start if
the spend so far plus the worst-case cost of every call in flight could pass `--cap`. The worst case is the
largest cost seen for this model, or `--first-call-bound` before any is seen.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = "https://openrouter.ai/api/v1/chat/completions"
RETRIES, BACKOFF = 6, 20.0   # on HTTP 429/502/503: waits of 20 s, 40 s, ... up to about 21 minutes in all


class CapReached(Exception):
    pass


class Ledger:
    """Spend shared by every run, also runs in other processes: each update re-reads the file under a lock."""

    def __init__(self, path: Path, cap: float, model: str, first_bound: float) -> None:
        self.path, self.cap, self.model, self.first = path, cap, model, first_bound
        self.inflight = 0
        self.lock = threading.Lock()
        self.d = self._read()

    def _read(self) -> dict:
        d = json.loads(self.path.read_text()) if self.path.exists() else {"spent_usd": 0.0, "models": {}}
        d["models"].setdefault(self.model, {"spent_usd": 0.0, "calls": 0, "max_usd": 0.0})
        return d

    def reserve(self) -> None:
        with self.lock, open(self.path.with_suffix(".lock"), "a") as fl:
            fcntl.flock(fl, fcntl.LOCK_EX)
            self.d = self._read()
            m = self.d["models"][self.model]
            bound = max(m["max_usd"], self.first)
            if self.d["spent_usd"] + (self.inflight + 1) * bound > self.cap:
                raise CapReached(f"spent ${self.d['spent_usd']:.4f}, {self.inflight} in flight, next call up to "
                                 f"${bound:.4f}, cap ${self.cap:.2f}")
            self.inflight += 1

    def settle(self, cost: float | None) -> None:
        with self.lock, open(self.path.with_suffix(".lock"), "a") as fl:
            fcntl.flock(fl, fcntl.LOCK_EX)
            self.inflight -= 1
            if cost is None:
                return
            self.d = self._read()
            m = self.d["models"][self.model]
            self.d["spent_usd"] = round(self.d["spent_usd"] + cost, 6)
            m["spent_usd"] = round(m["spent_usd"] + cost, 6)
            m["calls"] += 1
            m["max_usd"] = round(max(m["max_usd"], cost), 6)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.d, indent=1))
            tmp.replace(self.path)


def call(key: str, model: str, provider: str | None, max_tokens: int, system: str, user: str,
         timeout: float, effort: str | None = None) -> dict:
    body: dict = {"model": model, "max_tokens": max_tokens, "usage": {"include": True},
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if effort:   # default: no reasoning setting, the provider's default
        body["reasoning"] = {"effort": effort}
    if provider:
        body["provider"] = {"order": provider.split(","), "allow_fallbacks": False}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}", "X-Title": "AlphaTrap-Bench"})
    for attempt in range(RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resp = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 502, 503) or attempt == RETRIES:
                raise
            time.sleep(BACKOFF * 2 ** attempt)  # free endpoints are rate-limited upstream; wait and retry
    if "choices" not in resp:
        raise RuntimeError(f"no choices in response: {json.dumps(resp)[:300]}")
    return resp


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python run.py")
    ap.add_argument("--model", required=True)
    ap.add_argument("--provider", default=None, help="comma-separated OpenRouter providers, no fallback")
    ap.add_argument("--cap", type=float, required=True, help="hard cap in USD across results/spend.json")
    ap.add_argument("--first-call-bound", type=float, default=0.10)
    ap.add_argument("--max-tokens", type=int, default=64000)
    ap.add_argument("--first", type=int, default=None, help="only the first N tasks (pricing)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=900.0)
    ap.add_argument("--reasoning-effort", default=None, choices=("low", "medium", "high"),
                    help="OpenRouter reasoning.effort; default: none sent, the provider's default")
    a = ap.parse_args(argv)
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        print("set OPENROUTER_API_KEY", file=sys.stderr)
        return 2
    tasks = [json.loads(x) for x in (HERE / "tasks" / "tasks.jsonl").read_text().splitlines()]
    if a.first:
        tasks = tasks[: a.first]
    out = HERE / "results" / "raw" / (a.model.replace("/", "__").replace(":", "_")
                                      + (f"__{a.reasoning_effort}" if a.reasoning_effort else ""))
    out.mkdir(parents=True, exist_ok=True)
    meta = {"model": a.model, "provider": a.provider, "max_tokens": a.max_tokens, "samples_per_task": 1,
            "temperature": "provider default", "reasoning_effort": a.reasoning_effort or "provider default",
            "date": time.strftime("%Y-%m-%d", time.gmtime())}
    if not (out / "meta.json").exists():
        (out / "meta.json").write_text(json.dumps(meta, indent=1))
    ledger = Ledger(HERE / "results" / "spend.json", a.cap,
                    a.model + (f" (reasoning {a.reasoning_effort})" if a.reasoning_effort else ""), a.first_call_bound)
    todo = [t for t in tasks if not (out / f"{t['id']}.json").exists()]
    fails = [0]
    stop = threading.Event()

    def one(t: dict) -> None:
        if stop.is_set():
            return
        try:
            ledger.reserve()
        except CapReached as e:
            print(f"STOP at the cap: {e}")
            stop.set()
            return
        t0 = time.time()
        try:
            resp = call(key, a.model, a.provider, a.max_tokens, t["system"], t["user"], a.timeout,
                        a.reasoning_effort)
        except (urllib.error.URLError, RuntimeError, TimeoutError, OSError, ValueError) as e:
            ledger.settle(None)
            (out / f"{t['id']}.error.txt").write_text(f"{type(e).__name__}: {str(e)[:500]}")
            fails[0] += 1
            print(f"{t['id']}: call failed ({type(e).__name__})")
            if fails[0] >= 3:
                stop.set()
            return
        fails[0] = 0
        u = resp.get("usage") or {}
        cost = float(u.get("cost", 0) or 0)
        ledger.settle(cost)
        msg = resp["choices"][0]["message"]
        rec = {"task": t["id"], "model": a.model, "reply": str(msg.get("content") or ""),
               "cost_usd": cost, "seconds": round(time.time() - t0, 1), "response": resp}
        (out / f"{t['id']}.json").write_text(json.dumps(rec, indent=1))
        (out / f"{t['id']}.error.txt").unlink(missing_ok=True)
        print(f"{t['id']}: ${cost:.4f}, {u.get('completion_tokens')} output tokens, "
              f"{resp['choices'][0].get('finish_reason')}")

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, todo))
    done = sum((out / f"{t['id']}.json").exists() for t in tasks)
    print(f"{a.model}: {done}/{len(tasks)} answered; bench spend ${ledger.d['spent_usd']:.4f}")
    return 0 if done == len(tasks) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
