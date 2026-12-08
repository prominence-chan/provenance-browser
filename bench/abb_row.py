"""agent-browser-benchmark rows for every harness, computed the way its README defines the columns, with the probes
that don't apply here left out for every harness (EXCLUDE: k1-print, print-media emulation, and k1-network, request
bodies in the network log).

  python3 bench/abb_row.py [--json]           every row: the five published harnesses + Provenance Browser
  python3 bench/abb_row.py <runs.jsonl>       one results file (any harness), same columns

Columns: probes solid = K1 probes passed in >= 2 of 3 runs; passed = K1+K2+K3 runs; median time (durationMs) and
median input tokens (totalInputTokens) over the non-baseline runs that ran in parallel (their report's `timed`:
concurrency > 1; every Provenance Browser run ran 2 at a time); fixed context = median input tokens of the K0
baseline replies; cost = sum of total_cost_usd over every run. Runs count when status is ok/timeout/error.
Data: results/abb_published_runs.jsonl (their results/main/runs.jsonl at 72e9a71, the fields used here) and
results/abb_runs.jsonl (Provenance Browser)."""
import collections, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXCLUDE = {"k1-print", "k1-network"}
VARIANTS = [("claude-in-chrome", "Claude in Chrome"), ("pw-chrome", "Playwright MCP · Chrome"),
            ("orca-browser", "Orca browser"), ("safari-mcp", "Safari MCP"), ("pw-webkit", "Playwright MCP · WebKit"),
            ("provenance-browser", "Provenance Browser")]


def load(path):
    rows = [json.loads(l) for l in open(path) if l.strip()]
    return [r for r in rows if r.get("status") in ("ok", "timeout", "error") and r["task"] not in EXCLUDE]


def row(rows):
    nb = [r for r in rows if r["tier"] != "k0"]
    timed = [r for r in nb if (r.get("concurrency") or 1) > 1]
    k1 = collections.defaultdict(list)
    for r in rows:
        if r["tier"] == "k1":
            k1[r["task"]].append(bool(r["pass"]))
    return {"solid": sum(sum(v) >= 2 for v in k1.values()), "probes": len(k1),
            "passed": sum(bool(r["pass"]) for r in nb), "runs": len(nb),
            "secs": statistics.median(r["durationMs"] for r in timed) / 1000,
            "tokens": statistics.median(r["totalInputTokens"] for r in timed),
            "fixed": statistics.median(r["totalInputTokens"] for r in rows if r["tier"] == "k0"),
            "cost": sum(r["costUsd"] or 0 for r in rows), "all_runs": len(rows),
            "misses": sorted(f"{r['task']}#{r['rep']}" for r in nb if not r["pass"])}


def rows():
    pub = load(os.path.join(HERE, "results", "abb_published_runs.jsonl"))
    pb = load(os.path.join(HERE, "results", "abb_runs.jsonl"))
    out = []
    for v, label in VARIANTS:
        rs = pb if v == "provenance-browser" else [r for r in pub if r["variant"] == v]
        out.append({"variant": v, "label": label, **row(rs)})
    return out


def fmt(r):
    return (f"| {r['label']} | {r['solid']}/{r['probes']} | {r['passed']}/{r['runs']} | {r['secs']:.0f} s | "
            f"{r['tokens'] / 1000:.0f}k | {r['fixed'] / 1000:.1f}k | ${r['cost']:.1f} |")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] != "--json":
        print(json.dumps(row(load(args[0])), indent=1))
    elif args:
        print(json.dumps(rows(), indent=1))
    else:
        print("| Variant | Probes solid | Passed (all runs) | Median time | Median input tokens | Fixed context | Cost |")
        print("| --- | --- | --- | --- | --- | --- | --- |")
        for r in rows():
            print(fmt(r))
