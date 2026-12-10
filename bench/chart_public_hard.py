"""Render .github/assets/benchmarks-public-hard.svg: the public hard benchmarks (Online-Mind2Web and Odysseys
subsets), Provenance Browser vs Claude in Chrome, both on Claude Code with Claude Opus 5.5. Per benchmark: pass rate
with its 95% Wilson interval, the paired per-task difference with its bootstrap CI, and per-run tokens, dollars and
wall time. Same look as bench/chart.py.

  python3 bench/chart_public_hard.py [--png out.png]

Everything is read from bench/results/<suite>_runs.jsonl through bench/public_hard.py balanced() (the published runs:
Provenance Browser from ph4, Claude in Chrome from ph1; the same runs as `python3 bench/public_hard.py report SUITE`,
excluded tasks left out)."""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from chart import CIC, PB, icon_tag  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), ".github", "assets", "benchmarks-public-hard.svg")
BENCHES = (("om2w", "Online-Mind2Web"), ("odysseys", "Odysseys"), ("webgames", "WebGames"))
COLORS = {"pb": PB, "cic": CIC}
NAMES = {"pb": "Provenance Browser", "cic": "Claude in Chrome"}
INK, MUTED, RULE = "#1d2330", "#6b7280", "#eef0f3"
SLEPT = 2700 + 600  # same cut as public_hard.secs(): a clock that ran through a system sleep isn't wall time


def webgames_recs():
    import json
    path = os.path.join(HERE, "results", "webgames_pilot_runs.jsonl")
    wanted = {("pb", "pb2"), ("cic", "cic1")}
    return [r for r in (json.loads(l) for l in open(path) if l.strip()) if (r["config"], r["tag"]) in wanted]


def stats(suite):
    import public_hard as ph
    from run import wilson
    if suite == "webgames":
        recs = webgames_recs()
        cost_fn = lambda rs: [r for r in rs if not r.get("timed_out") and r["secs"] <= 600 + 600
                              and not (r.get("tool_calls", 0) >= 60 and not r.get("ok"))]
    else:
        recs, _ = ph.balanced(suite)
        cost_fn = lambda rs: ph.cost_runs(suite, rs)
    out = {}
    for c in ("pb", "cic"):
        rs = [r for r in recs if r["config"] == c]
        n, k = len(rs), sum(r["ok"] for r in rs)
        cr = cost_fn(rs)
        cn = max(len(cr), 1)
        out[c] = dict(k=k, n=n, ci=wilson(k, n), tokens=sum(r["tokens"] for r in cr) / cn,
                      cost=sum(r.get("cost", 0) for r in cr) / cn, secs=sum(r["secs"] for r in cr) / cn)
    tasks = {r["task"] for r in recs}
    runs = {t: sum(r["task"] == t and r["config"] == "pb" for r in recs) for t in tasks}
    _, mean, lo, hi, wins, losses, p = ph.paired(recs)
    return dict(cfg=out, tasks=len(tasks), twice=sum(v > 1 for v in runs.values()), runs=out["pb"]["n"],
                diff=(mean, lo, hi, wins, losses, p))


def tok(v):
    return f"{v / 1e6:.2f}M" if v >= 1e6 else f"{v / 1000:.0f}k"


def pts(v):
    return f"{v * 100:+.1f}".replace("-", "−")


def svg(rows):
    W, top, bar, step = 900, 128, 18, 22
    # panels: (x, bar width at the row's max), label right of the bar
    xp, wp = 186, 140    # pass rate, fixed 0-100% axis
    xt, wt = 494, 66     # tokens per run
    xc, wc = 630, 52     # $ per run
    xs, ws = 750, 62     # secs per run
    rh = 24 + 2 * step + 30  # bars + the paired-difference line
    H = top + len(rows) * rh + 64
    f = 'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"'
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" {f}>',
         f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="#ffffff" stroke="#e3e6eb"/>',
         icon_tag(28, 22, 44),
         f'<text x="84" y="38" font-size="17" font-weight="600" fill="{INK}">Public hard benchmarks: Provenance Browser '
         'vs Claude in Chrome</text>',
         f'<text x="84" y="60" font-size="12.5" fill="{MUTED}">Claude Code (Opus 5.5), same Chrome, '
         'public benchmark subsets. Per-run averages; run counts are per tool.</text>']
    lx = 84
    for c in ("pb", "cic"):
        o.append(f'<rect x="{lx}" y="83" width="12" height="12" rx="2" fill="{COLORS[c]}"/>')
        o.append(f'<text x="{lx + 18}" y="94" font-size="12.5" fill="{INK}">{NAMES[c]}</text>')
        lx += 18 + int(len(NAMES[c]) * 6.9) + 24
    head = f'font-size="11.5" font-weight="600" fill="{MUTED}" letter-spacing=".04em"'
    o += [f'<text x="{xp}" y="{top - 8}" {head}>PASS RATE (95% CI)</text>',
          f'<text x="{xt}" y="{top - 8}" {head}>TOKENS PER RUN</text>',
          f'<text x="{xc}" y="{top - 8}" {head}>$ PER RUN</text>',
          f'<text x="{xs}" y="{top - 8}" {head}>TIME PER RUN</text>']
    y = top
    for name, s in rows:
        d = s["cfg"]
        o.append(f'<line x1="28" y1="{y}" x2="{W - 28}" y2="{y}" stroke="{RULE}"/>')
        o.append(f'<text x="28" y="{y + 32}" font-size="14" font-weight="600" fill="{INK}">{name}</text>')
        sub = (f'{s["tasks"]} tasks × 1 run' if s["runs"] == s["tasks"]
               else f'{s["tasks"]} tasks × {s["runs"] // s["tasks"]} runs' if s["runs"] == s["tasks"] * (s["runs"] // s["tasks"])
               else f'{s["tasks"]} tasks, {s["runs"]} runs')
        o.append(f'<text x="28" y="{y + 51}" font-size="12" fill="{MUTED}">{sub}</text>')
        if s["twice"] and s["runs"] != s["tasks"] * 2:
            o.append(f'<text x="28" y="{y + 67}" font-size="11" fill="{MUTED}">({s["twice"]} tasks run twice)</text>')
        # 100% guide for the pass-rate axis
        o.append(f'<line x1="{xp + wp}" y1="{y + 8}" x2="{xp + wp}" y2="{y + 16 + 2 * step - 4}" stroke="#d5d9e0" '
                 'stroke-dasharray="2 3"/>')
        mt, mc, ms = (max(d[c][k] for c in d) for k in ("tokens", "cost", "secs"))
        by = y + 12
        for c in ("pb", "cic"):
            v, col = d[c], COLORS[c]
            lo, hi = v["ci"]
            pw = wp * v["k"] / v["n"]
            o.append(f'<rect x="{xp}" y="{by}" width="{pw:.1f}" height="{bar}" rx="4" fill="{col}"/>')
            cy = by + bar / 2
            x_lo, x_hi = xp + wp * lo, xp + wp * hi
            o.append(f'<line x1="{x_lo:.1f}" y1="{cy}" x2="{x_hi:.1f}" y2="{cy}" stroke="{INK}" stroke-width="1.4"/>')
            for xx in (x_lo, x_hi):
                o.append(f'<line x1="{xx:.1f}" y1="{cy - 5}" x2="{xx:.1f}" y2="{cy + 5}" stroke="{INK}" '
                         'stroke-width="1.4"/>')
            o.append(f'<text x="{xp + wp + 10:.1f}" y="{by + 13.5}" font-size="12.5" fill="{INK}">'
                     f'<tspan font-weight="600">{v["k"] / v["n"]:.0%}</tspan><tspan fill="{MUTED}"> {v["k"]}/{v["n"]}'
                     f'</tspan><tspan fill="{MUTED}" font-size="11"> ({lo:.0%}–{hi:.0%})</tspan></text>')
            for x0, w0, val, m, lab in ((xt, wt, v["tokens"], mt, tok(v["tokens"])),
                                        (xc, wc, v["cost"], mc, f'${v["cost"]:.2f}'),
                                        (xs, ws, v["secs"], ms, f'{v["secs"]:.0f} s')):
                bw = max(2, w0 * val / m)
                o.append(f'<rect x="{x0}" y="{by}" width="{bw:.1f}" height="{bar}" rx="4" fill="{col}"/>')
                o.append(f'<text x="{x0 + bw + 8:.1f}" y="{by + 13.5}" font-size="12.5" font-weight="600" '
                         f'fill="{INK}">{lab}</text>')
            by += step
        mean, dlo, dhi, wins, losses, p = s["diff"]
        o.append(f'<text x="{xp}" y="{by + 14}" font-size="11.5" fill="{MUTED}">paired difference (pb − cic): '
                 f'<tspan font-weight="600" fill="{INK}">{pts(mean)} pts</tspan> (95% CI {pts(dlo)} to {pts(dhi)}) · '
                 f'{wins} tasks better, {losses} worse · sign test p = {p:.2f}</text>')
        y += rh
    o.append(f'<line x1="28" y1="{y}" x2="{W - 28}" y2="{y}" stroke="{RULE}"/>')
    notes = ("Online-Mind2Web &amp; Odysseys: live web, judged on Sonnet 5.5 (majority of 3). WebGames: local, scored by password.",
             "Bars are scaled per benchmark; timeouts and turn-capped runs count in pass rate but are omitted from averages.")
    for i, t in enumerate(notes):
        o.append(f'<text x="28" y="{y + 24 + i * 17}" font-size="11.5" fill="{MUTED}">{t}</text>')
    o.append("</svg>")
    return "\n".join(o) + "\n"


def render(src, png):
    """2x PNG through headless Chrome on a throwaway profile (qlmanage crops a wide SVG to a square)."""
    import re, shutil, tempfile
    head = open(src).read(400)
    w, h = (re.search(f'{k}="([0-9.]+)"', head).group(1) for k in ("width", "height"))
    prof = tempfile.mkdtemp()
    try:
        subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new",
                        f"--user-data-dir={prof}", "--hide-scrollbars", "--force-device-scale-factor=2",
                        f"--window-size={w},{h}", f"--screenshot={os.path.abspath(png)}",
                        "file://" + os.path.abspath(src)], capture_output=True, timeout=60)
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    print(png)


def main(argv):
    png = argv[argv.index("--png") + 1] if "--png" in argv else None
    rows = [(title, stats(key)) for key, title in BENCHES]
    with open(OUT, "w") as fh:
        fh.write(svg(rows))
    print(OUT)
    if png:
        render(OUT, png)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
