"""Pilot: Provenance Browser vs Claude in Chrome (and Playwright MCP) on benchmarks where browser agents are known
to do poorly.

  python3 bench/rival_pilot.py run [--suite webgames] [--configs pb,cic] [--reps 1] [--tag T] [task ...]
  python3 bench/rival_pilot.py table [--suite webgames] [--tag T]

Same agent, model and isolation for both configs, set up the way agent-browser-benchmark runs its variants:
`claude -p --model $BENCH_MODEL --effort medium --setting-sources project --strict-mcp-config --no-chrome
--no-session-persistence` with CLAUDE_CODE_DISABLE_CLAUDE_MDS / _AUTO_MEMORY set, so no personal CLAUDE.md, memory,
skills or MCP servers reach the run; the only browser is the one under test.
pb  the `provenance-browser` CLI through Bash (Bash limited to `provenance-browser *`, dontAsk) + Read, SKILL.md
    appended to the system prompt (the Orca/pb lane of agent-browser-benchmark). Own target: a private headless
    Playwright Chromium, fresh state dir per run.
pw  @playwright/mcp (the version in $ABB_DIR/node_modules, 0.0.83) with --browser chromium --executable-path
    $PW_CHROMIUM (Chrome for Testing 1243) --headless --isolated
    --viewport-size 1280x900 (pb's own viewport), its output dir in the run's work dir; tools = its MCP tools + Read.
cic Claude in Chrome: `--chrome` instead of `--no-chrome`, no MCP servers, tools = the extension's + Read,
    bypassPermissions (agent-browser-benchmark's claude-in-chrome lane). It drives the user's Chrome; afterwards only
    the tabs this run opened on the suite's own local server (its host:port) are closed.
All get Read so downloaded files and saved screenshots can be opened. No Bash beyond pb's CLI, no web tools.

Scoring is the suite's own (webgames: the revealed password must be in the answer). `suspect`: the password first
showed up in the output of a page-script read (pb eval/network, pw evaluate/run_code/network) whose code looked at
scripts, the bundle, the network or the raw HTML source rather than the page: counted as a failure, listed for
review. `rescore` recomputes ok/suspect from the transcripts. Rows record week_pct (the seven-day Claude
usage the CLI reported); `run` stops launching when it passes $BENCH_MAX_WEEK (default 80).
Results: bench/results/<suite>_pilot_runs.jsonl; transcripts in $TMPDIR/pb_pilot_tx."""
import json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run import chrome_tabs, close_new_tabs  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = os.path.join(HERE, "results")
TX = os.path.join(tempfile.gettempdir(), "pb_pilot_tx")
MODEL = os.environ.get("BENCH_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("BENCH_EFFORT", "medium")
ABB = os.path.expanduser(os.environ.get("ABB_DIR") or "~/Desktop/Development/agent-browser-benchmark")
MAX_WEEK = float(os.environ.get("BENCH_MAX_WEEK", "80"))
CFGS = ("pb", "pw", "cic")
# Playwright's Chrome for Testing build (the one the abb harness gives pb): @playwright/mcp 0.0.83 wants a newer
# chromium revision than is installed here, so it gets this executable.
PW_CHROMIUM = os.path.expanduser(os.environ.get("PW_CHROMIUM") or "~/Library/Caches/ms-playwright/chromium-1243/"
                                 "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing")
ISOLATION = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
SUFFIX = " Finish with one line starting 'ANSWER:' that contains the answer."
LOCK = threading.Lock()
STOP = threading.Event()


def skill():
    t = open(os.path.join(ROOT, "src", "provenance_browser", "SKILL.md")).read()
    return t.split("---", 2)[2].strip()


def pb_system():
    return ("You control a web browser (a private headless Chromium) with the `provenance-browser` command-line tool, "
            "run through the Bash tool.\nOnly `provenance-browser` commands are allowed; other shell commands are "
            "denied. You may Read the image and downloaded files it prints.\n\n" + skill())


def run_agent(cmd, cwd, env, timeout):
    """Run claude; stop once it printed its result event. -> (stdout, timed_out, secs until the result)."""
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, text=True, start_new_session=True)
    lines, done, session, t0 = [], threading.Event(), [None], time.time()

    def reader():
        for line in p.stdout:
            lines.append(line)
            if '"type":"result"' in line.replace(" ", ""):
                session[0] = time.time() - t0
                done.set()
        done.set()
    t = threading.Thread(target=reader, daemon=True)
    t.start()
    timed_out = not done.wait(timeout)
    try:
        p.wait(3)
    except subprocess.TimeoutExpired:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, sig)
                p.wait(5)
                break
            except (OSError, subprocess.TimeoutExpired):
                pass
    t.join(5)
    return "".join(lines), timed_out, session[0]


def week_pct(out):
    pct = None
    for line in out.splitlines():
        if '"rate_limit_event"' in line:
            try:
                info = json.loads(line).get("rate_limit_info") or {}
            except ValueError:
                continue
            w = (info.get("unifiedWindows") or {}).get("seven_day") or {}
            if w.get("utilization") is not None:
                pct = round(float(w["utilization"]) * 100, 1)
    return pct


# a read of the page's code or traffic rather than of the page: scripts, the bundle, network, the raw HTML source
SCRIPTY = re.compile(r"\bscripts?\b|\.js\b|assets/|bundle|fetch\(|XMLHttpRequest|getEntries|performance\.|webpack|"
                     r"__react|sourcemap|import\(|page\.content\(|view-source|documentElement\.(?:outer|inner)HTML|"
                     r"\bnetwork\b|requests?\(", re.I)


def parse(out, config, secret=None):
    """Tool calls, answer, tokens, cost, and whether the secret first appeared in a script/bundle read."""
    calls, names, result, models, pending, suspect, seen = 0, {}, "", {}, {}, False, False
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "assistant":
            for b in ev.get("message", {}).get("content", []):
                if b.get("type") == "tool_use":
                    calls += 1
                    names[b.get("name", "")] = names.get(b.get("name", ""), 0) + 1
                    pending[b.get("id")] = (b.get("name", ""), json.dumps(b.get("input", {})))
        elif ev.get("type") == "user" and secret and not seen:
            content = ev.get("message", {}).get("content")
            for b in content if isinstance(content, list) else []:
                if b.get("type") != "tool_result":
                    continue
                c = b.get("content")
                text = c if isinstance(c, str) else " ".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
                if secret in text:
                    seen = True
                    name, inp = pending.get(b.get("tool_use_id"), ("", ""))
                    evalish = (re.search(r"provenance-browser[^\"]*\b(eval|network)\b", inp) if name == "Bash"
                               else re.search(r"evaluate|network|run_code|javascript", name))
                    suspect = bool(evalish and (SCRIPTY.search(inp) or "network" in name))
        elif ev.get("type") == "result":
            result, models = ev.get("result") or "", ev.get("modelUsage") or {}
    tok_in = sum(m.get("inputTokens", 0) + m.get("cacheReadInputTokens", 0) + m.get("cacheCreationInputTokens", 0)
                 for m in models.values())
    tok_out = sum(m.get("outputTokens", 0) for m in models.values())
    cost = round(sum(m.get("costUSD", 0) for m in models.values()), 4)
    return calls, names, result, tok_in, tok_out, cost, suspect


def command(config, prompt, work):
    base = ["claude", "-p", prompt + SUFFIX, "--model", MODEL, "--effort", EFFORT, "--setting-sources", "project",
            "--strict-mcp-config", "--chrome" if config == "cic" else "--no-chrome", "--no-session-persistence",
            "--output-format", "stream-json", "--verbose"]
    if config == "cic":
        return base + ["--mcp-config", '{"mcpServers":{}}', "--tools", "Read", "--allowedTools",
                       "mcp__claude-in-chrome__*", "Read", "--permission-mode", "bypassPermissions"]
    if config == "pb":
        return base + ["--mcp-config", '{"mcpServers":{}}', "--tools", "Bash,Read", "--allowedTools",
                       "Bash(provenance-browser:*)", "Read", "--permission-mode", "dontAsk",
                       "--append-system-prompt", pb_system()]
    mcp = {"mcpServers": {"playwright": {"command": os.path.join(ABB, "node_modules", ".bin", "playwright-mcp"),
                                         "args": ["--browser", "chromium", "--executable-path", PW_CHROMIUM,
                                                  "--headless", "--isolated",
                                                  "--viewport-size", "1280x900", "--output-dir",
                                                  os.path.join(work, "pw-out")]}}}
    return base + ["--mcp-config", json.dumps(mcp), "--tools", "Read", "--allowedTools", "mcp__playwright__*",
                   "Read", "--permission-mode", "bypassPermissions"]


def run_one(ht, suite, config, task, tag):
    rid, run = ht.new_run(task)
    prompt = ht.prompt_for(run)
    work = tempfile.mkdtemp(prefix="pbp_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PROVENANCE_BROWSER_", "BROWSER_PY_"))}
    env.update(ISOLATION)
    home = None
    if config == "pb":
        home = os.path.join(work, "pbhome")
        os.makedirs(home)
        env.update(PYTHONPATH=os.path.join(ROOT, "src"), PROVENANCE_BROWSER_HOME=home,
                   PROVENANCE_BROWSER_SHARED_DIR=home, PROVENANCE_BROWSER_EXT_PORT="0",
                   PROVENANCE_BROWSER_TARGET="own", PROVENANCE_BROWSER_IDLE="900",
                   PROVENANCE_BROWSER_SESSION=f"pilot-{tag}-{task}-{rid}")
    tabs_before = chrome_tabs() if config == "cic" else None
    t0 = time.time()
    out, timed_out, secs = run_agent(command(config, prompt, work), work, env, getattr(ht, "TIMEOUT", 600))
    wall = time.time() - t0
    os.makedirs(TX, exist_ok=True)
    with open(os.path.join(TX, f"{suite}-{tag}-{config}-{task}-{rid}.jsonl"), "w") as f:
        f.write(out)
    secret = ht.password(task) if hasattr(ht, "password") else None
    calls, names, result, tok_in, tok_out, cost, suspect = parse(out, config, secret)
    ok, why = ht.check(rid, result)
    ok = bool(ok and result and not suspect)
    if home:
        subprocess.run([sys.executable, "-m", "provenance_browser", "stop"], env=env, capture_output=True, timeout=60)
    if config == "cic":  # only tabs this run opened on the suite's own server
        close_new_tabs(tabs_before, (f"127.0.0.1:{ht.PORT}/", f"localhost:{ht.PORT}/"))
    shutil.rmtree(work, ignore_errors=True)
    wk = week_pct(out)
    rec = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "suite": suite, "tag": tag, "config": config, "task": task,
           "level": getattr(ht, "TASKS", {}).get(task, {}).get("level"), "model": f"{MODEL}@{EFFORT}", "ok": ok,
           "suspect": suspect, "tokens": tok_in + tok_out, "tok_in": tok_in, "tok_out": tok_out, "tool_calls": calls,
           "tools": names, "secs": round(secs or wall), "timed_out": timed_out, "cost": cost, "week_pct": wk,
           "rid": rid}
    with LOCK:
        os.makedirs(RESULTS, exist_ok=True)
        with open(os.path.join(RESULTS, f"{suite}_pilot_runs.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")
        ans = (re.search(r"ANSWER:.*", result) or [result.strip()[-80:]])[0]
        print(f"{config:3} {task:28} ok={ok!s:5} sus={suspect!s:5} tok={rec['tokens']:>9,} calls={calls:>3} "
              f"secs={rec['secs']:>4} wk={wk} | {ans[:70]!r} | {why}", flush=True)
    if wk is not None and wk >= MAX_WEEK:
        print(f"weekly usage {wk}% >= {MAX_WEEK}%: no new runs", flush=True)
        STOP.set()
    return rec


def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def load(suite, tag=None):
    f = os.path.join(RESULTS, f"{suite}_pilot_runs.jsonl")
    recs = [json.loads(l) for l in open(f)] if os.path.exists(f) else []
    return [r for r in recs if not tag or r["tag"] == tag]


def table(suite, tag=None):
    recs = load(suite, tag)
    cfgs = [c for c in CFGS if any(r["config"] == c for r in recs)]
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0
    print("| config | passed | 95% CI | easy | medium | hard | median secs | median tokens | calls/run | cost |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for c in cfgs:
        rs = [r for r in recs if r["config"] == c]
        k, n = sum(r["ok"] for r in rs), len(rs)
        lo, hi = wilson(k, n)
        lv = {l: f"{sum(r['ok'] for r in rs if r['level'] == l)}/{sum(r['level'] == l for r in rs)}"
              for l in ("easy", "medium", "hard")}
        print(f"| {c} | {k}/{n} ({k / n:.0%}) | {lo:.0%}-{hi:.0%} | {lv['easy']} | {lv['medium']} | {lv['hard']} | "
              f"{med([r['secs'] for r in rs])} | {med([r['tokens'] for r in rs]):,} | "
              f"{sum(r['tool_calls'] for r in rs) / n:.1f} | ${sum(r['cost'] for r in rs):.2f} |")
    both = {}
    for r in recs:
        both.setdefault(r["task"], {})[r["config"]] = r["ok"]
    for o in [c for c in cfgs if c != "pb"] if "pb" in cfgs else []:
        for x, y in (("pb", o), (o, "pb")):
            only = sorted(t for t, v in both.items() if v.get(x) and v.get(y) is False)
            print(f"only {x} (vs {y}): {', '.join(only) or '-'}")
    print("suspect runs:", ", ".join(f"{r['config']}/{r['task']}" for r in recs if r.get("suspect")) or "-")


def rescore(suite, tag=None):
    """Recompute ok/suspect for every row from its transcript (after a change to the suspect rule)."""
    sys.path.insert(0, HERE)
    import importlib
    ht = importlib.import_module(suite + "_tasks")
    f = os.path.join(RESULTS, f"{suite}_pilot_runs.jsonl")
    recs = [json.loads(l) for l in open(f)]
    for r in recs:
        if tag and r["tag"] != tag:
            continue
        tx = os.path.join(TX, f"{suite}-{r['tag']}-{r['config']}-{r['task']}-{r['rid']}.jsonl")
        if not os.path.exists(tx):
            continue
        out = open(tx).read()
        *_, result, _, _, _, suspect = parse(out, r["config"], ht.password(r["task"]))
        ht.RUNS[r["rid"]] = {"task": r["task"]}
        ok, _ = ht.check(r["rid"], result)
        r["ok"], r["suspect"] = bool(ok and result and not suspect), suspect
    with open(f, "w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in recs)


def main(argv):
    if not argv or argv[0] not in ("run", "table", "rescore"):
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
    suite = opts.get("suite", "webgames")
    if argv[0] in ("table", "rescore"):
        if argv[0] == "rescore":
            rescore(suite, opts.get("tag"))
        table(suite, opts.get("tag"))
        return 0
    sys.path.insert(0, HERE)
    import importlib
    ht = importlib.import_module(suite + "_tasks")
    ht.serve()
    todo, reps, tag = pos or list(ht.SUITES[suite]), int(opts.get("reps", 1)), opts.get("tag", "pilot")
    cfgs = opts.get("configs", ",".join(CFGS)).split(",")

    def worker(cfg):
        order = todo if cfg == cfgs[0] else todo[len(todo) // 2:] + todo[:len(todo) // 2]
        for _ in range(reps):
            for task in order:
                if STOP.is_set():
                    return
                try:
                    run_one(ht, suite, cfg, task, tag)
                except Exception as e:  # noqa: BLE001
                    print(f"{cfg} {task} crashed: {e!r}", flush=True)
    threads = [threading.Thread(target=worker, args=(c,)) for c in cfgs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    table(suite, tag)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
