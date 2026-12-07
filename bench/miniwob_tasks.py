"""MiniWoB++ suite (public, reproducible): a hard-widget subset of MiniWoB++ served locally, scored by the task's own
JavaScript reward.

Same interface as the private fixture modules (new_run / prompt_for / check / serve / SUITES), but public: MiniWoB++
is MIT-licensed and the tasks are already public. Needs a checkout of Farama-Foundation/miniwob-plusplus at
$MINIWOB_DIR (default ~/.cache/provenance-bench/miniwob-plusplus; results were measured at commit d7bbc17):

  git clone https://github.com/Farama-Foundation/miniwob-plusplus ~/.cache/provenance-bench/miniwob-plusplus

How a run works (close to BrowserGym's MiniWoB setup): the page is served from 127.0.0.1 with a small script
injected after core.js that seeds Math.random (seed = rep index per config, so every tool sees the same three
problems per task), starts the episode on load (no START cover), lifts the 10 s episode limit to 20 min, and on the
task's own core.endEpisode(reward) posts the raw reward to this server once. The episode doesn't restart after
that. The agent gets the URL and reads the instruction from the page itself (the yellow box at the top), as an agent
given only the page would. The agent's answer is ignored.

Pass rule: the run passes when the page's own verdict on its first (only) submission is a success, i.e. the raw
reward the task hands core.endEpisode is positive (MiniWoB++'s own success test; BrowserGym's too). The score the page
shows afterwards ("reward 0.98") is that reward with MiniWoB's time decay applied, so it is below 1.0 even for a
perfect run and is never compared against 1.0. Partial-credit tasks pass on any positive reward; a wrong submission
gets a negative one (-1.0) and fails.

  python3 bench/miniwob_tasks.py serve     serve and print a sample URL per task (manual testing)"""
import http.server, json, os, random, re, string, sys, threading, urllib.parse

PORT = int(os.environ.get("MINIWOB_PORT") or 18795)
ROOT = os.path.join(os.path.expanduser(os.environ.get("MINIWOB_DIR") or "~/.cache/provenance-bench/miniwob-plusplus"),
                    "miniwob", "html")
# Widget-heavy tasks that LLM agents still miss: date pickers, autocomplete, multi-select lists, sliders, drag,
# pagination, rich text, nested menus, long inboxes/feeds, a terminal.
TASKS = ["book-flight", "choose-date", "click-scroll-list", "use-autocomplete", "search-engine",
         "email-inbox-forward-nl-turk", "social-media-some", "terminal", "text-editor", "drag-sort-numbers",
         "use-slider-2", "click-tab-2-hard"]
SUITES = {"miniwob": TASKS}
RUNS, LOCK, TL = {}, threading.Lock(), threading.local()

HOOK = """<script>
(function () {
  var RID = %(rid)s, SEED = %(seed)s, posted = false, started = false;
  var origEnd = core.endEpisode;
  core.endEpisode = function (reward, tp, reason) {
    if (core.EP_TIMER === null) return;
    if (!posted) {
      posted = true;
      var x = new XMLHttpRequest();
      x.open('POST', '/r/' + RID + '/api/reward', false);
      try { x.send(JSON.stringify({reward: reward, reason: reason || null})); } catch (e) {}
    }
    origEnd.call(core, reward, tp, reason);
  };
  core.startEpisode = function () {
    core.createDisplay();
    if (started) {
      var d = document.createElement('div');
      d.id = 'episode-over';
      d.textContent = 'Episode finished.';
      d.style.cssText = 'position:absolute;left:0;top:0;width:160px;height:210px;background:#eee;z-index:99';
      document.getElementById('wrap').appendChild(d);
      return;
    }
    started = true;
    Math.seedrandom(String(SEED));
    core.EPISODE_MAX_TIME = 20 * 60 * 1000;  // the task's own script sets its limit after this hook runs
    if (core.cover_div == null) { core.cover_div = document.createElement('div'); }
    core.startEpisodeReal();
  };
})();
</script>"""


def new_run(task, seed=None):
    if seed is None:  # rep index per (config thread, task): every config sees seeds 0, 1, 2 ... in order
        n = getattr(TL, "n", None)
        if n is None:
            n = TL.n = {}
        seed = n[task] = n.get(task, -1) + 1
    rid = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(8))
    run = {"task": task, "rid": rid, "seed": seed, "reward": None, "reason": None}
    with LOCK:
        RUNS[rid] = run
    return rid, run


def url(run):
    return f"http://127.0.0.1:{PORT}/r/{run['rid']}/miniwob/{run['task']}.html"


def prompt_for(run):
    return (f"Open {url(run)} . It is a small web task: the instruction is shown on the page itself (the box at the "
            "top). Read it and complete it exactly in the page. You get one attempt: the page scores the first "
            "submission and then shows 'Episode finished.'. When you're done, say what you did.")


def passed(reward):
    """The page's own success test: a positive raw reward (see the pass rule above)."""
    return reward is not None and reward > 0


def check(rid, answer):
    run = RUNS[rid]
    r = run["reward"]
    if r is None:
        return False, "no submission recorded"
    return passed(r), f"reward {r} ({run['reason']})" if run["reason"] else f"reward {r}"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, ctype, data):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _run(self):
        m = re.match(r"^/r/([a-z0-9]+)/(.*)$", urllib.parse.urlsplit(self.path).path)
        return (RUNS.get(m.group(1)), m.group(2)) if m else (None, None)

    def do_POST(self):
        run, rest = self._run()
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            body = {}
        if run and rest == "api/reward":
            with LOCK:
                if run["reward"] is None:
                    run["reward"], run["reason"] = float(body.get("reward") or 0), body.get("reason")
            return self._send(200, "application/json", b"{}")
        self._send(404, "text/plain", b"not found")

    def do_GET(self):
        run, rest = self._run()
        path = os.path.normpath(os.path.join(ROOT, rest or ""))
        if not run or not path.startswith(ROOT + os.sep) or not os.path.isfile(path):
            return self._send(404, "text/plain", b"not found")
        data = open(path, "rb").read()
        ctype = {".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".png": "image/png",
                 ".json": "application/json"}.get(os.path.splitext(path)[1], "application/octet-stream")
        if rest == f"miniwob/{run['task']}.html":
            hook = HOOK % {"rid": json.dumps(run["rid"]), "seed": json.dumps(run["seed"])}
            data = re.sub(rb'(<script src="\.\./core/core\.js"></script>)', lambda m: m.group(1) + hook.encode(),
                          data, count=1)
        self._send(200, ctype, data)


_servers = []


def serve():
    if not os.path.isdir(ROOT):
        sys.exit(f"MiniWoB++ not found at {ROOT}: git clone https://github.com/Farama-Foundation/miniwob-plusplus "
                 f"and set MINIWOB_DIR")
    if not _servers:
        s = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()
        _servers.append(s)
    return _servers


if __name__ == "__main__":
    if sys.argv[1:2] != ["serve"]:
        print(__doc__)
        sys.exit(1)
    serve()
    for t in TASKS:
        print(url(new_run(t)[1]))
    threading.Event().wait()
