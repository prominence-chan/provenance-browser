"""Head-to-head benchmark: Provenance Browser vs Claude in Chrome, same model, same tasks.

  python3 bench/run.py run [--suite hard|image] [--configs pb,cic] [--reps N] [--tag T] [task ...]
  python3 bench/run.py table [--suite hard|image] [--tag T,...]   default: the published set (PUBLISHED below)

The task fixtures (pages, prompts, checkers) are kept private so they can't leak into training data or be tuned
against; this file is only the harness. It imports them from $PB_BENCH_TASKS (default
~/Desktop/Development/provenance-bench-private), which must contain hard_tasks.py and image_tasks.py. `table` and
bench/chart.py only need the published results in bench/results/.

pb   claude -p --no-chrome, WebFetch/WebSearch/Agent off, told to browse only with the `provenance-browser` CLI via
     Bash (SKILL.md appended to the prompt, as if the skill were installed). Own headless target, fresh state dir.
cic  claude -p --chrome: default tools plus the Claude in Chrome extension driving the real Chrome.

Configs run in parallel (one claude process each); tasks within a config run one at a time. Tokens = input + cache
creation + cache read + output over every model in the session. Success is judged by the fixture server, never by
the agent's own claim. Published records keep only task name, config, tag, pass/fail and cost figures; the agent's
answer and the checker's verdict go to a log inside the private task dir."""
import glob, json, os, re, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TASK_DIR = os.path.expanduser(os.environ.get("PB_BENCH_TASKS") or "~/Desktop/Development/provenance-bench-private")
RESULTS = os.path.join(HERE, "results")
TX = os.path.join(tempfile.gettempdir(), "pb_hard_tx")
MODEL = os.environ.get("BENCH_MODEL", "claude-opus-5-5")
SUFFIX = " Finish with one line starting 'ANSWER:' that contains the answer."
NOFETCH = "Don't use curl, wget, Python HTTP libraries or any other way to fetch pages outside the browser."
LOG_LOCK = threading.Lock()
KEEP = ("time", "tag", "config", "task", "model", "ok", "tokens", "tok_in", "tok_out", "tool_calls", "tools",
        "violations", "secs", "timed_out", "cost")
# The published numbers, per suite and config: (default tag, {task: tag override}). Hard suite: Provenance Browser
# from "hard-0.3.1d" (this release; "hard-0.3.1" is the build before faster list scrolling, one-call custom dropdowns
# and modal scoping, "hard-0.3.1b"/"c" partial dev runs of it; the 0.3.0 runs are tagged "hard" and "base-0.3.0", a
# same-day rerun of 0.3.0; "hard-0.3.1e" a 5-run rerun of debounce alone on this build, checking whether its extra
# call was a regression: it wasn't, 197k tokens and 7.0 calls, level with 0.3.0's rerun, so it stays out of the
# 3-runs-per-task published set). Claude in Chrome from "hard", except the iframe task, rerun for both tools as
# "hard-iframe2" after a fixture fix. Every row stays in the log.
PUBLISHED = {
    "hard": {"pb": ("hard-0.3.1d", {}), "cic": ("hard", {"iframe": "hard-iframe2"})},
    "image": {"pb": ("image-0.3.1", {}), "cic": ("image-0.3.1", {})},
}


def tasks():
    """The private fixture module (hard_tasks, with image_tasks registered into it)."""
    if not os.path.isfile(os.path.join(TASK_DIR, "hard_tasks.py")):
        sys.exit(f"bench tasks not found in {TASK_DIR}: the task fixtures are private and not part of this repo. "
                 "Point PB_BENCH_TASKS at a directory containing hard_tasks.py and image_tasks.py.")
    sys.path.insert(0, TASK_DIR)
    import importlib
    importlib.import_module("image_tasks")  # registers the image suite into hard_tasks
    return importlib.import_module("hard_tasks")


def runs_file(suite):
    return os.path.join(RESULTS, f"{suite}_runs.jsonl")


def load(tags=None, suite="hard"):
    f = runs_file(suite)
    recs = [json.loads(l) for l in open(f)] if os.path.exists(f) else []
    if tags:
        return [r for r in recs if r["tag"] in tags]
    pub = PUBLISHED[suite]
    return [r for r in recs if r["config"] in pub and r["tag"] == pub[r["config"]][1].get(r["task"], pub[r["config"]][0])]


def skill():
    t = open(os.path.join(ROOT, "src", "provenance_browser", "SKILL.md")).read()
    return t.split("---", 2)[2].strip()


def run_one(ht, suite, config, task, tag):
    rid, run = ht.new_run(task)
    prompt = ht.prompt_for(run)
    work = tempfile.mkdtemp(prefix="pbh_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PROVENANCE_BROWSER_", "BROWSER_PY_"))}
    home = None
    if config == "pb":
        home = tempfile.mkdtemp(prefix="pbh_home_")
        env.update(PROVENANCE_BROWSER_HOME=home, PROVENANCE_BROWSER_EXT_PORT="0", PROVENANCE_BROWSER_TARGET="own",
                   PROVENANCE_BROWSER_IDLE="900")
        full = (prompt + " Browse only with the `provenance-browser` CLI through Bash; you may Read the image and "
                "downloaded files it prints. " + NOFETCH + SUFFIX + "\n\n<skill>\n" + skill() + "\n</skill>")
        cmd = ["claude", "-p", full, "--output-format", "stream-json", "--verbose", "--model", MODEL, "--no-chrome",
               "--disallowedTools", "WebFetch,WebSearch,Agent,Task", "--permission-mode", "bypassPermissions"]
    else:
        full = prompt + " Use the Claude in Chrome browser tools; you may read downloaded files from disk. " + \
            NOFETCH + SUFFIX
        cmd = ["claude", "-p", full, "--output-format", "stream-json", "--verbose", "--model", MODEL, "--chrome",
               "--permission-mode", "bypassPermissions"]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=900,
                           stdin=subprocess.DEVNULL)
        out, timed_out = p.stdout, False
    except subprocess.TimeoutExpired as e:
        out, timed_out = (e.stdout.decode() if isinstance(e.stdout, bytes) else e.stdout or ""), True
    dur = time.time() - t0
    os.makedirs(TX, exist_ok=True)
    with open(os.path.join(TX, f"{tag}-{config}-{task}-{rid}.jsonl"), "w") as f:
        f.write(out)
    calls, names, viol, result, models = 0, {}, 0, "", {}
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "assistant":
            for b in ev.get("message", {}).get("content", []):
                if b.get("type") == "tool_use":
                    calls += 1
                    n = b.get("name", "")
                    names[n] = names.get(n, 0) + 1
                    c = json.dumps(b.get("input", {}))
                    if n == "Bash" and re.search(r"\b(curl|wget|urllib|requests|httpx|http\.client)\b", c):
                        viol += 1
                    elif config == "pb" and n not in ("Bash", "Read", "ToolSearch", "Skill"):
                        viol += 1
        elif ev.get("type") == "result":
            result, models = ev.get("result") or "", ev.get("modelUsage") or {}
    tok_in = sum(m.get("inputTokens", 0) + m.get("cacheReadInputTokens", 0) + m.get("cacheCreationInputTokens", 0)
                 for m in models.values())
    tok_out = sum(m.get("outputTokens", 0) for m in models.values())
    m = re.search(r"ANSWER:.*", result, re.S)
    ans = m.group(0) if m else (result.strip().splitlines() or [""])[-1]
    ok, why = ht.check(rid, result)
    ok = ok and bool(result)
    if home:
        subprocess.run(["provenance-browser", "stop"], env=env, capture_output=True, timeout=60)
        shutil.rmtree(home, ignore_errors=True)
    for f in glob.glob(os.path.expanduser(f"~/Downloads/*-{rid}*.csv")):  # Chrome's downloads from this run only
        os.remove(f)
    shutil.rmtree(work, ignore_errors=True)
    rec = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "tag": tag, "config": config, "task": task, "model": MODEL,
           "ok": ok, "tokens": tok_in + tok_out, "tok_in": tok_in, "tok_out": tok_out, "tool_calls": calls,
           "tools": names, "violations": viol, "secs": round(dur), "timed_out": timed_out,
           "cost": round(sum(m.get("costUSD", 0) for m in models.values()), 4)}
    detail = dict(rec, suite=suite, rid=rid, answer=ans[:200].replace(os.path.expanduser("~"), "~"), why=why[:300])
    with LOG_LOCK:
        os.makedirs(RESULTS, exist_ok=True)
        with open(runs_file(suite), "a") as f:
            f.write(json.dumps({k: rec[k] for k in KEEP}) + "\n")
        with open(os.path.join(TASK_DIR, "runs_detail.jsonl"), "a") as f:  # private: answers and verdicts
            f.write(json.dumps(detail) + "\n")
        print(f"{config:3} {task:8} ok={ok!s:5} tok={rec['tokens']:>9,} calls={calls:>3} secs={rec['secs']:>4} "
              f"viol={viol} | {ans[:80]!r} | {why[:120]}", flush=True)
    return rec


def table(tags, suite):
    recs = load(tags, suite)
    cfgs = [c for c in ("pb", "cic") if any(r["config"] == c for r in recs)]
    print("| task | " + " | ".join(f"{c} pass | {c} tokens | {c} calls | {c} secs" for c in cfgs) + " |")
    print("|---|" + "---|" * (4 * len(cfgs)))
    for task in list(dict.fromkeys(r["task"] for r in recs)) + ["**all**"]:
        cells = []
        for c in cfgs:
            rs = [r for r in recs if r["config"] == c and (task == "**all**" or r["task"] == task)]
            if not rs:
                cells.append("- | - | - | -")
                continue
            n = len(rs)
            cells.append(f"{sum(r['ok'] for r in rs)}/{n} | {sum(r['tokens'] for r in rs) / n:,.0f} | "
                         f"{sum(r['tool_calls'] for r in rs) / n:.1f} | {sum(r['secs'] for r in rs) / n:.0f}")
        print(f"| {task} | " + " | ".join(cells) + " |")


def main(argv):
    if not argv or argv[0] not in ("run", "table"):
        print(__doc__)
        return 1
    opts, pos, i = {}, [], 1
    while i < len(argv):
        if argv[i].startswith("--"):
            opts[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            pos.append(argv[i])
            i += 1
    suite = opts.get("suite", "hard")
    if suite not in PUBLISHED:
        sys.exit(f"unknown suite {suite!r}: one of {', '.join(PUBLISHED)}")
    if argv[0] == "table":
        table([t for t in opts.get("tag", "").split(",") if t], suite)
        return 0
    ht = tasks()
    ht.serve()
    todo, reps, tag = pos or list(ht.SUITES[suite]), int(opts.get("reps", 1)), opts.get("tag", "dev")

    def worker(cfg):
        for _ in range(reps):
            for t in todo:
                run_one(ht, suite, cfg, t, tag)

    ths = [threading.Thread(target=worker, args=(c,)) for c in opts.get("configs", "pb,cic").split(",")]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
