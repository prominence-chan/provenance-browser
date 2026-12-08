"""Render .github/assets/benchmarks-abb.svg: agent-browser-benchmark, Provenance Browser against every harness in it
(Claude in Chrome, Playwright MCP on Chrome and WebKit, Orca, Safari MCP), all on Claude Code with Claude Opus 5.5.
Per harness: runs passed with the 95% Wilson interval, probes solid, median input tokens per run, list-price cost of
the whole run set, and median time per run. Same look as bench/chart_public_hard.py.

  python3 bench/chart_abb.py [--png out.png]

Numbers come from bench/abb_row.py rows() (k1-print and k1-network left out for every harness)."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from chart import CIC, PB, icon_tag  # noqa: E402
from chart_public_hard import INK, MUTED, RULE, render  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), ".github", "assets", "benchmarks-abb.svg")
OTHER = "#9aa3b2"


def wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def svg(rows):
    W, top, bar, step = 900, 132, 16, 26
    xn = 28                 # harness name
    xp, wp = 214, 120       # pass rate, axis 80-100%
    lo_axis = 0.80
    xt, wt = 486, 70        # median input tokens
    xc, wc = 632, 58        # cost
    xs, ws = 772, 50        # median time
    H = top + len(rows) * step + 70
    f = 'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"'
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" {f}>',
         f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="#ffffff" stroke="#e3e6eb"/>',
         icon_tag(28, 22, 44),
         f'<text x="84" y="38" font-size="17" font-weight="600" fill="{INK}">agent-browser-benchmark: Provenance '
         'Browser vs every harness</text>',
         f'<text x="84" y="60" font-size="12.5" fill="{MUTED}">Claude Code with Claude Opus 5.5 (medium), 35 local '
         'fixture tasks: 20 probes, 8 realistic tasks, 5 bug hunts,</text>',
         f'<text x="84" y="77" font-size="12.5" fill="{MUTED}">a baseline; 3 to 5 runs each. Checked against what the '
         'fixture server received.</text>']
    head = f'font-size="11.5" font-weight="600" fill="{MUTED}" letter-spacing=".04em"'
    o += [f'<text x="{xn}" y="{top - 12}" {head}>HARNESS</text>',
          f'<text x="{xp}" y="{top - 12}" {head}>RUNS PASSED (95% CI)</text>',
          f'<text x="{xt}" y="{top - 12}" {head}>MEDIAN TOKENS</text>',
          f'<text x="{xc}" y="{top - 12}" {head}>COST, ALL RUNS</text>',
          f'<text x="{xs}" y="{top - 12}" {head}>MEDIAN TIME</text>']
    mt, mc, ms = (max(r[k] for r in rows) for k in ("tokens", "cost", "secs"))
    o.append(f'<line x1="28" y1="{top - 4}" x2="{W - 28}" y2="{top - 4}" stroke="{RULE}"/>')
    # pass-rate axis guides: 80%, 90%, 100%
    for frac in (0.8, 0.9, 1.0):
        gx = xp + wp * (frac - lo_axis) / (1 - lo_axis)
        o.append(f'<line x1="{gx:.1f}" y1="{top}" x2="{gx:.1f}" y2="{top + len(rows) * step - 6}" stroke="#d5d9e0" '
                 'stroke-dasharray="2 3"/>')
        o.append(f'<text x="{gx:.1f}" y="{top + len(rows) * step + 8}" font-size="10" fill="{MUTED}" '
                 f'text-anchor="middle">{frac:.0%}</text>')
    y = top
    for r in rows:
        pb = r["variant"] == "provenance-browser"
        col = PB if pb else CIC if r["variant"] == "claude-in-chrome" else OTHER
        weight = ' font-weight="600"' if pb else ""
        o.append(f'<text x="{xn}" y="{y + 12.5}" font-size="13"{weight} fill="{INK}">{r["label"]}</text>')
        k, n = r["passed"], r["runs"]
        lo, hi = wilson(k, n)
        sx = lambda v: xp + wp * max(0.0, v - lo_axis) / (1 - lo_axis)  # noqa: E731
        o.append(f'<rect x="{xp}" y="{y}" width="{sx(k / n) - xp:.1f}" height="{bar}" rx="4" fill="{col}"/>')
        cy = y + bar / 2
        o.append(f'<line x1="{sx(lo):.1f}" y1="{cy}" x2="{sx(hi):.1f}" y2="{cy}" stroke="{INK}" stroke-width="1.3"/>')
        for xx in (sx(lo), sx(hi)):
            o.append(f'<line x1="{xx:.1f}" y1="{cy - 4.5}" x2="{xx:.1f}" y2="{cy + 4.5}" stroke="{INK}" '
                     'stroke-width="1.3"/>')
        o.append(f'<text x="{xp + wp + 10}" y="{y + 12.5}" font-size="12" fill="{INK}"><tspan font-weight="600">'
                 f'{k}/{n}</tspan><tspan fill="{MUTED}" font-size="11"> · {r["solid"]}/{r["probes"]} probes</tspan>'
                 '</text>')
        for x0, w0, val, m, lab in ((xt, wt, r["tokens"], mt, f'{r["tokens"] / 1000:.0f}k'),
                                    (xc, wc, r["cost"], mc, f'${r["cost"]:.1f}'),
                                    (xs, ws, r["secs"], ms, f'{r["secs"]:.0f} s')):
            bw = max(2, w0 * val / m)
            o.append(f'<rect x="{x0}" y="{y}" width="{bw:.1f}" height="{bar}" rx="4" fill="{col}"/>')
            o.append(f'<text x="{x0 + bw + 7:.1f}" y="{y + 12.5}" font-size="12"{weight} fill="{INK}">{lab}</text>')
        y += step
    y += 18
    o.append(f'<line x1="28" y1="{y}" x2="{W - 28}" y2="{y}" stroke="{RULE}"/>')
    notes = ("The five other rows are the benchmark author’s published runs (Claude Code 2.1.285, Sep 2026); "
             "Provenance Browser ran in the same harness.",
             "Print-media and request-body probes (k1-print, k1-network) are left out for every harness; probe solid = "
             "2 of 3 runs passed.")
    for i, t in enumerate(notes):
        o.append(f'<text x="28" y="{y + 22 + i * 17}" font-size="11.5" fill="{MUTED}">{t}</text>')
    o.append("</svg>")
    return "\n".join(o) + "\n"


def main(argv):
    import abb_row
    rows = abb_row.rows()
    rows = [r for r in rows if r["variant"] == "provenance-browser"] + \
        [r for r in rows if r["variant"] != "provenance-browser"]
    with open(OUT, "w") as fh:
        fh.write(svg(rows))
    print(OUT)
    if "--png" in argv:
        render(OUT, argv[argv.index("--png") + 1])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
