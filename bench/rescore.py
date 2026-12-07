"""Re-check finished runs of an answer-judged suite (public, webvoyager) with its current checker, from the saved
transcripts, and fix `ok` in bench/results/<suite>_runs.jsonl where the verdict changed. Prints every change.

  python3 bench/rescore.py webvoyager [results_dir ...]

Needs the private run log ($PB_BENCH_TASKS/runs_detail.jsonl, which maps each record to its transcript) and the
transcripts under $TMPDIR/pb_hard_tx."""
import json, os, sys

import run as R


def main(argv):
    suite, dirs = argv[0], argv[1:] or [R.RESULTS]
    ht = R.tasks(suite)
    detail = {}
    for line in open(os.path.join(R.TASK_DIR, "runs_detail.jsonl")):
        d = json.loads(line)
        if d.get("suite") == suite:
            detail[(d["time"], d["tag"], d["config"], d["task"])] = d
    for rd in dirs:
        f = os.path.join(rd, f"{suite}_runs.jsonl")
        if not os.path.exists(f):
            continue
        recs, changed = [json.loads(line) for line in open(f)], 0
        for r in recs:
            d = detail.get((r["time"], r["tag"], r["config"], r["task"]))
            tx = d and os.path.join(R.TX, f"{r['tag']}-{r['config']}-{r['task']}-{d['rid']}.jsonl")
            if not tx or not os.path.exists(tx):
                continue
            parse = R.parse_codex if r["config"] in R.CODEX_CFGS else R.parse_claude
            result = parse(open(tx).read(), r["config"])[3]
            rid, _ = ht.new_run(r["task"])
            ok, why = ht.check(rid, result)
            ok = ok and bool(result)
            if ok != r["ok"]:
                print(f"{rd}: {r['tag']} {r['config']} {r['task']} {r['time']}: {r['ok']} -> {ok} ({why})")
                r["ok"] = ok
                changed += 1
        if changed:
            with open(f, "w") as out:
                out.writelines(json.dumps(r) + "\n" for r in recs)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
