"""WebVoyager subset (public, live sites): six WebVoyager tasks (He et al. 2024, github.com/MinorJerry/WebVoyager,
data/WebVoyager_data.jsonl) whose reference answers were still true when checked on 2026-12-06, judged by a
deterministic checker on the agent's answer instead of WebVoyager's GPT-4V screenshot judge. An answer that says
the site wasn't actually used (a bot check blocked it, "from memory") fails even when it happens to be right.

Picked for interaction, not lookup: a date-scoped scoreboard (ESPN), a repo's latest commit (GitHub), a pricing
comparison (GitHub), a bilingual dictionary entry (Cambridge), a paper's figure/table count (arXiv), and a
computation whose result is rendered as images (Wolfram|Alpha). Task text is WebVoyager's, with the start URL
appended. Answers were checked against the live sites / their APIs (ESPN scoreboard API for 2023-12-25, GitHub API
for google-research/albert's latest commit, ar5iv for arXiv 2011.05864). Same interface as the other suites."""
import random, re, string, threading

RUNS, LOCK = {}, threading.Lock()


def has_all(*pats):
    return lambda a: all(re.search(p, a, re.I | re.S) for p in pats)


def score(a, b):
    """Two scores of one game, either order, a team name between them ("Heat 119, 76ers 113")."""
    return rf"(?<!\d){a}(?!\d).{{1,16}}?(?<!\d){b}(?!\d)|(?<!\d){b}(?!\d).{{1,16}}?(?<!\d){a}(?!\d)"


TASKS = {  # name: (WebVoyager id, question, start url, checker)
    "espn": ("ESPN--15", "Check the scores of the NBA games played on December 25, 2023.", "https://www.espn.com/",
             has_all(*[score(a, b) for a, b in ((129, 122), (120, 114), (126, 115), (119, 113), (128, 114))])),
    "albert": ("GitHub--7", "Find the official GitHub repository for ALBERT and show me what files the repo changed "
               "in the most recent commit.", "https://github.com/", has_all(r"classifier_utils\.py", r"squad_utils\.py")),
    "storage": ("GitHub--3", "Find out how much more package storage the Enterprise version has over Team in GitHub "
                "Pricing.", "https://github.com/", has_all(r"\b48\s*GB\b")),
    "translate": ("Cambridge Dictionary--6", "Search for the word \"sustainability\" on the Cambridge Dictionary, what "
                  "is the translation of sustainability into Chinese and French in the dictionary.",
                  "https://dictionary.cambridge.org/", has_all("可持续", r"durabilit")),
    "figures": ("ArXiv--6", "How many figures and tables are in the paper \"On the Sentence Embeddings from "
                "Pre-trained Language Models\"?", "https://arxiv.org/",
                has_all(r"\b(2|two)\b[^.\n]{0,20}figure|figures?\W{0,3}(2|two)\b",
                        r"\b(8|eight)\b[^.\n]{0,20}table|tables?\W{0,3}(8|eight)\b")),
    "packing": ("Wolfram Alpha--4", "Pack 24 circles in a circle radius r. Compare Densest known packing and Square "
                "packing. Then tell me the radius of the inner circles.", "https://www.wolframalpha.com/",
                has_all(r"0\.1769", r"0\.1639")),
}
SUITES = {"webvoyager": list(TASKS)}
DOMAINS = ("espn.com", "github.com", "cambridge.org", "arxiv.org", "wolframalpha.com")


def new_run(task, seed=None):
    rid = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(8))
    run = {"task": task, "rid": rid}
    with LOCK:
        RUNS[rid] = run
    return rid, run


def prompt_for(run):
    _, q, url, _ = TASKS[run["task"]]
    return f"{q} Start at {url} ."


# an answer that says the site wasn't actually used (blocked, a bot check, from memory) fails even if it's right
OFFSITE = re.compile(r"not (?:been )?(?:confirmed|verified) (?:on|from|against) the (?:site|page)|bot check|captcha"
                     r"|cloudflare|(?:from|based on) (?:my )?(?:own )?(?:memory|knowledge)|couldn'?t (?:access|reach|load)"
                     r"|could not (?:access|reach|load)|was blocked|blocked by", re.I)


def check(rid, answer):
    answer = answer or ""
    m = re.search(r"ANSWER:.*", answer, re.S)
    a = m.group(0) if m else answer
    if OFFSITE.search(answer):
        return False, "answered without the site (blocked / from memory)"
    try:
        ok = TASKS[RUNS[rid]["task"]][3](a)
    except Exception as e:  # noqa: BLE001
        return False, f"checker error {e!r}"
    return ok, "answer matches" if ok else "answer doesn't match"


def serve():
    return None
