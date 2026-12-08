"""The agent-browser-benchmark README row for one results dir (runs.jsonl), with its column definitions: probes
solid = K1 probes passed in >= 2 of 3 runs; passed = K1+K2+K3 runs; median time (durationMs) and median input tokens
(totalInputTokens) over the non-baseline runs; fixed context = median input tokens of the K0 baseline replies;
cost = sum of total_cost_usd over every run.   python3 bench/abb_row.py <runs.jsonl>"""
import collections, json, statistics, sys


def row(path):
    rows = [json.loads(l) for l in open(path)]
    nb = [r for r in rows if r["tier"] != "k0"]
    k1 = collections.defaultdict(list)
    for r in rows:
        if r["tier"] == "k1":
            k1[r["task"]].append(bool(r["pass"]))
    solid = sum(sum(v) >= 2 for v in k1.values())
    return {"solid": f"{solid}/{len(k1)}", "passed": f"{sum(bool(r['pass']) for r in nb)}/{len(nb)}",
            "time": f"{statistics.median(r['durationMs'] for r in nb) / 1000:.0f} s",
            "tokens": f"{statistics.median(r['totalInputTokens'] for r in nb) / 1000:.0f}k",
            "fixed": f"{statistics.median(r['totalInputTokens'] for r in rows if r['tier'] == 'k0') / 1000:.1f}k",
            "cost": f"${sum(r['costUsd'] or 0 for r in rows):.1f}", "runs": len(rows),
            "misses": sorted(f"{r['task']}#{r['rep']}" for r in nb if not r["pass"]),
            "week_pct": max((r.get("rateLimit") or {}).get("unifiedWindows", {}).get("seven_day", {})
                            .get("utilization", 0) for r in rows)}


if __name__ == "__main__":
    print(json.dumps(row(sys.argv[1]), indent=1))
