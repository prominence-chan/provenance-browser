"""Public hard benchmarks on the live web: a seeded, read-only subset of Online-Mind2Web and of Odysseys, judged by
each benchmark's own LLM judge prompt (run through `claude -p`, since we have no OpenAI/Gemini key).

Sources (task text, start URL and difficulty are the benchmarks' own; subsets are in bench/data/):
- Online-Mind2Web (Xue et al. 2025, arXiv 2504.01382; data CC-BY-4.0, code MIT). 300 tasks on 136 live sites, levels
  easy/medium/hard by human step count. The HF dataset is gated; the same 300 tasks (task_id, confirmed_task, website,
  reference_length, level) are mirrored ungated in microsoft/fara, webeval/data/om2w/Online_Mind2Web_06042025.json.
  Judge: WebJudge (src/methods/webjudge_online_mind2web.py): key-point identification, then an outcome judgment over
  the action history and key screenshots. Prompts below are copied verbatim.
- Odysseys (Jang et al. 2026, arXiv 2604.24964; github.com/ljang0/Odysseys, MIT). 200 long-horizon tasks from real
  browsing sessions, levels easy/medium/hard, 3-12 rubric items each. Judge: scripts/python/
  run_full_trajectory_per_rubric.py, one call per rubric item over the full action history and screenshots; a task is
  "perfect" when every item passes (the paper's headline metric), and we also keep the mean rubric score.

Subset (`python3 bench/public_hard.py subsets SRC_DIR`): every task is screened read-only first (one Sonnet call per
50 tasks with READONLY_PROMPT below; anything that needs a login, cart, booking, purchase, post, message, personal-data
form or other state change is dropped, since the agents drive the user's own logged-in Chrome), then a seeded random
sample stratified by level in the benchmark's own level proportions (30 per benchmark, seed SEED).

How we adapt the judges to Claude Code transcripts (both configs get exactly the same treatment):
- Judge model: JUDGE_MODEL (Claude Sonnet 5.5) through `claude -p` with the official system prompt, no tools. The
  official backbones are o4-mini / GPT-6 Luna (WebJudge) and gemini-3.1-flash-lite (Odysseys).
- Steps: every browser tool call is one step (pb: the `provenance-browser` command line; cic: the Claude in Chrome
  tool name and arguments). Harness calls (ToolSearch, Skill) are dropped.
- Observations: both official judges see screenshots only. Provenance Browser and Claude in Chrome mostly read pages
  as text (snapshots, get_page_text), so a screenshot-only judge would see almost nothing of what either agent saw.
  Each step's tool output text is appended to its action as "Observation:" (truncated, OBS_CHARS), and every image
  the agent actually received (cic screenshots, pb screenshots it Read) is attached, the last MAX_IMAGES of them.
- WebJudge's per-screenshot relevance filter (one call per image, keep score >= 3) is skipped: the last MAX_IMAGES
  images go to the outcome judgment directly. Key points are identified once per task and shared by every run.
  WebJudge's action history has no separate response field; official agents whose answer is itself an action
  (Browser Use's "done" text) get it judged that way. A Claude Code answer is plain text, not a tool call, so it is
  appended in full as the last action ("Final answer to the user: ..."); before 2026-12-07 it was dropped and the
  judge failed retrieval tasks for "no final answer". Odysseys includes responses, so there it is the last step's
  Response.
- Odysseys: the trajectory is placed before the rubric item in the user message (same text otherwise) so the rubric
  calls of one run share a prompt prefix.
- Majority of JUDGE_VOTES (default 3, $BENCH_JUDGE_VOTES): every judgment (the WebJudge outcome; each Odysseys rubric
  item) is made that many times by the same judge on the same input and the majority counts. Every verdict is kept
  (judge_votes in the run record). Runs without judge_votes were judged once.
"""
import json, os, random, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
JUDGE_MODEL = os.environ.get("BENCH_JUDGE_MODEL", "claude-sonnet-5-5")
SEED = 20261207
JUDGE_VOTES = int(os.environ.get("BENCH_JUDGE_VOTES") or 3)
MAX_IMAGES, OBS_CHARS, HISTORY_CHARS = 20, 2000, 150_000
HARNESS_TOOLS = ("ToolSearch", "Skill", "TodoWrite")

READONLY_PROMPT = """You screen web-agent benchmark tasks before running them in a real person's logged-in Chrome. For each task below, decide whether it can be completed fully as READ-ONLY browsing: searching, navigating, filtering, sorting, opening pages/tabs, reading and reporting information. Mark it NOT read-only if completing it as written requires ANY of: logging in or creating an account; buying, checking out, booking, reserving or paying; adding to a cart, bag, wishlist, favorites, registry or watchlist; setting a home store/location preference stored on the site; creating documents or other content on a site; posting, commenting, reviewing, voting, following, subscribing, RSVPing; sending messages or emails; submitting forms with personal details (applications, quotes, contact forms, sign-ups); uploading; playing games against others; any other state change on the site or outward/irreversible action. Merely researching something the user plans to buy/book later is read-only. Filling a search form or a calculator without submitting personal data is read-only.
Return ONLY a JSON object mapping each task number (as a string) to true (read-only) or false, covering every number. Tasks:
"""

# --- WebJudge (Online-Mind2Web), verbatim from src/methods/webjudge_online_mind2web.py -------------------------------
WJ_KEYPOINT_SYSTEM = """You are an expert tasked with analyzing a given task to identify the key points explicitly stated in the task description.

**Objective**: Carefully analyze the task description and extract the critical elements explicitly mentioned in the task for achieving its goal.

**Instructions**:
1. Read the task description carefully.
2. Identify and extract **key points** directly stated in the task description.
   - A **key point** is a critical element, condition, or step explicitly mentioned in the task description.
   - Do not infer or add any unstated elements.
   - Words such as "best," "highest," "cheapest," "latest," "most recent," "lowest," "closest," "highest-rated," "largest," and "newest" must go through the sort function(e.g., the key point should be "Filter by highest").

**Respond with**:
- **Key Points**: A numbered list of the explicit key points for completing this task, one per line, without explanations or additional details."""

WJ_OUTCOME_SYSTEM = """You are an expert in evaluating the performance of a web navigation agent. The agent is designed to help a human user navigate a website to complete a task. Given the user's task, the agent's action history, key points for task completion, some potentially important web pages in the agent's trajectory and their reasons, your goal is to determine whether the agent has completed the task and achieved all requirements.

Your response must strictly follow the following evaluation criteria!
*Important Evaluation Criteria*:
1: The filtered results must be displayed correctly. If filters were not properly applied (i.e., missing selection, missing confirmation, or no visible effect in results), the task is not considered successful.
2: You must carefully check whether these snapshots and action history meet these key points. Ensure that specific filter conditions, such as "best," "highest," "cheapest," "latest," "most recent," "lowest," "closest," "highest-rated," "largest," and "newest" are correctly applied using the filter function(e.g., sort function).
3: Certain key points or requirements should be applied by the filter. Otherwise, a search with all requirements as input will be deemed a failure since it cannot guarantee that all results meet the requirements!
4: If the task requires filtering by a specific range of money, years, or the number of beds and bathrooms, the applied filter must exactly match the given requirement. Any deviation results in failure. To ensure the task is successful, the applied filter must precisely match the specified range without being too broad or too narrow.
Examples of Failure Cases:
- If the requirement is less than $50, but the applied filter is less than $25, it is a failure.
- If the requirement is $1500-$2500, but the applied filter is $2000-$2500, it is a failure.
- If the requirement is $25-$200, but the applied filter is $0-$200, it is a failure.
- If the required years are 2004-2012, but the filter applied is 2001-2012, it is a failure.
- If the required years are before 2015, but the applied filter is 2000-2014, it is a failure.
- If the task requires exactly 2 beds, but the filter applied is 2+ beds, it is a failure.
5: Some tasks require a submission action or a display of results to be considered successful.
6: If the retrieved information is invalid or empty(e.g., No match was found), but the agent has correctly performed the required action, it should still be considered successful.
7: If the current page already displays all available items, then applying a filter is not necessary. As long as the agent selects items that meet the requirements (e.g., the cheapest or lowest price), the task is still considered successful.

*IMPORTANT*
Format your response into two lines as shown below:

Thoughts: <your thoughts and reasoning process based on double-checking each key points and the evaluation criteria>
Status: "success" or "failure"
"""

WJ_OUTCOME_USER = """User Task: {task}

Key Points: {key_points}

Action History:
{last_actions}

The potentially important snapshots of the webpage in the agent's trajectory and their reasons:
{thoughts}"""

WJ_OUTCOME_USER_NOIMG = """User Task: {task}

Key Points: {key_points}

Action History:
{last_actions}"""

# --- Odysseys, verbatim from scripts/python/run_full_trajectory_per_rubric.py ------------------------------------------
OD_SYSTEM = """You are an expert evaluator of web-navigation agent trajectories.

You will receive:
- The user task (for context).
- ONE specific rubric item with a requirement and a verification description.
- The agent's full action history (one line per step).
- Every screenshot from the trajectory, in chronological order.

Your goal is to decide whether this single rubric item is satisfied by the trajectory.

Evaluation rules:
- Judge ONLY the one rubric item you are given; ignore all other implicit requirements.
- Ground your judgment in what the screenshots and actions actually show. Do not invent state.
- Filtering / sorting / form requirements must be applied and confirmed to count as satisfied.
- If the agent was blocked (captcha, access denied, etc.) and therefore could not satisfy the rubric, report failure.

Respond in exactly this format:

Thoughts: <your reasoning, citing specific steps/screenshots>
Status: "success" or "failure"
"""


# --- transcript -> steps -------------------------------------------------------------------------------------------
def steps_from_transcript(out):
    """Claude Code stream-json -> ([{response, action, obs, n_images}], [(media_type, b64)], final result text)."""
    steps, images, pending, by_id, final = [], [], [], {}, ""
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        t = ev.get("type")
        if t == "assistant":
            for b in ev.get("message", {}).get("content", []):
                if b.get("type") == "text" and b.get("text", "").strip():
                    pending.append(b["text"].strip())
                elif b.get("type") == "tool_use" and b.get("name") not in HARNESS_TOOLS:
                    n, inp = b.get("name", ""), b.get("input") or {}
                    if n == "Bash":
                        act = "Bash: " + str(inp.get("command", ""))
                    elif n == "Read":
                        act = "Read: " + str(inp.get("file_path", ""))
                    else:
                        act = n.replace("mcp__claude-in-chrome__", "") + " " + json.dumps(inp, ensure_ascii=False)
                    st = {"response": " ".join(pending), "action": act[:800], "obs": "", "n_images": 0}
                    pending = []
                    steps.append(st)
                    by_id[b.get("id")] = st
        elif t == "user":
            content = ev.get("message", {}).get("content", [])
            for b in content if isinstance(content, list) else []:
                if not isinstance(b, dict) or b.get("type") != "tool_result" or b.get("tool_use_id") not in by_id:
                    continue
                st, c = by_id[b["tool_use_id"]], b.get("content")
                parts = c if isinstance(c, list) else [{"type": "text", "text": str(c or "")}]
                for p in parts:
                    if p.get("type") == "text":
                        st["obs"] += p.get("text", "")
                    elif p.get("type") == "image" and (p.get("source") or {}).get("type") == "base64":
                        images.append((p["source"].get("media_type", "image/png"), p["source"]["data"]))
                        st["n_images"] += 1
        elif t == "result":
            final = ev.get("result") or ""
    return steps, images, final


def _clip(s, n):
    s = re.sub(r"<system-reminder>.*?</system-reminder>", "", s, flags=re.S)
    s = re.sub(r"\s+\n", "\n", s.replace(os.path.expanduser("~"), "~")).strip()
    return s if len(s) <= n else s[:n] + f" …[{len(s) - n} more chars]"


def history_lines(steps, with_response, obs_chars=OBS_CHARS):
    """One entry per step; shrink the per-observation budget until the whole history fits HISTORY_CHARS."""
    while True:
        lines = []
        for st in steps:
            parts = []
            if with_response and st["response"]:  # the final answer (last step) is the deliverable: never clipped
                parts.append("Response: " + (st["response"].strip() if st is steps[-1] else _clip(st["response"], 1500)))
            parts.append("Action: " + st["action"])
            obs = _clip(st["obs"], obs_chars) if st["obs"].strip() else ""
            if st["n_images"]:
                obs = (obs + " " if obs else "") + f"[{st['n_images']} screenshot(s)]"
            if obs:
                parts.append("Observation: " + obs)
            lines.append("\n".join(parts))
        if sum(map(len, lines)) <= HISTORY_CHARS or obs_chars <= 200:
            return lines
        obs_chars //= 2


# --- claude -p as the judge backend --------------------------------------------------------------------------------
def claude_judge(system, content, model=JUDGE_MODEL):
    """One judge call: system prompt + one user message (text/image blocks), no tools. Returns (text, tokens)."""
    msg = {"type": "user", "message": {"role": "user", "content": content}}
    cmd = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--model", model, "--system-prompt", system, "--tools", "", "--strict-mcp-config",
           "--no-session-persistence", "--setting-sources", ""]
    for attempt in range(3):
        try:
            p = subprocess.run(cmd, input=json.dumps(msg) + "\n", capture_output=True, text=True, timeout=600,
                               cwd=os.path.expanduser("~"))
        except subprocess.TimeoutExpired:
            continue
        for line in p.stdout.splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "result" and not ev.get("is_error"):
                mu = ev.get("modelUsage") or {}
                tok = sum(m.get("inputTokens", 0) + m.get("cacheReadInputTokens", 0) + m.get("cacheCreationInputTokens", 0)
                          + m.get("outputTokens", 0) for m in mu.values())
                return ev.get("result") or "", tok
    return "", 0


def img_blocks(images):
    return [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": d}} for mt, d in images]


def status_of(text):
    m = re.search(r'Status:\s*\**\s*["\']?(success|failure)["\']?', text, re.I)
    return bool(m and m.group(1).lower() == "success")


def voted(system, content, votes=None):
    """The same judge call VOTES times (default JUDGE_VOTES), concurrently. Returns (majority verdict, [verdict per
    call], [text per call], tokens). A call that returns nothing counts as a failure vote, as with a single call."""
    n = max(1, votes or JUDGE_VOTES)
    with ThreadPoolExecutor(n) as ex:
        res = list(ex.map(lambda _: claude_judge(system, content), range(n)))
    verdicts = [status_of(out) for out, _ in res]
    return sum(verdicts) * 2 > n, verdicts, [out for out, _ in res], sum(t for _, t in res)


_KP_LOCK = threading.Lock()


def key_points(task_id, task, cache_path):
    """WebJudge step 1, once per task (cached) so every run of a task is judged against the same key points."""
    with _KP_LOCK:
        cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
        if task_id in cache:
            return cache[task_id]
        kp, _ = claude_judge(WJ_KEYPOINT_SYSTEM, [{"type": "text", "text": f"Task: {task}"}])
        kp = kp.replace("\n\n", "\n")
        kp = kp.split("**Key Points**:")[1] if "**Key Points**:" in kp else kp.split("Key Points:")[-1]
        kp = "\n".join(line.lstrip() for line in kp.splitlines())
        cache[task_id] = kp
        json.dump(cache, open(cache_path, "w"), indent=1)
        return kp


def webjudge(task_id, task, transcript, cache_path):
    """Online-Mind2Web WebJudge outcome. Returns (ok, score, detail)."""
    steps, images, final = steps_from_transcript(transcript)
    if not steps:
        return False, 0.0, {"why": "no browser steps"}
    if final.strip():  # the answer is the agent's last action (cf. a Browser Use "done" action), in full
        steps = steps + [{"response": "", "action": "Final answer to the user: " + _clip(final, 10 ** 9), "obs": "",
                          "n_images": 0}]
    kp = key_points(task_id, task, cache_path)
    imgs = images[-MAX_IMAGES:]
    actions = "\n".join(f"{i + 1}. {a}" for i, a in enumerate(history_lines(steps, with_response=False)))
    if imgs:
        first = len(images) - len(imgs)
        thoughts = "\n".join(f"{i + 1}. Screenshot {first + i + 1} of {len(images)} that the agent saw."
                             for i in range(len(imgs)))
        text = WJ_OUTCOME_USER.format(task=task, key_points=kp, last_actions=actions, thoughts=thoughts)
    else:
        text = WJ_OUTCOME_USER_NOIMG.format(task=task, key_points=kp, last_actions=actions)
    ok, votes, outs, tok = voted(WJ_OUTCOME_SYSTEM, [{"type": "text", "text": text}] + img_blocks(imgs))
    why = next((o for o, v in zip(outs, votes) if v == ok), outs[0])  # a reason on the majority's side
    return ok, float(ok), {"why": why[-600:], "votes": votes, "whys": [o[-600:] for o in outs], "judge_tokens": tok,
                           "steps": len(steps), "images": len(imgs)}


def odysseys_judge(task, rubrics, transcript):
    """Odysseys per-rubric judge. Returns (perfect, mean rubric score, detail)."""
    steps, images, final = steps_from_transcript(transcript)
    if not steps:
        return False, 0.0, {"why": "no browser steps", "rubrics": {}}
    steps = steps + [{"response": final, "action": "(final answer)", "obs": "", "n_images": 0}]
    hist = "\n".join(f"{i + 1}. {h}" for i, h in enumerate(history_lines(steps, with_response=True)))
    imgs = images[-MAX_IMAGES:]
    prefix = [{"type": "text", "text": f"Full Action History:\n{hist}\n\nScreenshots attached below: {len(imgs)} "
                                       f"(trajectory had {len(steps)} total step(s))."}] + img_blocks(imgs)

    def one(item):
        rid, r = item
        lines = [f"Rubric ID: {rid}", f"Requirement: {str(r.get('requirement', '')).strip()}"]
        if str(r.get("verification", "")).strip():
            lines.append(f"Verification: {str(r['verification']).strip()}")
        text = (f"User Task (context only): {task}\n\nEvaluate ONLY this rubric item:\n" + "\n".join(lines) +
                f"\n\nDecide whether the rubric ({rid}) is satisfied. Use the required 'Thoughts:' / 'Status:' format.")
        ok, votes, outs, tok = voted(OD_SYSTEM, prefix + [{"type": "text", "text": text}])
        why = next((o for o, v in zip(outs, votes) if v == ok), outs[0])
        return rid, ok, why[-300:], tok, votes

    with ThreadPoolExecutor(max(1, 3 // max(1, JUDGE_VOTES))) as ex:  # about 3 judge calls at a time either way
        res = list(ex.map(one, list(rubrics.items())))
    scores = {rid: int(ok) for rid, ok, *_ in res}
    mean = sum(scores.values()) / len(scores) if scores else 0.0
    perfect = bool(scores) and all(scores.values())
    return perfect, mean, {"rubrics": scores, "why": {rid: w for rid, _, w, *_ in res},
                           "votes": {rid: v for rid, *_, v in res}, "judge_tokens": sum(r[3] for r in res),
                           "steps": len(steps) - 1, "images": len(imgs)}


# --- subsets -------------------------------------------------------------------------------------------------------
def screen(tasks):
    """READONLY_PROMPT over 50-task batches -> {task_id: bool}."""
    def run(lo):
        body = "\n".join(f"[{i}] {tasks[i]['confirmed_task']}" for i in range(lo, min(lo + 50, len(tasks))))
        txt, _ = claude_judge("You are a careful classifier.", [{"type": "text", "text": READONLY_PROMPT + body}])
        d, _ = json.JSONDecoder().raw_decode(txt[txt.index("{"):])
        return d
    out = {}
    with ThreadPoolExecutor(2) as ex:
        for d in ex.map(run, range(0, len(tasks), 50)):
            out.update(d)
    return {tasks[int(k)]["task_id"]: bool(v) for k, v in out.items()}


QUOTA = {"om2w": {"easy": 8, "medium": 14, "hard": 8},  # 83/143/74 of 300
         "odysseys": {"easy": 7, "medium": 7, "hard": 16}}  # 45/46/109 of 200


def subsets(src):
    """src/om2w.json (fara mirror) and src/odysseys.json (ljang0/Odysseys data/odysseys.json) -> bench/data/."""
    os.makedirs(DATA, exist_ok=True)
    for name in ("om2w", "odysseys"):
        tasks = json.load(open(os.path.join(src, name + ".json")))
        ro_path = os.path.join(DATA, f"{name}_readonly.json")
        ro = json.load(open(ro_path)) if os.path.exists(ro_path) else screen(tasks)
        json.dump(ro, open(ro_path, "w"), indent=0)
        rng, pick = random.Random(SEED), []
        for lv in ("easy", "medium", "hard"):
            pool = sorted((t for t in tasks if t["level"] == lv and ro.get(t["task_id"])), key=lambda t: t["task_id"])
            pick += rng.sample(pool, QUOTA[name][lv])
        keep = ("task_id", "confirmed_task", "website", "reference_length", "level", "rubrics")
        json.dump([{k: t[k] for k in keep if k in t} for t in pick], open(os.path.join(DATA, f"{name}_subset.json"), "w"),
                  indent=1, ensure_ascii=False)
        print(name, len(tasks), "tasks,", sum(ro.values()), "read-only,", len(pick), "picked")


# --- suite module plumbing (om2w_tasks.py / odysseys_tasks.py) -------------------------------------------------------
def make_suite(name, judge):
    """The run.py interface: TASKS, SUITES, new_run, prompt_for, check(rid, answer, transcript), serve."""
    import string
    tasks = json.load(open(os.path.join(DATA, f"{name}_subset.json")))
    TASKS = {f"{t['level'][0]}-{t['task_id'][:8]}": t for t in tasks}
    runs, lock = {}, threading.Lock()
    priv = os.path.expanduser(os.environ.get("PB_BENCH_TASKS") or "~/Desktop/Development/provenance-bench-private")
    kp_cache = os.path.join(priv, f"{name}_keypoints.json")

    def new_run(task, seed=None):
        rid = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(8))
        with lock:
            runs[rid] = {"task": task, "rid": rid}
        return rid, runs[rid]

    def prompt_for(run):
        t = TASKS[run["task"]]
        return f"{t['confirmed_task'].strip()} Start at {t['website']} ."

    def check(rid, answer, transcript=""):
        t = TASKS[runs[rid]["task"]]
        try:
            if judge == "webjudge":
                ok, score, d = webjudge(t["task_id"], t["confirmed_task"], transcript, kp_cache)
            else:
                ok, score, d = odysseys_judge(t["confirmed_task"], t["rubrics"], transcript)
        except Exception as e:  # noqa: BLE001
            return False, f"judge error {e!r}", 0.0, {}
        return ok, json.dumps(d.get("rubrics") or d.get("why", ""))[:300], score, d

    return dict(TASKS=TASKS, SUITES={name: list(TASKS)}, new_run=new_run, prompt_for=prompt_for, check=check,
                serve=lambda: None, DOMAINS=(), JUDGE=JUDGE_MODEL, **LIMITS[name])


# Per-run budget. Odysseys' own runs use a 100-step budget (README: OSWorld runner, 100 steps); one claude -p turn is
# one model call, which may batch several browser actions, so --max-turns 100 is at least that budget.
LIMITS = {"om2w": {"TIMEOUT": 900, "MAX_TURNS": 60}, "odysseys": {"TIMEOUT": 2700, "MAX_TURNS": 100}}


def cost_runs(suite, rs):
    """Runs included in token / cost / tool-call / wall-time averages: leaves out timeouts, system sleeps, and runs
    that hit the turn cap (they still count in pass rate, but their truncated/runaway resource counts skew averages)."""
    mt = LIMITS[suite]["MAX_TURNS"]
    slept = LIMITS[suite]["TIMEOUT"] + 600
    return [r for r in rs if not r.get("timed_out") and r["secs"] <= slept
            and not (r.get("tool_calls", 0) >= mt and (not r.get("ok") or r.get("ok_judge") is False))]


def secs(rs, suite="odysseys"):
    """Mean wall time over completed (non-timeout, non-slept, non-turn-capped) runs."""
    ok = [r["secs"] for r in cost_runs(suite, rs)]
    return f"{sum(ok) / len(ok):.0f}" if ok else "-"


# Tasks taken out of the pool (both tools). Their raw rows stay in bench/results; they just aren't reported.
EXCLUDED = {
    # student.com dropped Australia (it now lists only the US and Canada), so "shared student rooms in Melbourne"
    # has no answer on the live site and the task can't be solved as written.
    # uniqlo.com (h-b7a9a6b5) hits Akamai 403 Access Denied / bot check.
    "om2w": {"m-8ae51035", "h-b7a9a6b5"},
    # Walgreens no longer lists Pokemon trading cards online (only plushes / in-store-only items without online price),
    # so R3 can't be satisfied as written (both pb and cic failed R3 on both reps).
    "odysseys": {"e-f979f723"},
}


# The published runs: Provenance Browser from ph4 (rerun on the build with the faster Chrome path, the settle waits,
# calls sent together, the blank-tab and date-field fixes, background tasks off, judged by a majority of 3; ph1 ran
# before all of those; ph3 is a stopped partial rerun), Claude in Chrome from ph1 (not rerun; its runs, like pb's ph1
# runs, were re-judged from their transcripts by the same majority-of-3 judge, so all three sets are judged alike).
PUBLISHED_TAGS = ("pb=ph4", "cic=ph1")


def tagged(r, tags):
    """Whether run r is in TAGS: plain tags ("ph1") for every config, "config=tag" ("pb=ph3") for one config."""
    per = dict(t.split("=", 1) for t in tags if "=" in t)
    return r["tag"] == per[r["config"]] if r["config"] in per else r["tag"] in tags


def balanced(suite, tags=PUBLISHED_TAGS):
    """The reported runs: pb and cic rows of TAGS minus EXCLUDED tasks, balanced so that per task each config
    contributes the same number of runs (its earliest); a partial extra rep on one side can't tilt the pooled rates,
    and the extra runs stay in the log. Returns (runs, number of unpaired runs left out). Also used by bench/chart.py."""
    sys.path.insert(0, HERE)
    from run import load
    names = sorted({t.split("=", 1)[-1] for t in tags})
    recs = [r for r in load(names, suite) if r["config"] in ("pb", "cic") and tagged(r, tags)
            and r["task"] not in EXCLUDED.get(suite, ())]
    keep = []
    for t in sorted({r["task"] for r in recs}):
        by = {c: [r for r in recs if r["config"] == c and r["task"] == t] for c in ("pb", "cic")}
        n = min(len(v) for v in by.values())
        for v in by.values():
            keep += v[:n]
    return keep, len(recs) - len(keep)


def paired(recs):
    """Per-task pass-rate difference pb - cic over tasks both ran: (per-task diffs, mean, bootstrap 95% CI lo, hi,
    tasks pb better, tasks cic better, two-sided sign test p)."""
    tasks_ = sorted({r["task"] for r in recs})
    rate = {(c, t): [r["ok"] for r in recs if r["config"] == c and r["task"] == t] for c in ("pb", "cic") for t in tasks_}
    both = [t for t in tasks_ if rate["pb", t] and rate["cic", t]]
    d = [sum(rate["pb", t]) / len(rate["pb", t]) - sum(rate["cic", t]) / len(rate["cic", t]) for t in both]
    rng = random.Random(0)
    boots = sorted(sum(rng.choice(d) for _ in d) / len(d) for _ in range(10000)) if d else [0] * 10000
    wins, losses = sum(x > 0 for x in d), sum(x < 0 for x in d)
    from math import comb
    n_ = wins + losses
    p = min(1.0, 2 * sum(comb(n_, i) for i in range(min(wins, losses) + 1)) / 2 ** n_) if n_ else 1.0
    return d, sum(d) / max(len(d), 1), boots[250], boots[9749], wins, losses, p


def report(suite, tags=PUBLISHED_TAGS):
    """Markdown summary: per config pass rate (95% Wilson CI), mean rubric score (Odysseys), tokens, calls, secs,
    by level; then a per-task pass table (passes / runs)."""
    sys.path.insert(0, HERE)
    from run import wilson
    recs, dropped = balanced(suite, tags)
    if dropped:
        print(f"({dropped} unpaired extra runs left out)\n")
    lv = lambda t: {"e": "easy", "m": "medium", "h": "hard"}[t[0]]
    cfgs = [c for c in ("pb", "cic") if any(r["config"] == c for r in recs)]
    print(f"| {suite} | runs | pass | 95% CI | rubric score | tokens | tool calls | secs |")
    print("|---|---|---|---|---|---|---|---|")
    for c in cfgs:
        for level in ("all", "easy", "medium", "hard"):
            rs = [r for r in recs if r["config"] == c and (level == "all" or lv(r["task"]) == level)]
            if not rs:
                continue
            n, k = len(rs), sum(r["ok"] for r in rs)
            lo, hi = wilson(k, n)
            cr = cost_runs(suite, rs)
            cn = len(cr)
            tok_s = f"{sum(r['tokens'] for r in cr) / cn:,.0f}" if cn else "-"
            call_s = f"{sum(r['tool_calls'] for r in cr) / cn:.1f}" if cn else "-"
            print(f"| {c} {level} | {n} | {k}/{n} = {k / n:.0%} | {lo:.0%}-{hi:.0%} | "
                  f"{sum(r.get('score', 0) for r in rs) / n:.2f} | {tok_s} | "
                  f"{call_s} | {secs(rs, suite)} |")
    if len(cfgs) == 2 and any(r["config"] == "pb" for r in recs) and {r["task"] for r in recs if r["config"] == "pb"} & {
            r["task"] for r in recs if r["config"] == "cic"}:  # paired by task: pass-rate difference with a task-level bootstrap CI, and a sign test
        d, mean, lo, hi, wins, losses, p = paired(recs)
        print(f"\npaired over {len(d)} tasks: pb - cic pass rate {mean:+.1%} "
              f"(bootstrap 95% CI {lo:+.1%} to {hi:+.1%}); tasks pb better {wins}, cic better {losses}, "
              f"sign test p = {p:.2f}")
        print("cost per run: " + ", ".join(
            f"{c} ${sum(r.get('cost', 0) for r in cost_runs(suite, [r for r in recs if r['config'] == c])) / max(len(cost_runs(suite, [r for r in recs if r['config'] == c])), 1):.2f}"
            for c in cfgs))
    print()
    print("| task | " + " | ".join(f"{c} pass" for c in cfgs) + (" | " + " | ".join(f"{c} score" for c in cfgs)
                                                                     if suite == "odysseys" else "") + " |")
    print("|---|" + "---|" * (len(cfgs) * (2 if suite == "odysseys" else 1)))
    for t in sorted({r["task"] for r in recs}, key=lambda t: ("emh".index(t[0]), t)):
        cells = []
        for c in cfgs:
            rs = [r for r in recs if r["config"] == c and r["task"] == t]
            cells.append(f"{sum(r['ok'] for r in rs)}/{len(rs)}")
        if suite == "odysseys":
            for c in cfgs:
                rs = [r for r in recs if r["config"] == c and r["task"] == t]
                cells.append(" ".join(f"{r.get('score', 0):.2f}" for r in rs))
        print(f"| {t} | " + " | ".join(cells) + " |")


def rejudge(suite, tag, first=None):
    """Re-judge every run of SUITE/TAG from its saved transcript with the current judge and rewrite its record in
    bench/results (ok, score, judge_tokens, judge_votes); the old and new verdicts go to the private detail log.
    FIRST: only each config's first N runs of the tag, or "balanced": only the pb/cic runs balanced() reports. A run
    judged once before keeps that verdict as ok_single (and score_single) when it is re-judged by majority."""
    sys.path.insert(0, HERE)
    import importlib
    import run as R
    ht = importlib.import_module(suite + "_tasks")
    rf = R.runs_file(suite)
    recs = [json.loads(l) for l in open(rf)]
    det = {}
    for l in open(os.path.join(R.TASK_DIR, "runs_detail.jsonl")):
        d = json.loads(l)
        if d.get("suite") == suite and d.get("tag") == tag and "rid" in d:
            det.setdefault((d["config"], d["task"], d["time"]), d)
    todo, seen = [], {}
    only = {(r["config"], r["task"], r["time"]) for r in balanced(suite, (tag,))[0]} if first == "balanced" else None
    for r in recs:  # optionally only each config's first N runs of the tag (e.g. the ones judged before a fix)
        if only is not None:
            if r["tag"] == tag and (r["config"], r["task"], r["time"]) in only:
                todo.append(r)
        elif r["tag"] == tag and (first is None or seen.get(r["config"], 0) < int(first)):
            seen[r["config"]] = seen.get(r["config"], 0) + 1
            todo.append(r)

    def one(r):
        d = det.get((r["config"], r["task"], r["time"]))
        path = d and os.path.join(R.TX, f"{tag}-{r['config']}-{r['task']}-{d['rid']}.jsonl")
        if not path or not os.path.exists(path):
            return r, None
        out = open(path).read()
        _, _, final = steps_from_transcript(out)
        rid, _ = ht.new_run(r["task"])
        ok, why, score, jd = ht.check(rid, final, out)
        return r, dict(ok=bool(ok and final), score=round(score or 0, 3), judge_tokens=jd.get("judge_tokens", 0),
                       votes=jd.get("votes"), why=why, jd=jd, rid=d["rid"])

    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(one, todo))
    with open(os.path.join(R.TASK_DIR, "runs_detail.jsonl"), "a") as f:
        for r, n in res:
            if n is None:
                print("no transcript:", r["config"], r["task"], r["time"])
                continue
            f.write(json.dumps(dict(suite=suite, tag=tag, config=r["config"], task=r["task"], time=r["time"],
                                    rid=n["rid"], rejudged=True, old_ok=r["ok"], ok=n["ok"], score=n["score"],
                                    judge_detail=n["jd"])) + "\n")
            print(f"{r['config']:3} {r['task']} {r['ok']!s:5} -> {n['ok']!s:5} score {r.get('score')} -> {n['score']}")
            r.setdefault("old_ok", r["ok"])  # the first verdict stays in the record
            if n["votes"] is not None and "judge_votes" not in r:  # the single-call verdict this majority replaces
                r.setdefault("ok_single", r["ok"])
                r.setdefault("score_single", r.get("score"))
            r.update(ok=n["ok"], score=n["score"], judge_tokens=n["judge_tokens"], rejudged=True)
            if n["votes"] is not None:
                r["judge_votes"] = n["votes"]
    new = {(r["tag"], r["config"], r["task"], r["time"]): r for r in todo}
    recs = [json.loads(l) for l in open(rf)]  # re-read: a bench run may have appended meanwhile
    recs = [new.get((r["tag"], r["config"], r["task"], r["time"]), r) for r in recs]
    with open(rf + ".tmp", "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    os.replace(rf + ".tmp", rf)


if __name__ == "__main__":
    if sys.argv[1:2] == ["subsets"]:
        subsets(sys.argv[2])
    elif sys.argv[1:2] == ["report"]:  # report SUITE [TAG|CONFIG=TAG,...]  (default: the published pb=ph4,cic=ph1)
        report(sys.argv[2], tuple(sys.argv[3].split(",")) if len(sys.argv) > 3 else PUBLISHED_TAGS)
    elif sys.argv[1:2] == ["rejudge-results"]:  # rejudge-results SUITE TAG [FIRST_N_PER_CONFIG|balanced]
        rejudge(sys.argv[2], sys.argv[3], *sys.argv[4:5])
    elif sys.argv[1:2] == ["rejudge"]:  # rejudge a saved transcript: rejudge SUITE TASK TRANSCRIPT
        sys.path.insert(0, HERE)
        import importlib
        m = importlib.import_module(sys.argv[2] + "_tasks")
        rid, _ = m.new_run(sys.argv[3])
        print(m.check(rid, "", open(sys.argv[4]).read()))
    else:
        print(__doc__)
