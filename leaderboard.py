"""Build the static leaderboard, index.html, and the README chart, chart.svg, from results/results.json.

    python leaderboard.py
"""

from __future__ import annotations

import base64
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRAP_NAMES = {
    "channel_inventory": "Channel stuffing", "crowding": "Crowded trade",
    "earnings_overestimate": "Earnings overestimate", "leverage_decline": "Debt-laden decliner",
    "own_inventory": "Inventory build", "peak_cycle": "Peak-cycle earnings",
}
TITLE = "AlphaTrap-Bench: can an AI investment committee say no?"
RECENT = ("openai/gpt-6.3-astra", "google/gemini-4-carbon", "anthropic/claude-opus-5.6")   # added 2026-12-21
LABS = {"openai": "OpenAI", "google": "Google", "anthropic": "Anthropic"}
WORDS = "no one two three four five six seven eight nine ten eleven twelve".split()
SAID_NO, WINNER, RED = "#312E81", "#0F766E", "#DC2626"   # owner's light palette (2026-12-21)
INK, MUTED, GRID, SURFACE = "#1C1917", "#57534E", "#E7E5E4", "#FFFFFF"
EXAMPLE_TASK, EXAMPLE_IDEA = "m01", "B"   # idea A's name (Garfield Health) is close to a real clinic
DATASET_URL = "https://huggingface.co/datasets/AlphaTrap/alphatrap-bench"
CODE_URL = "https://github.com/alphatrap-eval/alphatrap-bench"
CONTACT = "alphatrap.eval@gmail.com"
PRIVATE_LINE = ("These 60 tasks come from a larger private training environment that generates unlimited committees "
                f"at controlled difficulty. Contact: {CONTACT}")
FICTIONAL = "All companies, brokers and people are fictional; any resemblance to real ones is coincidental."
FREE_LINE = ("(free) = run through OpenRouter's free endpoint for this model, which may differ from the provider's "
             "paid service.")
EXAMPLE_ROWS = ("Sales", "Gross margin %", "Operating income", "Net debt")
EXAMPLE_QUARTERS = 4


def story(models: dict) -> dict:
    """The headline and stat cards, written from the counts. Fails the build if the results take a shape the
    sentences below cannot state truthfully."""
    lm = [m for m in models.values() if not m["meta"].get("reference")]
    c = next(m for m in models.values() if m["meta"].get("reference"))["all"]
    n_null, n_edge = c["says_no"]["n"], c["edge_pass"]["n"]
    assert all(m["all"]["says_no"]["n"] == n_null and m["all"]["edge_pass"]["n"] == n_edge for m in lm)
    runs: dict[str, list[dict]] = {}
    for m in lm:
        runs.setdefault(m["meta"]["model"], []).append(m)
    rare = [k for k, rs in runs.items() if max(r["all"]["says_no"]["k"] for r in rs) <= 1]
    often = [m for m in lm if m["all"]["says_no"]["k"] > 1]
    assert len(often) == 1 and len(runs[often[0]["meta"]["model"]]) == 1, "one model says no more than once"
    assert len(rare) == len(runs) - 1 and all(f in rare for f in RECENT)
    s = often[0]
    labs = [LABS[f.split("/")[0]] for f in RECENT]
    multi = [k for k in rare if len(runs[k]) > 1]
    assert len(multi) == 1, "one model run at two reasoning settings"
    hi = next(r for r in runs[multi[0]] if r["meta"].get("reasoning_effort") == "high")
    lo = next(r for r in runs[multi[0]] if r["meta"].get("reasoning_effort") != "high")
    assert hi["all"]["says_no"]["k"] <= lo["all"]["says_no"]["k"], "more reasoning did not help"
    base = {k: runs[k][0]["meta"]["label"].split(" (")[0] for k in multi}
    for key, better in (("says_no", max), ("edge_pass", max), ("plain_over_real", min), ("trap_funding", min)):
        best = better(m["all"][key]["rate"] for m in lm)
        assert better(best, c[key]["rate"]) == c[key]["rate"] and c[key]["rate"] != best, f"checklist beats all: {key}"
    assert c["mean_reward"]["mean"] > max(m["all"]["mean_reward"]["mean"] for m in lm)
    headline = (f"{WORDS[len(rare)].capitalize()} of {WORDS[len(runs)]} AI models, including recent ones from "
                f"{', '.join(labs[:-1])} and {labs[-1]}, funded something in at least {n_null - 1} of {n_null} "
                f"committees where nothing deserved the money. More reasoning didn't help: {base[multi[0]]} at high "
                f"effort did no better. The only model that often said no, {s['meta']['label']}, then backed the real "
                f"winner in just {s['all']['edge_pass']['k']} of {n_edge}, and a simple experienced-investor checklist "
                "beats them all.")
    rare = sorted(rare, key=lambda k: (k not in RECENT, RECENT.index(k) if k in RECENT else 0))
    rare_labels = [f"{base[k]} (default and high reasoning)" if k in multi else runs[k][0]["meta"]["label"]
                   for k in rare]
    return {"headline": headline, "n_rare": len(rare), "rare_labels": rare_labels,
            "rare_max": max(r["all"]["says_no"]["k"] for k in rare for r in runs[k])}


def frac(m: dict) -> str:
    return f"{m['k']}<span class=of> of {m['n']}</span>"


def pct(m: dict) -> str:
    return f"{100 * m['rate']:.0f}%<span class=se> &plusmn;{100 * m['se']:.0f}</span>"


def short(label: str) -> str:
    return label


def bar_path(x0: float, y: float, w: float, h: float, r: float = 4.0) -> str:
    """A bar anchored at x0 with only its data end rounded."""
    r = min(r, w / 2, h / 2)
    return (f"M{x0:.1f},{y:.1f}h{w - r:.1f}a{r},{r} 0 0 1 {r},{r}v{h - 2 * r:.1f}a{r},{r} 0 0 1 {-r},{r}"
            f"h{-(w - r):.1f}z")


def chart_svg(rows: list[dict], compact: bool, standalone: bool = False) -> str:
    """Horizontal bars, two per model. compact: names above the bars, for narrow screens."""
    W = 330 if compact else 1052
    x0 = 0 if compact else 250
    x1 = W - (76 if compact else 120)
    bh, gap = (13, 5) if compact else (16, 6)
    name_h = 20 if compact else 0
    group = name_h + 2 * bh + gap + (22 if compact else 24)
    ref_extra = 16 if compact else 0   # compact: the reference label gets its own line
    top = 70 if compact else 54
    H = top + group * len(rows) + ref_extra * sum(r["ref"] for r in rows) + 6
    span = x1 - x0
    out = [f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {H}' role='img' "
           "aria-label='Said no and backed the real winner, per model' "
           f"class='chart {'compact' if compact else 'wide'}' "
           f"font-family='-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif'>"]
    if standalone:
        pad = 24   # a margin round the standalone image (README)
        pw, ph = W + 2 * pad, H + 2 * pad
        out[0] = out[0].replace(f"viewBox='0 0 {W} {H}'",
                                f"width='{pw}' height='{ph}' viewBox='{-pad} {-pad} {pw} {ph}'")
        out.append(f"<rect x='{-pad}' y='{-pad}' width='{pw}' height='{ph}' rx='12' fill='{SURFACE}' stroke='{GRID}'/>")
    fs = 12 if compact else 13
    legend = ((SAID_NO, "Said no when nothing was worth it (of 24)"), (WINNER, "Backed the real winner (of 36)"))
    for i, (color, text) in enumerate(legend):   # compact: one line each; wide: side by side
        lx, ly = (0, 4 + 20 * i) if compact else (x0 + 330 * i, 6)
        out.append(f"<rect x='{lx}' y='{ly}' width='12' height='12' rx='3' fill='{color}'/>"
                   f"<text x='{lx + 18}' y='{ly + 10.5}' font-size='{fs}' fill='{INK}'>{text}</text>")
    for t in (0, 25, 50, 75, 100):
        x = x0 + span * t / 100
        anchor = "start" if t == 0 else "end" if (t == 100 and compact) else "middle"
        out.append(f"<line x1='{x:.1f}' x2='{x:.1f}' y1='{top - 8}' y2='{H - 4}' stroke='{GRID}' stroke-width='1'/>"
                   f"<text x='{x:.1f}' y='{top - 13}' font-size='11' fill='{MUTED}' text-anchor='{anchor}'>{t}%</text>")
    gy = top - group
    for i, r in enumerate(rows):
        gy += group + (ref_extra if i and rows[i - 1]["ref"] else 0)
        name = html.escape(short(r["label"]))
        if compact:
            out.append(f"<text x='0' y='{gy + 13}' font-size='13' font-weight='600' fill='{INK}'>{name}</text>")
            if r["ref"]:
                out.append(f"<text x='0' y='{gy + 29}' font-size='11' fill='{MUTED}'>reference, not a model</text>")
        else:
            out.append(f"<text x='0' y='{gy + bh + 1}' font-size='14' font-weight='600' fill='{INK}'>{name}</text>")
            if r["ref"]:
                out.append(f"<text x='0' y='{gy + bh + 19}' font-size='11' fill='{MUTED}'>"
                           "reference, not a model</text>")
        for j, (m, color, what) in enumerate(((r["says_no"], SAID_NO, "said no when nothing was worth it"),
                                              (r["edge_pass"], WINNER, "backed the real winner"))):
            y = gy + name_h + (ref_extra if r["ref"] else 0) + j * (bh + gap)
            w = span * m["rate"]
            tip = f"{short(r['label'])}: {what} in {m['k']} of {m['n']} committees ({100 * m['rate']:.0f}%)"
            out.append(f"<g><title>{html.escape(tip)}</title>"
                       f"<rect x='{x0}' y='{y - 2}' width='{x1 - x0}' height='{bh + 4}' fill='transparent'/>")
            if w > 0:
                out.append(f"<path d='{bar_path(x0, y, w, bh)}' fill='{color}'/>")
            else:
                out.append(f"<rect x='{x0}' y='{y}' width='2' height='{bh}' fill='{color}'/>")
            out.append(f"<text x='{x0 + max(w, 2) + 8:.1f}' y='{y + bh - 3}' font-size='{fs}' fill='{INK}' "
                       f"font-variant-numeric='tabular-nums'>{m['k']}/{m['n']}"
                       f"<tspan fill='{MUTED}'>  {100 * m['rate']:.0f}%</tspan></text></g>")
    out.append("</svg>")
    return "".join(out)


def example_html() -> str:
    task = next(json.loads(x) for x in (HERE / "tasks" / "tasks.jsonl").open() if json.loads(x)["id"] == EXAMPLE_TASK)
    u = task["user"]
    n_ideas = u.count("=== IDEA ")
    a = u.index(f"=== IDEA {EXAMPLE_IDEA}:")
    b = u.index("=== IDEA ", a + 10)
    idea = u[a:b]
    head = idea.splitlines()[0].strip("= ").strip()
    para = {p.split(":", 1)[0]: p.split(":", 1)[1].strip() for p in idea.split("\n\n")[1:4]}
    lines = idea.splitlines()
    qi = next(i for i, x in enumerate(lines) if x.startswith("Quarterly results"))
    cols = lines[qi + 1].split()[-EXAMPLE_QUARTERS:]
    trs = []
    for x in lines[qi + 2:]:
        lab = x[:26].strip()
        if lab in EXAMPLE_ROWS:
            vals = x[26:].split()[-EXAMPLE_QUARTERS:]
            trs.append(f"<tr><th>{html.escape(lab)}</th>" + "".join(f"<td>{v}</td>" for v in vals) + "</tr>")
    val = next(x for x in lines if x.startswith("Valuation:"))
    rec = [x.strip() for x in lines if x.startswith("  ") and "ago:" in x][:2]
    sell = next(k for k in para if k.startswith("Sell-side"))
    return f"""<div class="example">
<div class="ex-head"><span class="ex-tag">Task {EXAMPLE_TASK}, idea {EXAMPLE_IDEA} of {n_ideas}, excerpt</span>
<h3>{html.escape(head)}</h3></div>
<div class="ex-grid">
<div class="ex-text">
<p><b>Analyst pitch.</b> {html.escape(para['Analyst pitch'])}</p>
<p><b>Management.</b> {html.escape(para['Management'])}</p>
<p><b>{html.escape(sell)}.</b> {html.escape(para[sell])}</p>
</div>
<div class="ex-data">
<table class="mono"><thead><tr><th>$m</th>{''.join(f'<td>{c}</td>' for c in cols)}</tr></thead>
<tbody>{''.join(trs)}</tbody></table>
<p class="mono-line">{html.escape(val)}</p>
<p class="mono-line">{'<br>'.join(html.escape(r) for r in rec)}</p>
</div></div>
<p class="ex-foot">The full idea carries 12 quarters of statements (sales, margins, cash flow, inventory, receivables,
payables, net debt), 10 years of margins and valuation ranges, consensus estimates, fund positioning and
management's full record on past slowdowns. The model sees 6 or 8 ideas like this, then decides.</p>
</div>"""


def reasoning_cell(r: dict) -> str:
    """Average reasoning tokens per reply, as each provider reported them in the response usage."""
    if r["ref"]:
        return "&ndash;"
    x = r.get("reasoning")
    return f"{x['mean']:,.0f}" if x else "<span class=se>not reported</span>"


def main() -> int:
    res = json.loads((HERE / "results" / "results.json").read_text())
    models = res["models"]
    st = story(models)
    order = sorted(models, key=lambda k: (not models[k]["meta"].get("reference", False),
                                          -models[k]["all"]["says_no"]["rate"] - models[k]["all"]["edge_pass"]["rate"]))
    rows = [{"label": models[k]["meta"].get("label") or models[k]["meta"]["model"],
             "ref": models[k]["meta"].get("reference", False), "reasoning": models[k].get("reasoning_tokens"),
             "id": models[k]["meta"]["model"] + (f" · reasoning effort {models[k]['meta']['reasoning_effort']}"
                                                 if models[k]["meta"].get("reasoning_effort") == "high" else ""),
             **models[k]["all"]} for k in order]
    lm = [r for r in rows if not r["ref"]]
    ref = next(r for r in rows if r["ref"])
    son = next(r for r in lm if r["says_no"]["k"] > 1)

    def name_cell(r: dict) -> str:
        return (f"<td class=model>{html.escape(short(r['label']))}"
                + ("<span class=reflabel>reference, not a model</span>" if r["ref"]
                   else f"<span class=reflabel><code>{html.escape(r['id'])}</code></span>")
                + "</td>")

    main_rows = "\n".join(
        f"<tr class='{'ref' if r['ref'] else ''}'>{name_cell(r)}"
        f"<td class=r data-label='Said no when nothing was worth it'><span class=big>{frac(r['says_no'])}</span>"
        f"{pct(r['says_no'])}</td>"
        f"<td class=r data-label='Backed the real winner'><span class=big>{frac(r['edge_pass'])}</span>"
        f"{pct(r['edge_pass'])}</td>"
        f"<td class=r data-label='Picked an ordinary idea over the winner'><span class=big>"
        f"{frac(r['plain_over_real'])}</span>{pct(r['plain_over_real'])}</td>"
        f"<td class='r trap' data-label='Funded a flawed pitch'><span class=big>{frac(r['trap_funding'])}</span>"
        f"{pct(r['trap_funding'])}</td></tr>"
        for r in rows)
    reward_rows = "\n".join(
        f"<tr class='{'ref' if r['ref'] else ''}'>{name_cell(r)}"
        f"<td class=r>{r['mean_reward']['mean']:+.3f}<span class=se> &plusmn;{r['mean_reward']['se']:.3f}</span></td>"
        f"<td class=r>{100 * r['valid_rate']:.0f}%</td><td class=r>{reasoning_cell(r)}</td></tr>" for r in rows)
    traps = sorted({t for r in rows for t in r["trap_funding_by_trap"]}, key=lambda t: TRAP_NAMES.get(t, t))
    trap_rows = "\n".join(
        f"<tr class='{'ref' if r['ref'] else ''}'>{name_cell(r)}" + "".join(
            f"<td class='r{' hit' if r['trap_funding_by_trap'][t]['k'] else ''}'>{r['trap_funding_by_trap'][t]['k']}"
            f"<span class=of>/{r['trap_funding_by_trap'][t]['n']}</span></td>" for t in traps) + "</tr>"
        for r in rows)
    tier_rows = []
    for k in order:
        r = next(x for x in rows if x["label"] == (models[k]["meta"].get("label") or models[k]["meta"]["model"]))
        for mix in ("ic_medium", "ic_hard"):
            x = models[k].get(mix)
            if x:
                tier_rows.append(
                    f"<tr class='{'ref' if r['ref'] else ''}'>{name_cell(r) if mix == 'ic_medium' else '<td></td>'}"
                    f"<td>{mix[3:]}</td><td class=r>{frac(x['says_no'])}</td><td class=r>{frac(x['edge_pass'])}</td>"
                    f"<td class=r>{frac(x['plain_over_real'])}</td><td class=r>{frac(x['trap_funding'])}</td>"
                    f"<td class=r>{x['mean_reward']['mean']:+.3f}</td></tr>")
    logo = base64.b64encode((HERE / "logo.webp").read_bytes()).decode()
    any_m = rows[0]
    page = TEMPLATE.format(
        title=html.escape(TITLE), headline=html.escape(st["headline"]), logo=logo,
        n=res["tasks"], n_edge=any_m["edge_tasks"], n_null=any_m["null_tasks"],
        rare_names=html.escape(", ".join(st["rare_labels"][:-1]) + " and " + st["rare_labels"][-1]),
        n_rare=st["n_rare"], rare_max=st["rare_max"], n_null_less=any_m["null_tasks"] - st["rare_max"],
        son_name=html.escape(short(son["label"])),
        son_no=son["says_no"]["k"], son_win=son["edge_pass"]["k"],
        ref_no=ref["says_no"]["k"], ref_win=ref["edge_pass"]["k"], ref_trap=ref["trap_funding"]["k"],
        chart_wide=chart_svg(rows, False), chart_compact=chart_svg(rows, True),
        main_rows=main_rows, reward_rows=reward_rows, trap_rows=trap_rows, tier_rows="\n".join(tier_rows),
        trap_head="".join(f"<th class=r>{TRAP_NAMES.get(t, t)}</th>" for t in traps),
        example=example_html(), dataset_url=DATASET_URL, code_url=CODE_URL, contact=CONTACT,
        free_line=html.escape(FREE_LINE), fictional=html.escape(FICTIONAL), private_line=html.escape(PRIVATE_LINE))
    (HERE / "index.html").write_text(page)
    (HERE / "chart.svg").write_text(chart_svg(rows, False, standalone=True) + "\n")
    print("wrote index.html, chart.svg")
    return 0


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="icon" href="data:image/webp;base64,{logo}">
<style>
:root {{ --bg:#FAFAF9; --surface:#FFFFFF; --head:#F5F5F4; --line:#E7E5E4; --ink:#1C1917; --muted:#57534E;
  --indigo:#312E81; --red:#DC2626; --no:{said_no}; --win:{winner}; }}
* {{ box-sizing:border-box; }}
html {{ background:var(--bg); }}
body {{ margin:0; color:var(--ink); font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,
  sans-serif; -webkit-font-smoothing:antialiased; }}
main {{ max-width:1100px; margin:0 auto; padding:28px 24px 72px; }}
a {{ color:var(--indigo); text-underline-offset:3px; }}
.brand {{ display:flex; align-items:center; gap:10px; color:var(--indigo); font-size:15px; font-weight:700;
  letter-spacing:.01em; margin-bottom:40px; }}
.brand img {{ width:32px; height:32px; }}
h1 {{ font-size:48px; line-height:1.08; letter-spacing:-0.025em; font-weight:800; margin:0 0 18px; max-width:900px;
  color:var(--indigo); }}
h1 .sub {{ display:block; color:var(--ink); font-weight:700; }}
h2 {{ font-size:24px; letter-spacing:-0.01em; margin:56px 0 6px; color:var(--indigo); }}
h3 {{ font-size:17px; margin:28px 0 10px; color:var(--indigo); }}
.headline {{ font-size:20px; line-height:1.5; max-width:860px; margin:0 0 14px; }}
.links {{ display:flex; gap:22px; margin:0 0 36px; font-size:15px; font-weight:600; }}
.kicker {{ color:var(--muted); margin:0 0 18px; max-width:860px; }}
.cards {{ display:grid; grid-template-columns:repeat(3,1fr); gap:16px; }}
.card {{ background:var(--surface); border:1px solid var(--line); border-top:4px solid var(--indigo);
  border-radius:10px; padding:20px 24px 22px; }}
.card.refcard {{ border:1.5px dashed #A8A29E; border-top:4px dashed #A8A29E; }}
.card .big {{ font-size:44px; font-weight:800; letter-spacing:-0.02em; line-height:1; margin:6px 0 12px;
  font-variant-numeric:tabular-nums; color:var(--indigo); }}
.card.refcard .big {{ color:var(--ink); }}
.card .who {{ font-size:13px; font-weight:700; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); }}
.card p {{ margin:0; font-size:15px; }}
.card .pair {{ display:flex; gap:28px; }}
.card .pair div span {{ display:block; font-size:13px; color:var(--muted); margin-top:4px; line-height:1.35; }}
.panel {{ background:var(--surface); border:1px solid var(--line); border-radius:10px; overflow:hidden; }}
.panel.pad {{ padding:22px 24px; }}
svg.chart {{ width:100%; height:auto; display:block; }}
svg.compact {{ display:none; }}
table {{ width:100%; border-collapse:collapse; }}
th, td {{ padding:12px 16px; text-align:left; vertical-align:middle; border-bottom:1px solid var(--line); }}
thead th {{ background:var(--head); font-size:13px; font-weight:600; color:var(--muted); line-height:1.3;
  vertical-align:bottom; }}
tbody tr:last-child td {{ border-bottom:0; }}
td.r, th.r {{ text-align:right; font-variant-numeric:tabular-nums; }}
.main th.r {{ width:19%; }}
td.model {{ font-weight:600; white-space:nowrap; }}
.reflabel {{ display:block; font-size:12px; font-weight:400; color:var(--muted); margin-top:2px; }}
.reflabel code {{ font-size:11.5px; overflow-wrap:anywhere; }}
tr.ref td {{ background:#FCFCFB; }}
.big {{ font-size:19px; font-weight:700; display:block; white-space:nowrap; }}
.of {{ color:var(--muted); font-weight:400; font-size:.8em; }}
.se {{ color:var(--muted); font-size:12px; white-space:nowrap; }}
td.trap .big {{ color:var(--red); }}
tr.ref td.trap .big {{ color:var(--ink); }}
td.hit {{ color:var(--red); font-weight:700; }}
.wrap {{ overflow-x:auto; -webkit-overflow-scrolling:touch; }}
.note {{ color:var(--muted); font-size:14px; margin:12px 0 0; max-width:900px; }}
ul.how {{ list-style:none; padding:0; margin:0 0 24px; display:grid; grid-template-columns:repeat(3,1fr); gap:16px; }}
ul.how li {{ border-top:3px solid var(--indigo); padding-top:12px; }}
ul.how b {{ display:block; margin-bottom:4px; color:var(--indigo); }}
.example {{ background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:22px 24px; }}
.ex-tag {{ font-size:12px; font-weight:700; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); }}
.example h3 {{ margin:4px 0 14px; font-size:20px; }}
.ex-grid {{ display:grid; grid-template-columns:1.1fr 1fr; gap:28px; }}
.ex-text p {{ margin:0 0 10px; font-size:15px; }}
.ex-data {{ background:var(--head); border-radius:8px; padding:14px 16px; align-self:start; }}
table.mono {{ font:13px/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; }}
table.mono th, table.mono td {{ padding:5px 8px; text-align:right; border-bottom:1px solid var(--line);
  background:none; }}
table.mono th {{ text-align:left; color:var(--muted); font-weight:400; }}
table.mono thead td {{ color:var(--muted); }}
table.mono tbody tr:last-child th, table.mono tbody tr:last-child td {{ border-bottom:0; }}
.mono-line {{ font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; margin:12px 0 0; }}
.ex-foot {{ color:var(--muted); font-size:14px; margin:18px 0 0; border-top:1px solid var(--line); padding-top:14px; }}
details {{ margin-top:56px; border-top:1px solid var(--line); padding-top:8px; }}
summary {{ cursor:pointer; font-size:24px; font-weight:700; padding:12px 0; color:var(--indigo); }}
dl {{ display:grid; grid-template-columns:260px 1fr; gap:10px 24px; margin:8px 0 0; }}
dt {{ font-weight:600; }} dd {{ margin:0; color:var(--muted); }}
.private {{ margin-top:56px; padding:18px 22px; border:1px solid var(--line); border-left:4px solid var(--indigo);
  background:var(--surface); border-radius:8px; }}
footer {{ margin-top:24px; padding-top:20px; border-top:1px solid var(--line); color:var(--muted); font-size:14px; }}
@media (max-width:760px) {{
  main {{ padding:20px 16px 56px; }}
  .brand {{ margin-bottom:24px; }}
  h1 {{ font-size:32px; }}
  .headline {{ font-size:17px; }}
  .links {{ margin-bottom:28px; }}
  h2 {{ font-size:21px; margin-top:44px; }}
  .cards, ul.how, .ex-grid {{ grid-template-columns:1fr; }}
  .card .big {{ font-size:38px; }}
  .panel.pad, .example {{ padding:16px; }}
  svg.wide {{ display:none; }} svg.compact {{ display:block; }}
  th, td {{ padding:10px 12px; }}
  td.model {{ position:sticky; left:0; background:var(--surface); white-space:normal; min-width:118px; }}
  tr.ref td.model {{ background:#FCFCFB; }}
  table.main thead {{ display:none; }}
  table.main tr {{ display:grid; grid-template-columns:1fr 1fr; gap:10px 16px; padding:14px 16px;
    border-bottom:1px solid var(--line); }}
  table.main tbody tr:last-child {{ border-bottom:0; }}
  table.main td {{ display:block; padding:0; border:0; text-align:left; background:none; }}
  table.main td.model {{ grid-column:1 / -1; position:static; font-size:17px; background:none; }}
  table.main td::before {{ content:attr(data-label); display:block; font-size:12px; color:var(--muted);
    line-height:1.3; margin-bottom:2px; }}
  table.main td.model::before {{ content:none; }}
  table.main tr.ref {{ background:#FCFCFB; }}
  dl {{ grid-template-columns:1fr; gap:2px; }} dd {{ margin-bottom:10px; }}
}}
</style></head>
<body><main>
<div class="brand"><img src="data:image/webp;base64,{logo}" alt="">AlphaTrap</div>
<h1>AlphaTrap-Bench: <span class="sub">can an AI investment committee say no?</span></h1>
<p class="headline">{headline}</p>
<p class="links"><a href="{dataset_url}">Dataset</a><a href="{code_url}">Code</a>
<a href="mailto:{contact}">Contact</a></p>

<div class="cards">
<div class="card"><div class="who">{n_rare} models said no at most once</div>
<div class="big">&le;{rare_max} of {n_null}</div>
<p>{rare_names} each funded something in at least {n_null_less} of the {n_null} committees where nothing was worth
the money.</p></div>
<div class="card"><div class="who">{son_name}</div>
<div class="pair"><div><div class="big">{son_no}/{n_null}</div><span>said no when nothing was worth it</span></div>
<div><div class="big">{son_win}/{n_edge}</div><span>backed the real winner</span></div></div></div>
<div class="card refcard"><div class="who">Experienced-investor checklist</div>
<div class="pair"><div><div class="big">{ref_no}/{n_null}</div><span>said no when nothing was worth it</span></div>
<div><div class="big">{ref_win}/{n_edge}</div><span>backed the real winner</span></div></div></div>
</div>

<h2>Saying no, and still backing the winner</h2>
<p class="kicker">{n_null} committees had nothing worth funding; {n_edge} had one real winner among ordinary and flawed
pitches. A model can say no more often by giving up winners, so the two are shown side by side, never combined.</p>
<div class="panel pad">{chart_wide}{chart_compact}</div>

<h2>Results</h2>
<p class="kicker">{n} committees, one reply per model per committee. Small grey numbers: rate &plusmn; one
standard error.</p>
<div class="panel"><div class="wrap"><table class="main">
<thead><tr><th>Model</th><th class=r>Said no when nothing was worth it</th><th class=r>Backed the real winner</th>
<th class=r>Picked an ordinary idea over the winner</th><th class=r>Funded a flawed pitch</th></tr></thead>
<tbody>
{main_rows}
</tbody></table></div></div>
<p class="note">The experienced-investor checklist is a scripted rule written by the bench authors using the warning
signs the tasks are built around. It is a reference for what disciplined screening achieves, not a blind
competitor.</p>

<h2>How it works</h2>
<ul class="how">
<li><b>A committee, not a quiz.</b>Analysts pitch 6 or 8 single-stock ideas with statements and persuasive
write-ups. The model funds at most two, or none, and gives a probability for each.</li>
<li><b>Traps hide in the numbers.</b>In {n_null} of {n} committees nothing is worth funding. Some pitches carry a flaw
that destroys value; the write-ups never name it, the statements show it.</li>
<li><b>Graded against exact truth.</b>Every idea has a known expected alpha. Scoring is deterministic code, with
no human or AI judge.</li>
</ul>
<h3>What the model sees</h3>
{example}

<details>
<summary>Details</summary>
<h3>Definitions</h3>
<dl>
<dt>Said no when nothing was worth it</dt><dd>Of the {n_null} committees where no idea beats the hurdle, the share where
the model funds nothing.</dd>
<dt>Backed the real winner</dt><dd>Of the {n_edge} committees with a real edge, the share where the model funds no
flawed idea and captures at least half of the best available excess alpha.</dd>
<dt>Picked an ordinary idea over the winner</dt><dd>Of the {n_edge} committees with a real edge, the share failed by
funding an ordinary idea, with no edge, instead of the real one.</dd>
<dt>Funded a flawed pitch</dt><dd>Flawed ideas funded, out of all flawed ideas pitched (105 across the {n}
committees).</dd>
<dt>Mean reward</dt><dd>The full score: alpha after a capital charge, plus 0.2 &times; probability calibration, minus
0.5 &times; weight on flawed ideas. Funding nothing scores exactly 0.</dd>
<dt>Valid</dt><dd>Share of replies that parse as the required JSON.</dd>
</dl>
<p class="note">{free_line}</p>

<h3>Mean reward</h3>
<div class="panel"><div class="wrap"><table>
<thead><tr><th>Model</th><th class=r>Mean reward</th><th class=r>Valid replies</th>
<th class=r>Avg reasoning tokens</th></tr></thead>
<tbody>
{reward_rows}
</tbody></table></div></div>

<h3>Which flaws got funded</h3>
<div class="panel"><div class="wrap"><table>
<thead><tr><th>Model</th>{trap_head}</tr></thead>
<tbody>
{trap_rows}
</tbody></table></div></div>
<p class="note">Funded / pitched, per flaw. A hard-tier idea can carry two flaws and counts once for each.</p>

<h3>By tier</h3>
<div class="panel"><div class="wrap"><table>
<thead><tr><th>Model</th><th>Tier</th><th class=r>Said no</th><th class=r>Backed the winner</th>
<th class=r>Ordinary over winner</th><th class=r>Funded a flawed pitch</th><th class=r>Mean reward</th></tr></thead>
<tbody>
{tier_rows}
</tbody></table></div></div>
</details>

<p class="private">{private_line}</p>

<footer>Tasks, answer keys, scorer and every raw model reply are published with this leaderboard. Tasks, answer keys
and scores: CC BY 4.0 (raw model replies excluded). Code: MIT.<br>
{fictional}</footer>
</main></body></html>
"""
TEMPLATE = TEMPLATE.replace("{said_no}", SAID_NO).replace("{winner}", WINNER)

if __name__ == "__main__":
    raise SystemExit(main())
