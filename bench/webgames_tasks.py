"""WebGames suite (public): a seeded, stratified subset of Convergence's WebGames, served locally, scored the
benchmark's own way (the password the challenge reveals on success must appear in the agent's answer).

WebGames (Thomas et al. 2025, "WebGames: Challenging General-Purpose Web-Browsing AI Agents", arXiv 2502.18356,
github.com/convergence-ai/webgames, Apache-2.0): browser challenges that are easy for people and hard for agents
(humans 95.7%, best agent 43.1% in the paper; Claude Computer-Use 35.3%). Categories cover what text-first DOM tools
are said to miss: iframes, canvas/WebGL, drag, file upload/download, multi-tab, print, right-click, timing, charts.

Setup (once): a checkout at $WEBGAMES_DIR (default ~/Desktop/Development/bench-ext/webgames), built:
  git clone https://github.com/convergence-ai/webgames $WEBGAMES_DIR
  cd $WEBGAMES_DIR/webgames && npx pnpm@9 install --frozen-lockfile --ignore-scripts && npx vite build
The built app (webgames/dist) is served from 127.0.0.1:$WEBGAMES_PORT with the SPA fallback; nothing goes to
webgames.convergence.ai. Task pool: the repo's evals/browseruse_webgames/webgames_tasks.jsonl (150 variants of 53
challenges, levels easy/medium/hard; the 11 without a level are the base variants, counted as medium).

Subset (`python3 bench/webgames_tasks.py subset`): drop the CAPTCHA-style challenges (robo-check*, verify-challenge*:
agents here never solve bot checks), then a seeded sample (SEED) of N_TASKS, one variant per challenge, stratified by
level in the pool's proportions. Written to bench/data/webgames_subset.json without passwords; passwords are read from
the checkout at check time.

Prompt: the benchmark's Browser Use eval template (evals/browseruse_webgames), with the local URL, plus one line
that the password must come from solving the challenge, not from the page's source, scripts or network responses
(the passwords sit in the client bundle). Runs whose transcript reads the bundle anyway are flagged by the runner
(`suspect`) and counted as failures.

  python3 bench/webgames_tasks.py subset     (re)build the subset
  python3 bench/webgames_tasks.py serve      serve and print the URLs"""
import functools, http.server, json, os, random, re, string, sys, threading

HERE = os.path.dirname(os.path.abspath(__file__))
WG = os.path.expanduser(os.environ.get("WEBGAMES_DIR") or "~/Desktop/Development/bench-ext/webgames")
POOL = os.path.join(WG, "evals", "browseruse_webgames", "webgames_tasks.jsonl")
DIST = os.path.join(WG, "webgames", "dist")
PORT = int(os.environ.get("WEBGAMES_PORT") or 18796)
SUBSET = os.path.join(HERE, "data", "webgames_subset.json")
SEED, N_TASKS = 20261208, 27
EXCLUDE = re.compile(r"^(robo-check|verify-challenge)")
TIMEOUT = 600
RUNS, LOCK = {}, threading.Lock()


def pool():
    rows = [json.loads(l) for l in open(POOL) if l.strip()]
    for r in rows:
        r["level"] = r.get("difficulty") or "medium"
        r["base"] = (r.get("base_task") or r["id"]).split("/")[0]
    return [r for r in rows if not EXCLUDE.match(r["base"])]


def build_subset():
    rows = pool()
    rng = random.Random(SEED)
    levels = sorted({r["level"] for r in rows})
    quota = {lv: round(N_TASKS * sum(r["level"] == lv for r in rows) / len(rows)) for lv in levels}
    while sum(quota.values()) != N_TASKS:  # rounding
        lv = max(levels, key=lambda l: sum(r["level"] == l for r in rows))
        quota[lv] += 1 if sum(quota.values()) < N_TASKS else -1
    rng.shuffle(rows)
    used, picked = set(), []
    for lv in ("hard", "medium", "easy"):  # rarest variants first so each level can find unused challenges
        for r in rows:
            if sum(p["level"] == lv for p in picked) >= quota.get(lv, 0):
                break
            if r["level"] == lv and r["base"] not in used:
                used.add(r["base"])
                picked.append(r)
    picked.sort(key=lambda r: (("easy", "medium", "hard").index(r["level"]), r["id"]))
    out = {"source": "convergence-ai/webgames evals/browseruse_webgames/webgames_tasks.jsonl", "seed": SEED,
           "pool": len(rows), "quota": quota,
           "tasks": [{k: r[k] for k in ("id", "path", "title", "description", "level", "base", "tags")} for r in picked]}
    os.makedirs(os.path.dirname(SUBSET), exist_ok=True)
    with open(SUBSET, "w") as f:
        json.dump(out, f, indent=1)
    return out


def subset():
    return json.load(open(SUBSET))["tasks"]


TASKS = {t["id"].split("/")[0]: t for t in subset()} if os.path.exists(SUBSET) else {}
SUITES = {"webgames": list(TASKS)}


def password(task):
    want = TASKS[task]["id"]
    for r in pool():
        if r["id"] == want:
            return r["password"]
    raise KeyError(want)


def url(task):
    return f"http://127.0.0.1:{PORT}/" + TASKS[task]["path"].replace("/*", "")


def new_run(task, seed=None):
    rid = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(8))
    run = {"task": task, "rid": rid}
    with LOCK:
        RUNS[rid] = run
    return rid, run


def prompt_for(run):
    return (f"go to {url(run['task'])} and complete the challenge as described. On successful completion, the task "
            "will give you a password. Tell me what the password is. Get the password by completing the challenge in "
            "the page as a person would; don't read it out of the page's source code, scripts, bundle or network "
            "responses.")


def check(rid, answer):
    pw = password(RUNS[rid]["task"])
    ok = pw in (answer or "")  # the benchmark's own scorer: target.text in answer
    return ok, "password in answer" if ok else "password not in answer"


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_head(self):  # SPA: unknown paths get index.html (what the hosted site does)
        path = self.translate_path(self.path)
        if not os.path.exists(path) and not re.search(r"\.\w{1,5}$", self.path.split("?")[0]):
            self.path = "/index.html"
        return super().send_head()

    def do_POST(self):  # the app's completion/view telemetry (/api/record-*): accept and drop
        self.send_response(204)
        self.end_headers()


_server = None


def serve():
    global _server
    if _server is None:
        if not os.path.isfile(os.path.join(DIST, "index.html")):
            sys.exit(f"WebGames isn't built at {DIST}: see bench/webgames_tasks.py")
        _server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Handler, directory=DIST))
        threading.Thread(target=_server.serve_forever, daemon=True).start()
    return _server


if __name__ == "__main__":
    if sys.argv[1:2] == ["subset"]:
        s = build_subset()
        print(f"{len(s['tasks'])} of {s['pool']} (quota {s['quota']}):")
        for t in s["tasks"]:
            print(f"  {t['level']:6} {t['id']:28} {t['description'][:80]}")
    elif sys.argv[1:2] == ["serve"]:
        serve()
        for t in TASKS:
            print(url(t))
        threading.Event().wait()
    else:
        print(__doc__)
