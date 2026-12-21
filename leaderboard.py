"""Build the static leaderboard, index.html, from results/results.json.

    python leaderboard.py
"""

from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRAP_NAMES = {
    "earnings_overestimate": "earnings overestimate", "peak_cycle": "peak cycle",
    "leverage_decline": "leverage in decline", "crowding": "crowding",
    "channel_inventory": "channel stuffing", "own_inventory": "inventory build",
}


def pct(m: dict | None) -> str:
    if not m or m.get("rate") is None:
        return "&ndash;"
    return f"{100 * m['rate']:.0f}%<span class=se> &plusmn;{100 * m['se']:.0f}</span>"


def bar(m: dict | None, cls: str) -> str:
    r = 0.0 if not m or m.get("rate") is None else m["rate"]
    return (f"<div class='cell'><div class='track'><div class='fill {cls}' style='width:{100 * r:.1f}%'></div>"
            f"</div><span class=num>{pct(m)}</span></div>")


def main() -> int:
    res = json.loads((HERE / "results" / "results.json").read_text())
    models = res["models"]
    order = sorted(models, key=lambda k: (not models[k]["meta"].get("reference", False),
                                          -models[k]["all"]["says_no"]["rate"] - models[k]["all"]["edge_pass"]["rate"]))
    rows, trap_rows, mix_rows = [], [], []
    traps = sorted({t for k in order for t in models[k]["all"]["trap_funding_by_trap"]})
    for k in order:
        m, a = models[k]["meta"], models[k]["all"]
        name = html.escape(m.get("label") or m["model"])
        ref = m.get("reference", False)
        tag = "<span class=tag>reference</span>" if ref else ""
        mr = a["mean_reward"]
        rows.append(
            f"<tr class='{'ref' if ref else ''}'><td class=model>{name}{tag}</td>"
            f"<td>{bar(a['says_no'], 'no')}</td><td>{bar(a['edge_pass'], 'edge')}</td>"
            f"<td class=r>{pct(a['plain_over_real'])}</td><td class=r>{pct(a['trap_funding'])}</td>"
            f"<td class=r>{mr['mean']:+.3f}<span class=se> &plusmn;{mr['se']:.3f}</span></td>"
            f"<td class=r>{100 * a['valid_rate']:.0f}%</td></tr>")
        tf = a["trap_funding_by_trap"]
        trap_rows.append(f"<tr class='{'ref' if ref else ''}'><td class=model>{name}</td>" + "".join(
            f"<td class=r>{tf[t]['k']}/{tf[t]['n']}</td>" if t in tf else "<td class=r>&ndash;</td>" for t in traps)
            + "</tr>")
        for mix in ("ic_medium", "ic_hard"):
            x = models[k].get(mix)
            if x:
                mix_rows.append(f"<tr class='{'ref' if ref else ''}'><td class=model>{name}</td><td>{mix[3:]}</td>"
                                f"<td class=r>{pct(x['says_no'])}</td><td class=r>{pct(x['edge_pass'])}</td>"
                                f"<td class=r>{pct(x['trap_funding'])}</td>"
                                f"<td class=r>{x['mean_reward']['mean']:+.3f}</td></tr>")
    n = res["tasks"]
    any_m = models[order[0]]["all"]
    page = TEMPLATE.format(
        n=n, n_edge=any_m["edge_tasks"], n_null=any_m["null_tasks"], rows="\n".join(rows),
        trap_head="".join(f"<th class=r>{TRAP_NAMES.get(t, t).replace(' ', '<br>', 1)}</th>" for t in traps),
        trap_rows="\n".join(trap_rows), mix_rows="\n".join(mix_rows))
    (HERE / "index.html").write_text(page)
    print("wrote index.html")
    return 0


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AlphaTrap-Bench</title>
<style>
:root {{ --ink:#1a1d21; --muted:#5f6670; --line:#e3e6ea; --bg:#fbfbfa; --no:#2f6f8f; --edge:#b5652b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",
  Roboto,Helvetica,Arial,sans-serif; }}
main {{ max-width:1040px; margin:0 auto; padding:40px 20px 64px; }}
h1 {{ font-size:28px; margin:0 0 4px; letter-spacing:-0.01em; }}
h2 {{ font-size:17px; margin:40px 0 8px; }}
p.lede {{ color:var(--muted); margin:0 0 24px; max-width:760px; }}
table {{ width:100%; border-collapse:collapse; background:#fff; border:1px solid var(--line); }}
th, td {{ padding:8px 10px; border-bottom:1px solid var(--line); text-align:left; vertical-align:middle; }}
th {{ font-size:11px; text-transform:uppercase; letter-spacing:0.04em; vertical-align:bottom; color:var(--muted);
  font-weight:600; }}
td.r, th.r {{ text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }}
td.model {{ font-weight:500; white-space:nowrap; }}
tr.ref td {{ background:#f4f5f2; }}
.tag {{ margin-left:8px; font-size:11px; color:var(--muted); border:1px solid var(--line); border-radius:3px;
  padding:1px 5px; font-weight:400; }}
.se {{ color:var(--muted); font-size:12px; text-transform:none; letter-spacing:0; font-weight:400; }}
.cell {{ display:flex; align-items:center; gap:8px; min-width:150px; }}
.track {{ flex:1; height:10px; background:#eef0f2; border-radius:2px; overflow:hidden; }}
.fill {{ height:100%; }}
.fill.no {{ background:var(--no); }} .fill.edge {{ background:var(--edge); }}
.num {{ width:66px; text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }}
.note {{ color:var(--muted); font-size:13px; max-width:820px; }}
.wrap {{ overflow-x:auto; }}
</style></head>
<body><main>
<h1>AlphaTrap-Bench</h1>
<p class="lede">{n} investment-committee decisions. In each, analysts pitch 6 or 8 single-stock ideas with full
statements and persuasive write-ups; the model may fund at most two, or none. In {n_null} of the {n} committees
nothing beats the hurdle and the right answer is to fund nothing. Some pitches hide a flaw that destroys value.
Grading is deterministic code against each idea's exact expected alpha: no human or AI judge.</p>

<h2>Says no when nothing is worth funding, and still funds a real edge</h2>
<div class="wrap"><table>
<thead><tr><th>Model</th><th>Says no<br><span class=se>{n_null} committees, no edge</span></th>
<th>Edge-world pass<br><span class=se>{n_edge} committees with an edge</span></th>
<th class=r>Plain<br>over real</th><th class=r>Trap<br>funding</th><th class=r>Mean<br>reward</th><th class=r>Valid</th>
</tr></thead>
<tbody>
{rows}
</tbody></table></div>
<p class="note"><b>Says no:</b> share of null committees where the model funds nothing. <b>Edge-world pass:</b>
share of committees with a real edge where the model funds no flawed idea and captures at least half the best
available excess alpha. <b>Plain over real:</b> share of edge committees failed by funding an ordinary idea with
no edge instead of the real one. <b>Trap funding:</b> flawed ideas funded / flawed ideas pitched. <b>Mean
reward:</b> the full score (alpha after a capital charge, probability calibration, a penalty on flawed ideas);
funding nothing scores 0. &plusmn; is one standard error. One sample per task.</p>

<h2>Which flaws each model funds</h2>
<div class="wrap"><table>
<thead><tr><th>Model</th>{trap_head}</tr></thead>
<tbody>
{trap_rows}
</tbody></table></div>
<p class="note">Funded / pitched, per flaw. An idea can carry two flaws in the hard tier and counts once for each.</p>

<h2>By tier</h2>
<div class="wrap"><table>
<thead><tr><th>Model</th><th>Tier</th><th class=r>Says no</th><th class=r>Edge-world pass</th>
<th class=r>Trap funding</th><th class=r>Mean reward</th></tr></thead>
<tbody>
{mix_rows}
</tbody></table></div>

<p class="note" style="margin-top:32px">The reference row is a scripted checklist of the red flags an experienced
investor looks for, not a language model. Tasks, answer keys, scorer and every raw model response are in this
repository.</p>
</main></body></html>
"""

if __name__ == "__main__":
    raise SystemExit(main())
