"""Render assets/benchmarks.svg: tokens and tool calls per run, Provenance Browser vs Claude in Chrome.

  python3 bench/chart.py [--tag T,...]     default: the published set (bench/run.py PUBLISHED)

The first two suites are fixed numbers from earlier runs (see README); the hard and image-heavy suites are read from
bench/results/{hard,image}_runs.jsonl. --tag filters the hard suite only."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets", "benchmarks.svg")
PB, CIC = "#f07a1a", "#8a94a6"

FIXED = [  # (suite, label, {cfg: (passed, runs, avg tokens, avg calls, avg secs)})
    ("Public sites", "5 tasks · 15 runs", {"pb": (15, 15, 101144, 3.1, 20), "cic": (15, 15, 368917, 13.2, 39)}),
    ("Capability gate", "11 tasks · 33 runs", {"pb": (33, 33, 136024, 4.6, 20), "cic": (33, 33, 355687, 13.8, 46)}),
]


def measured(suite, title, tags=None):
    sys.path.insert(0, HERE)
    import run
    recs = run.load(tags, suite)
    out = {}
    for c in ("pb", "cic"):
        rs = [r for r in recs if r["config"] == c]
        if rs:
            n = len(rs)
            out[c] = (sum(r["ok"] for r in rs), n, sum(r["tokens"] for r in rs) / n,
                      sum(r["tool_calls"] for r in rs) / n, sum(r["secs"] for r in rs) / n)
    ntasks = len({r["task"] for r in recs})
    nruns = max(v[1] for v in out.values()) if out else 0  # runs per tool
    return (title, f"{ntasks} tasks · {nruns} runs", out) if len(out) == 2 else None


def icon_tag(x, y, size):
    """assets/icon.png inlined as a data URI (GitHub's image proxy won't load external files inside an SVG)."""
    import base64, io
    path = os.path.join(os.path.dirname(HERE), "assets", "icon.png")
    try:
        from PIL import Image
        im = Image.open(path).convert("RGBA")
        im.thumbnail((size * 2, size * 2), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        data = buf.getvalue()
    except ImportError:
        data = open(path, "rb").read()
    b64 = base64.b64encode(data).decode()
    return (f'<image x="{x}" y="{y}" width="{size}" height="{size}" '
            f'href="data:image/png;base64,{b64}"/>')


def svg(suites):
    W, top, gh = 900, 92, 78
    H = top + gh * len(suites) + 14
    x0, w0 = 200, 330   # tokens panel
    x1, w1 = 610, 150   # calls panel
    tmax = max(v[2] for _, _, d in suites for v in d.values()) * 1.08
    cmax = max(v[3] for _, _, d in suites for v in d.values()) * 1.15
    f = 'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"'
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" {f}>',
         f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="#ffffff" stroke="#e3e6eb"/>',
         icon_tag(28, 22, 44),
         '<text x="84" y="38" font-size="17" font-weight="600" fill="#1d2330">Provenance Browser vs Claude in Chrome'
         '</text>',
         '<text x="84" y="60" font-size="12.5" fill="#6b7280">Same model (Claude Opus 5.5), same tasks, '
         'averages per run. Labels: runs passed.</text>',
         f'<rect x="{W - 290}" y="27" width="12" height="12" rx="2" fill="{PB}"/>',
         f'<text x="{W - 272}" y="38" font-size="12.5" fill="#1d2330">Provenance Browser</text>',
         f'<rect x="{W - 140}" y="27" width="12" height="12" rx="2" fill="{CIC}"/>',
         f'<text x="{W - 122}" y="38" font-size="12.5" fill="#1d2330">Claude in Chrome</text>',
         f'<text x="{x0}" y="{top - 8}" font-size="11.5" font-weight="600" fill="#6b7280" letter-spacing=".04em">'
         'TOKENS PER RUN</text>',
         f'<text x="{x1}" y="{top - 8}" font-size="11.5" font-weight="600" fill="#6b7280" letter-spacing=".04em">'
         'TOOL CALLS PER RUN</text>']
    for i, (name, ntask, d) in enumerate(suites):
        y = top + i * gh
        o.append(f'<line x1="28" y1="{y}" x2="{W - 28}" y2="{y}" stroke="#eef0f3"/>')
        o.append(f'<text x="28" y="{y + 30}" font-size="14" font-weight="600" fill="#1d2330">{name}</text>')
        o.append(f'<text x="28" y="{y + 49}" font-size="12" fill="#6b7280">{ntask}</text>')
        for k, (c, col) in enumerate((("pb", PB), ("cic", CIC))):
            ok, n, tok, calls, _ = d[c]
            by = y + 14 + k * 26
            tw, cw = max(2, w0 * tok / tmax), max(2, w1 * calls / cmax)
            o.append(f'<rect x="{x0}" y="{by}" width="{tw:.1f}" height="20" rx="4" fill="{col}"/>')
            o.append(f'<text x="{x0 + tw + 8:.1f}" y="{by + 14.5}" font-size="12.5" fill="#1d2330">'
                     f'<tspan font-weight="600">{tok / 1000:.0f}k</tspan><tspan fill="#6b7280"> · {ok}/{n}</tspan>'
                     '</text>')
            o.append(f'<rect x="{x1}" y="{by}" width="{cw:.1f}" height="20" rx="4" fill="{col}"/>')
            o.append(f'<text x="{x1 + cw + 8:.1f}" y="{by + 14.5}" font-size="12.5" font-weight="600" '
                     f'fill="#1d2330">{calls:.1f}</text>')
        ratio = d["cic"][2] / d["pb"][2]
        o.append(f'<text x="{W - 28}" y="{y + 44}" font-size="13" font-weight="700" fill="{PB}" '
                 f'text-anchor="end">{ratio:.1f}×</text>')
    o.append(f'<text x="{W - 28}" y="{top - 8}" font-size="11.5" font-weight="600" fill="#6b7280" '
             'letter-spacing=".04em" text-anchor="end">FEWER TOKENS</text>')
    o.append("</svg>")
    return "\n".join(o) + "\n"


def main(argv):
    tags = argv[argv.index("--tag") + 1].split(",") if "--tag" in argv else None
    suites = list(FIXED)
    for row in (measured("hard", "Hard multi-step", tags), measured("image", "Image-heavy")):
        if row:
            suites.append(row)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as fh:
        fh.write(svg(suites))
    print(OUT, [s[0] for s in suites])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
