"""Render .github/assets/benchmarks.svg: tokens and tool calls per run, Provenance Browser against each agent's own
Chrome tool. Two pairs per suite, each on one model: Claude Code (Claude Opus 5.5) with Provenance Browser vs Claude in
Chrome, and Codex CLI (GPT-6.2-Sol, medium) with Provenance Browser vs Codex in Chrome.

  python3 bench/chart.py [--tag T,...] [--png out.png]   default: the published set (bench/run.py PUBLISHED)

The Claude pair's public-site and capability-gate rows are fixed numbers from earlier runs (see README); everything
else is read from bench/results/<suite>_runs.jsonl. --tag filters the measured rows; --png also renders a PNG
(QuickLook) to look at."""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), ".github", "assets", "benchmarks.svg")            # banner
OUT_FULL = os.path.join(os.path.dirname(HERE), ".github", "assets", "benchmarks-full.svg")  # every suite
PB, CIC, PBX, CXC = "#f07a1a", "#8a94a6", "#b8500a", "#3f4a5c"
PAIRS = (("Claude Opus 5.5", "pb", "cic"), ("GPT-6.2-Sol", "pbx", "cxc"))  # (model, Provenance Browser, rival)
COLORS = {"pb": PB, "cic": CIC, "pbx": PBX, "cxc": CXC}
SUITES = (("public", "Public sites"), ("gate", "Capability gate"), ("hard", "Hard multi-step"),
          ("image", "Image-heavy"))

FIXED = {  # suite: {cfg: (passed, runs, avg tokens, avg calls, avg secs)}
    "public": {"pb": (15, 15, 101144, 3.1, 20), "cic": (15, 15, 368917, 13.2, 39)},
    "gate": {"pb": (33, 33, 136024, 4.6, 20), "cic": (33, 33, 355687, 13.8, 46)},
}


def measured(suite, tags=None):
    sys.path.insert(0, HERE)
    import run
    recs = run.load(tags, suite)
    out = dict(FIXED.get(suite, {}))
    for c in COLORS:
        rs = [r for r in recs if r["config"] == c]
        if rs and c not in out:
            n = len(rs)
            out[c] = (sum(r["ok"] for r in rs), n, sum(r["tokens"] for r in rs) / n,
                      sum(r["tool_calls"] for r in rs) / n, sum(r["secs"] for r in rs) / n)
    return out


def icon_tag(x, y, size):
    """.github/assets/icon.png inlined as a data URI (GitHub's image proxy won't load external files inside an SVG)."""
    import base64, io
    path = os.path.join(os.path.dirname(HERE), ".github", "assets", "icon.png")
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
    """suites: [(title, "N tasks", {cfg: stats})], each pair drawn only when both of its configs have numbers."""
    W, top, bar, step, gap = 900, 128, 18, 22, 12
    rows = [(t, n, d, [p for p in PAIRS if p[1] in d and p[2] in d]) for t, n, d in suites]
    hs = [24 + len(ps) * 2 * step + (len(ps) - 1) * gap for *_, ps in rows]
    H = top + sum(hs) + 16
    x0, w0 = 200, 300   # tokens panel
    x1, w1 = 590, 120   # calls panel
    vals = [d[c] for _, _, d, ps in rows for p in ps for c in p[1:]]
    tmax = max(v[2] for v in vals) * 1.1
    cmax = max(v[3] for v in vals) * 1.2
    f = 'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"'
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" {f}>',
         f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="#ffffff" stroke="#e3e6eb"/>',
         icon_tag(28, 22, 44),
         '<text x="84" y="38" font-size="17" font-weight="600" fill="#1d2330">Provenance Browser vs Claude in Chrome '
         'and Codex in Chrome</text>',
         '<text x="84" y="60" font-size="12.5" fill="#6b7280">Each pair runs one model on the same tasks (Claude Code, '
         'Codex CLI at medium reasoning). Per-run averages; labels: runs passed.</text>']
    lx = 84
    for model, a, b in PAIRS:
        o.append(f'<text x="{lx}" y="{94}" font-size="12.5" font-weight="600" fill="#1d2330">{model}:</text>')
        lx += 8 + len(model) * 7.4
        for c, name in ((a, "Provenance Browser"), (b, "Claude in Chrome" if b == "cic" else "Codex in Chrome")):
            o.append(f'<rect x="{lx:.0f}" y="83" width="12" height="12" rx="2" fill="{COLORS[c]}"/>')
            o.append(f'<text x="{lx + 18:.0f}" y="94" font-size="12.5" fill="#1d2330">{name}</text>')
            lx += 18 + len(name) * 6.9 + 12
        lx += 22
    o += [f'<text x="{x0}" y="{top - 8}" font-size="11.5" font-weight="600" fill="#6b7280" letter-spacing=".04em">'
          'TOKENS PER RUN</text>',
          f'<text x="{x1}" y="{top - 8}" font-size="11.5" font-weight="600" fill="#6b7280" letter-spacing=".04em">'
          'TOOL CALLS PER RUN</text>',
          f'<text x="{W - 28}" y="{top - 8}" font-size="11.5" font-weight="600" fill="#6b7280" '
          'letter-spacing=".04em" text-anchor="end">FEWER TOKENS</text>']
    y = top
    for (name, ntask, d, ps), h in zip(rows, hs):
        o.append(f'<line x1="28" y1="{y}" x2="{W - 28}" y2="{y}" stroke="#eef0f3"/>')
        o.append(f'<text x="28" y="{y + 32}" font-size="14" font-weight="600" fill="#1d2330">{name}</text>')
        o.append(f'<text x="28" y="{y + 51}" font-size="12" fill="#6b7280">{ntask}</text>')
        by = y + 12
        for model, a, b in ps:
            for c in (a, b):
                ok, n, tok, calls, _ = d[c]
                tw, cw = max(2, w0 * tok / tmax), max(2, w1 * calls / cmax)
                o.append(f'<rect x="{x0}" y="{by}" width="{tw:.1f}" height="{bar}" rx="4" fill="{COLORS[c]}"/>')
                o.append(f'<text x="{x0 + tw + 8:.1f}" y="{by + 13.5}" font-size="12.5" fill="#1d2330">'
                         f'<tspan font-weight="600">{tok / 1000:.0f}k</tspan><tspan fill="#6b7280"> · {ok}/{n}'
                         '</tspan></text>')
                o.append(f'<rect x="{x1}" y="{by}" width="{cw:.1f}" height="{bar}" rx="4" fill="{COLORS[c]}"/>')
                o.append(f'<text x="{x1 + cw + 8:.1f}" y="{by + 13.5}" font-size="12.5" font-weight="600" '
                         f'fill="#1d2330">{calls:.1f}</text>')
                by += step
            ratio = d[b][2] / d[a][2]
            mid = by - step + 2
            o.append(f'<text x="{W - 28}" y="{mid}" font-size="13" font-weight="700" fill="{COLORS[a]}" '
                     f'text-anchor="end">{ratio:.1f}×<tspan font-size="11" font-weight="400" fill="#6b7280" dx="0">'
                     '</tspan></text>')
            o.append(f'<text x="{W - 28}" y="{mid + 14}" font-size="10.5" fill="#6b7280" text-anchor="end">'
                     f'{model}</text>')
            by += gap
        y += h
    o.append("</svg>")
    return "\n".join(o) + "\n"


def merge(ds):
    """Pool suites into one row: run-weighted averages per config (only configs present in every suite)."""
    out = {}
    for c in COLORS:
        parts = [d[c] for d in ds if c in d]
        if len(parts) != len(ds):
            continue
        n = sum(v[1] for v in parts)
        out[c] = (sum(v[0] for v in parts), n, *(sum(v[i] * v[1] for v in parts) / n for i in (2, 3, 4)))
    return out


def row(title, d):
    ps = [p for p in PAIRS if p[1] in d and p[2] in d]
    return (title, f"{max(d[c][1] for p in ps for c in p[1:])} tasks", d) if ps else None


def write(path, suites, png=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(svg(suites))
    print(path, [s[0] for s in suites])
    if png:
        d = os.path.dirname(os.path.abspath(png))
        subprocess.run(["qlmanage", "-t", "-s", "1800", "-o", d, path], capture_output=True, timeout=60)
        os.replace(os.path.join(d, os.path.basename(path) + ".png"), png)
        print(png)


def main(argv):
    tags = argv[argv.index("--tag") + 1].split(",") if "--tag" in argv else None
    png = argv[argv.index("--png") + 1] if "--png" in argv else None
    data = {key: measured(key, tags) for key, _ in SUITES}
    full = [r for r in (row(title, data[key]) for key, title in SUITES) if r]
    # banner: public sites + capability gate pooled as "Regular gate", then the hard suite
    banner = [r for r in (row("Regular gate", merge([data["public"], data["gate"]])),
                          row("Hard multi-step", data["hard"])) if r]
    write(OUT, banner, png)
    write(OUT_FULL, full, png and png.replace(".png", "-full.png"))

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
