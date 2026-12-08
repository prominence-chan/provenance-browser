<div align="center">

<img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks.svg" alt="Tokens and tool calls per run, regular gate and hard multi-step: Provenance Browser vs Claude in Chrome (Claude Opus 5.5) and vs Codex in Chrome (GPT-6.2-Sol)" width="100%">

# Provenance Browser

Token-efficient browser harness for AI agents: CLI, MCP server, and Chrome bridge.

[![CI](https://github.com/yufanwang07/provenance-browser/actions/workflows/ci.yml/badge.svg)](https://github.com/yufanwang07/provenance-browser/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/provenance-browser?color=f07a1a&cacheSeconds=3600)](https://pypi.org/project/provenance-browser/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-stdio-1d2330)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-8a94a6)](LICENSE)

</div>

A background daemon keeps one browser warm, and the CLI, an MCP server and a Python API all drive it, sharing
tabs, logins and element refs. Point it at your own logged-in Chrome (through a small extension that only touches
its own tab group) or at a private headless Chromium.

Agents see one line per interactive element instead of a DOM dump, then only what changed after each action.
Screenshots show up only when text can't do the job. Several steps fit in one call:

```console
$ provenance-browser batch "open en.wikipedia.org" "type 'find=search box' 'Ada Lovelace' --submit" "text --grep 'Born|Died'"
1. tab 1 · Wikipedia, the free encyclopedia · https://en.wikipedia.org/wiki/Main_Page
2. typed 12 chars into e4 (searchbox "Search Wikipedia") + Enter
   → tab 1 · Ada Lovelace - Wikipedia · https://en.wikipedia.org/wiki/Ada_Lovelace
3. tab 1 · Ada Lovelace - Wikipedia · https://en.wikipedia.org/wiki/Ada_Lovelace
Born Augusta Ada Byron
10 December 1815
London, England
Died 27 November 1852 (aged 36)
```

## How it works

It's mostly text extraction. Every page becomes a compact text snapshot of its interactive elements, built from the
accessibility tree and the DOM: one line per button, link, field or control, with its role, name and current value,
plus the headings that give it context. Each element gets a short ref like `e12`, and actions take refs
(`click e12`, `type e5 "hi"`), so the agent never writes selectors or guesses coordinates. After an action it prints
only what changed (`+` added, `~` changed, `-` gone) instead of the whole page again. That's where most of the token
savings come from.

Screenshots are the fallback. When text isn't enough (a canvas, unlabeled icons, an action that did nothing), it
sends a small cropped image of just that region with the refs drawn on it, so the agent can still answer with a ref
or a point on that picture. It never sends a full-page screenshot unless asked to.

## Install

```sh
pip install "provenance-browser[own]" && playwright install chromium
provenance-browser setup all --prefer  # every agent app you have: Claude Code, Codex, Provenance, agy, Gemini CLI, Cursor
provenance-browser setup chrome        # optional: drive your own Chrome (one Approve click)
```

`setup all` finds which of those clients are installed, wires the MCP server into each and lists what it skipped
(or name them: `setup claude codex`). `--skill` also installs [SKILL.md](src/provenance_browser/SKILL.md).
`--prefer` makes provenance-browser the default browser: it installs the skill, adds a short note to the client's
global instructions (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`), and turns the competing browser off where the client has
an official setting for it: Claude in Chrome's "Enabled by default" in Claude Code, the built-in browser and Chrome
control (`features.browser_use`, `features.browser_use_external` and the bundled plugins' `enabled`) in Codex and
Provenance, and Gemini CLI's `browser_agent`. Antigravity and Cursor have no settings-file switch for their own
browsers, so those stay on and the note and skill do the steering. Nothing is uninstalled, files whose settings it
changes are backed up to `.bak` first, and `--dry-run` shows everything before it's written.

## Use

```sh
provenance-browser open news.ycombinator.com
provenance-browser click find=new
provenance-browser find "comments"
provenance-browser screenshot --region 0,0,800,400
```

A target is a ref (`e12`), `find=<words>`, `text=<visible text>` (any frame), a CSS selector, or `shot#3@x,y`: a
point on a picture the tool gave you.
`provenance-browser help all` lists every command.

The MCP server (`provenance-browser mcp`) exposes two tools with the same syntax, `browser` and `browser_batch`;
its whole surface is about 550 tokens. Agents with a shell can skip MCP and use the CLI with [SKILL.md](src/provenance_browser/SKILL.md)
(about 770 tokens). Every screenshot and crop gets a handle (`shot#3`) and the daemon keeps the last 50, so over MCP
only the crops that matter are attached; the rest cost one line until `view shot#3`. A host that trims history can
replace old image blocks with `[image shot#3: view shot#3]` without losing them. From Python:

```python
from provenance_browser import Browser
with Browser(target="own") as b:
    print(b("open", "example.com"))
```

## Benchmarks

Head-to-head against each agent's own Chrome tool, in two pairs: Claude Code with Claude Opus 5.5 (`claude -p`)
against Claude in Chrome, and Codex CLI with GPT-6.2-Sol at medium reasoning (`codex exec`, the Codex default on the
test machine) against Codex in Chrome. Within a pair it's the same model, same prompts, fresh state every run.
Pass/fail is decided by what the page actually recorded (public sites: by a checker on the answer), not by the
agent's own claim.

The banner up top pools public sites and the capability gate into one "regular gate" row. Every suite on its own:

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-full.svg" alt="Tokens and tool calls per run for every suite: public sites, capability gate, hard multi-step, image-heavy" width="100%"></p>

**Claude Opus 5.5** (Claude Code)

| suite | runs per tool | Provenance Browser | Claude in Chrome | fewer tokens |
|---|---|---|---|---|
| Public sites (5 tasks) | 15 | 15/15 · 101k tok · 3.1 calls · 20 s | 15/15 · 369k tok · 13.2 calls · 39 s | **3.6×** |
| Capability gate (11 tasks) | 33 | 33/33 · 136k tok · 4.6 calls · 20 s | 33/33 · 356k tok · 13.8 calls · 46 s | **2.6×** |
| Hard multi-step (7 tasks) | 21 | 21/21 · 220k tok · 7.9 calls · 30 s | 21/21 · 574k tok · 20.4 calls · 69 s | **2.6×** |
| Image-heavy (7 tasks) | 21 | 21/21 · 218k tok · 8.0 calls · 30 s | 21/21 · 393k tok · 14.2 calls · 50 s | **1.8×** |

**GPT-6.2-Sol, medium reasoning** (Codex CLI)

| suite | runs per tool | Provenance Browser | Codex in Chrome | fewer tokens |
|---|---|---|---|---|
| Public sites (5 tasks) | 15 | 15/15 · 75k tok · 3.9 calls · 16 s | 15/15 · 260k tok · 6.0 calls · 27 s | **3.5×** |
| Capability gate (11 tasks) | 33 | 33/33 · 77k tok · 3.8 calls · 17 s | 32/33 · 259k tok · 6.9 calls · 28 s | **3.4×** |
| Hard multi-step (7 tasks) | 21 | 21/21 · 107k tok · 5.8 calls · 22 s | 21/21 · 375k tok · 10.0 calls · 34 s | **3.5×** |
| Image-heavy (7 tasks) | 21 | 21/21 · 81k tok · 3.2 calls · 22 s | 21/21 · 219k tok · 5.5 calls · 30 s | **2.7×** |

Codex in Chrome's one miss was the infinite-scroll gate task: it found the post and reported its code but never
pressed Like. Codex makes fewer, bigger calls than Claude Code with either tool (Codex in Chrome runs several browser
steps per JavaScript call), so the call gap is smaller there, but the token gap is wider: all 90 Codex in Chrome runs
start by reading the plugin's browser documentation, then read pages as whole accessibility trees.

The hard suite chains several awkward things per task, with fresh random answers every run. The task fixtures are
kept private so they can't be trained or tuned against; the harness and every result are in [bench/](bench/).
Claude Opus 5.5 Provenance Browser column: 0.3.0 → 0.3.1. Codex columns: GPT-6.2-Sol on 0.3.2.

| task | category | Provenance Browser | Claude in Chrome | Provenance Browser (Codex) | Codex in Chrome |
|---|---|---|---|---|---|
| shadow | nested shadow DOM widgets | 358k · 13.3 → 307k · 11.0 calls | 875k · 22.7 calls | 126k · 7.3 | 418k · 11.7 |
| iframe | nested cross-origin iframes | 443k · 15.7 → 215k · 8.0 | 713k · 28.7 | 88k · 5.0 | 307k · 8.3 |
| canvas | canvas plus icon-only tools | 419k · 14.7 → 287k · 10.7 | 419k · 15.7 | 104k · 5.0 | 294k · 7.7 |
| reorder | drag and drop plus a confirmation dialog | 418k · 14.0 → 185k · 6.7 | 625k · 23.7 | 88k · 5.0 | 355k · 9.3 |
| virtual | long virtualized list | 348k · 12.0 → 167k · 5.7 | 550k · 15.3 | 136k · 6.0 | 631k · 15.3 |
| debounce | async autocomplete | 187k · 6.7 → 217k · 7.7 | 467k · 23.0 | 123k · 7.3 | 395k · 11.0 |
| export | menus plus a file download | 158k · 5.7 → 159k · 5.7 | 373k · 14.0 | 87k · 5.0 | 225k · 6.3 |

Every hard task passed 3/3 for all four. Average cost per task with Claude Opus 5.5: $0.19 (0.3.0: $0.25) vs $0.52. A same-day rerun of
0.3.0 came in at 20/21, 356k tokens and 12.6 calls, so the drop isn't run-to-run drift.

What changed: drag handles (`cursor: grab`) get refs and `drag` prints the new list order; `scroll` and
`scroll --until` work inside scrollable lists, not just the page; same-named buttons show their row; `text=` finds
text in any frame; small pages list their short texts on arrival; unnamed icon pairs read as `left of "1"` /
`right of "1"`; canvas crops carry a labelled grid, clicks on a canvas report the colour they hit, and `shot#N@x,y`
pins coordinates to one picture. In your Chrome, clicks inside cross-origin frames are now real mouse clicks,
and a click that doesn't reach its element is retried, then reported.

Also new: `scroll --until` runs each step inside the page. It strides past the rows already rendered and moves on as
soon as the list re-renders, so it walks long virtualized lists about twice as fast without skipping rows (`virtual`:
38 s per task, down from 76 s on the previous build and 43 s on 0.3.0). It matches across cells, goes `up` too, and says which row
matched. `select` handles custom dropdowns (ARIA combobox/listbox,
plain-div menus, shadow DOM, frames) and autocomplete fields in one call. While a modal dialog is open, snapshots
list only the dialog. In `text`, a `<select>` shows its current choice instead of every option.

Where it doesn't win: `export` and `debounce` didn't move. `debounce` shows 7.7 calls against 6.7 above, but that's
noise: each run takes 6, 7 or 8 calls depending on whether the agent re-checks the page after booking (about 27k
tokens a call). A 5-run rerun of this build averaged 197k tokens and 7.0 calls, level with the same-day 0.3.0 rerun
(196k, 7.0). `shadow` gained only a little over the previous build (11.3 → 11.0 calls): the dropdown is one call
now, but the other widgets still take most of the turns. In the first `iframe`
round, one 0.3.0 run burned 1.46M tokens because `scroll` couldn't reach an element clipped inside a nested
cross-origin frame. That round also had a fixture bug, so `iframe` was rerun for both tools. Every run is in [bench/results/hard_runs.jsonl](bench/results/hard_runs.jsonl).

The image-heavy suite puts what matters in pixels only: images are rendered per run, served under random names with
empty alt text, and nothing about their content is in the DOM. It shares `canvas` with the hard suite.

| task | category | Provenance Browser | Claude in Chrome | Provenance Browser (Codex) | Codex in Chrome |
|---|---|---|---|---|---|
| icons | icon-only buttons | 171k · 6.0 calls | 302k · 13.3 calls | 74k · 2.7 | 201k · 5.0 |
| chart | read values off a chart image | 218k · 8.0 | 438k · 15.0 | 59k · 2.0 | 192k · 4.7 |
| shop | pick products by their photos | 202k · 7.3 | 285k · 11.0 | 102k · 4.0 | 228k · 5.7 |
| match | visual matching | 178k · 6.0 | 438k · 12.3 | 108k · 4.7 | 228k · 5.7 |
| receipt | read a photographed document | 163k · 5.7 | 322k · 13.0 | 59k · 2.0 | 212k · 5.3 |
| gauge | read analog gauges | 297k · 12.0 | 513k · 19.0 | 69k · 2.3 | 179k · 4.3 |
| canvas | canvas plus icon-only tools | 297k · 10.7 | 454k · 16.0 | 99k · 4.7 | 294k · 7.7 |

Every image task passed 3/3 for all four; average cost per task with Claude Opus 5.5 $0.21 vs $0.43.
`gauge` is the weakest for Provenance Browser: its first-look crop is downscaled, so agents zoom into each dial (or download it and measure the needle) before
answering. Every run is in [bench/results/image_runs.jsonl](bench/results/image_runs.jsonl).

### Capability

Three suites where the question is whether the task gets done at all, not just what it costs: 12 widget-heavy
[MiniWoB++](https://github.com/Farama-Foundation/miniwob-plusplus) tasks (date pickers, autocomplete, drag sorting,
sliders, a rich-text editor, a terminal; scored by the page's own reward), 6
[WebVoyager](https://github.com/MinorJerry/WebVoyager) tasks on the live sites (ESPN, GitHub, Cambridge Dictionary,
arXiv, Wolfram|Alpha; deterministic checker on the answer, and an answer that admits it didn't use the site fails),
and 10 private realistic tasks (inbox replies, checkout, signup, connecting an app in a popup, a ledger, slot booking). 3 runs
per task, Provenance Browser 0.3.2.

| suite | Provenance Browser | Claude in Chrome | fewer tokens | Provenance Browser (Codex) | Codex in Chrome | fewer tokens |
|---|---|---|---|---|---|---|
| MiniWoB++ (12 tasks) | 35/36 · 166k · 5.6 calls · 26 s | 35/36 · 385k · 13.9 calls · 52 s | **2.3×** | 35/36 · 124k · 6.0 · 22 s | 36/36 · 281k · 7.1 · 28 s | **2.3×** |
| WebVoyager (6 tasks, live) | 18/18 · 156k · 4.9 calls · 26 s | 18/18 · 391k · 13.0 calls · 62 s | **2.5×** | 17/18 · 94k · 4.7 · 21 s | 18/18 · 327k · 7.4 · 30 s | **3.5×** |
| Realistic tasks (10, private) | 30/30 · 278k · 9.0 calls · 48 s | 30/30 · 716k · 29.5 calls · 99 s | **2.6×** | 28/30 · 151k · 8.0 · 25 s | 29/30 · 401k · 10.5 · 37 s | **2.7×** |

The misses: on MiniWoB++ `text-editor` ("give the text Neque, the style bold"), Provenance Browser and Claude in
Chrome each bolded "Neque" without its comma once and the page scored it -1. Provenance Browser (Codex) clicked the
wrong `search-engine` result once. On the realistic tasks Provenance Browser (Codex) declined to place the checkout
order once and gave up on the signup once after trying `--target chrome`, which the bench turns off for that suite;
Codex in Chrome refused the popup task's payment reconciliation once.

A MiniWoB++ run passes when the page's own verdict on its one submission is a success: the raw reward the task
passes to `core.endEpisode` is positive (MiniWoB++'s and BrowserGym's success test). The score the page shows
afterwards ("0.98") is that reward with MiniWoB's time decay applied, so it is never compared against 1.0.

Average cost per WebVoyager task with Claude Opus 5.5: $0.20 vs $0.46.

On WebVoyager all agents drive the user's own Chrome on live sites (Provenance Browser through its extension,
`--target chrome`); on the other suites Provenance Browser ran headless on its own Chromium. It had
[SKILL.md](src/provenance_browser/SKILL.md) in the prompt under both agents (Codex with web search and its browser
plugins turned off). Claude in Chrome and Codex in Chrome drove the user's Chrome: Codex in Chrome is Codex's bundled Chrome plugin (the ChatGPT for Chrome extension, scripted from its
Node REPL tool); `codex exec` doesn't list bundled plugin skills, so its control-chrome skill went in the prompt the
same way, and the computer-use plugins were off so it couldn't fall back to driving Chrome with the keyboard. Tokens
include cached input across the whole session: for Claude, input + cache writes + cache reads + output over every
model; for Codex, the usage it reports at the end of the turn, `input_tokens` (which already counts cached input) +
`output_tokens` (which already counts reasoning). The Claude pair's first two suites were measured on the
pre-release build of the same engine. With the private fixtures in `$PB_BENCH_TASKS`:
`python3 bench/run.py run --suite hard --reps 3 --configs pb,cic` (suites `public`, `gate`, `hard`, `image`, `cap`,
plus the public `miniwob`, `webvoyager`, `om2w` and `odysseys` that live in bench/; configs `pb`, `cic`, `pbx`, `cxc`).

### Public hard benchmarks

Our own suites tie on success (every config is near 100%), so the open question is whether Provenance Browser
changes the success rate where frontier agents actually fail. Two public live-web benchmarks, chosen because they
were the fastest to run unattended: public task files, an LLM judge with a published prompt, and no accounts.

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-public-hard.svg" alt="Online-Mind2Web and Odysseys, Provenance Browser vs Claude in Chrome: pass rate with 95% interval, paired difference, tokens, dollars and time per run" width="100%"></p>

- [Online-Mind2Web](https://github.com/OSU-NLP-Group/Online-Mind2Web) (arXiv 2504.01382): 300 tasks on 136 live
  sites, judged by WebJudge. The HF dataset is gated, but the same 300 tasks are mirrored ungated in
  [microsoft/fara](https://github.com/microsoft/fara).
- [Odysseys](https://github.com/ljang0/Odysseys) (arXiv 2604.24964): 200 long-horizon tasks from real browsing
  sessions. Each task has 3 to 12 rubric items, judged one by one over the whole trajectory. The paper's headline
  metric is "perfect": every rubric item passes. Best published result: Opus 4.6, 44.5% at a 100-step budget.

We skipped ClawBench, CAP and EverydayBench. ClawBench is mostly write actions (checkout, posting) behind a dummy
login. CAP's public split has no difficulty labels, and its tasks run about an hour each. EverydayBench has no
published task file.

**Subset.** Both agents drive the user's own logged-in Chrome, so first every task was screened read-only: one
Sonnet call per 50 tasks. Anything needing a login, cart, booking, purchase, post, message, personal-data form or
other state change was dropped. That kept 277 of 300 Online-Mind2Web tasks and 142 of 200 Odysseys tasks. From
those, a seeded random sample of 30 per benchmark, stratified by the benchmark's own difficulty level in its own
proportions: Online-Mind2Web 8 easy, 14 medium, 8 hard; Odysseys 7 easy, 7 medium, 16 hard. One Online-Mind2Web
medium task was later removed as unsolvable (see below), leaving 29. The subsets and the screening verdicts are in
[bench/data/](bench/data/).

**Judge.** Each benchmark's own judge prompts, copied verbatim, run through `claude -p` with Claude Sonnet 5.5 (we
have no OpenAI or Gemini key; the official backbones are o4-mini / GPT-6 Luna and gemini-3.1-flash-lite). Both
configs get identical treatment:

- **Steps.** Each browser tool call is one step: the `provenance-browser` command line, or the Claude in Chrome tool
  and its arguments.
- **Observations.** Both official judges see only screenshots, but both tools mostly read pages as text. A
  screenshot-only judge would see almost nothing either agent saw, so each step's tool output text goes in as an
  observation (clipped to 2,000 chars). Every image the agent actually received is attached, up to the last 20.
- **WebJudge.** The per-screenshot relevance filter is skipped. Key points are identified once per task and shared
  by all runs. WebJudge judges only the action history, where official agents' answers appear as an action (Browser
  Use's "done" text). A Claude Code answer is plain text, so it goes in, in full, as the last action.
- **Odysseys.** The final answer is the last step's response, in full.

The agents are Claude Code with Claude Opus 5.5, as above. Both drive the same real Chrome: Provenance Browser
through its extension, Claude in Chrome through its own. Both have WebFetch and WebSearch off, so the browser is
the only way to the web. Each run starts at the task's start URL. Odysseys runs are capped at 100 agent turns and
45 minutes (its paper uses a 100-step budget); Online-Mind2Web at 60 turns and 15 minutes. Pass rates come with
95% Wilson intervals. The paired difference is per task (pb minus cic pass rate), with a task-level bootstrap CI
and a sign test over tasks where the two differ.

| benchmark | Provenance Browser | Claude in Chrome | paired difference (pb − cic) |
|---|---|---|---|
| Online-Mind2Web, 29 tasks × 2 runs | **55/58 = 95%** (86–98%) · 367k tokens · 10.8 calls · 79 s · $0.31 | **52/58 = 90%** (79–95%) · 532k · 20.3 calls · 62 s · $0.52 | +5.2 pts (−3.4 to +17.2), 2 tasks better vs 1 worse, p = 1.0 |
| Odysseys, 30 tasks, 41 runs each | **28/41 = 68%** (53–80%) · rubric 0.87 · 2.95M tokens · 50.9 calls · 382 s · $1.45 | **27/41 = 66%** (51–78%) · rubric 0.81 · 3.20M · 55.3 calls · 325 s · $1.75 | −3.3 pts (−20 to +13), 4 tasks better vs 5 worse, p = 1.0 |

**Result: no measurable difference in success.** On both benchmarks the two tools land within a few points of
each other, and every interval comfortably includes zero. Online-Mind2Web is within three runs (55 vs 52 of 58),
Odysseys leans slightly toward Claude in Chrome. Both Odysseys pass rates are above the paper's best perfect rate, 44.5%
for Opus 4.6, but our subset is read-only and judged by a different model, so the numbers aren't comparable.

What does differ is cost:

- **Online-Mind2Web:** Provenance Browser used 1.4× fewer tokens and about half the tool calls, but was a little
  slower.
- **Odysseys:** close to even overall. Provenance Browser was cheaper on hard tasks (4.6M vs 5.8M tokens) but
  dearer and slower on easy ones (1.6M vs 1.3M tokens, 231 s vs 141 s).

Where the misses came from:

- **Claude in Chrome's site blocklist.** The extension refuses some sites outright ("This site is not allowed due to
  safety restrictions"): reddit.com, patreon.com and amazon.com here. That cost it 5 runs: one Online-Mind2Web task
  twice, two Odysseys tasks three times between them. Provenance Browser has no such list.
- **The 100-turn budget.** It ended 3 of Provenance Browser's hard Odysseys runs and 2 of Claude in Chrome's.
  Claude in Chrome often issues several tool calls in one turn, so it fits more calls into the same budget. A run
  that hits the budget has no final answer and fails every rubric item.
- **A removed task.** Online-Mind2Web m-8ae51035 (shared student rooms in Melbourne on student.com) is out of the
  pool for both tools: the site dropped Australia, so it can't be solved as written. Its runs stay in the log.
- **Manual verdicts.** One Provenance Browser run of h-f2be37a9 is counted as a pass by hand:
  it listed the correct May 2027 events, and the judge failed it only because the site's date filter wasn't shown
  applied. Overridden rows keep the judge's verdict as `judge_ok` and the reason in `manual`.
- **Everything else.** Partial deliverables the rubric doesn't accept: a candidate list the final answer never
  showed, a product page never opened, a video never played. Bot walls and 403s (sierra.com) hit both tools alike.

<details><summary>By level, and how the runs were counted</summary>

| om2w | runs | pass | 95% CI | rubric score | tokens | tool calls | secs |
|---|---|---|---|---|---|---|---|
| pb all | 58 | 55/58 = 95% | 86%-98% | 0.95 | 367,140 | 10.8 | 79 |
| pb easy | 16 | 16/16 = 100% | 81%-100% | 1.00 | 199,554 | 6.2 | 41 |
| pb medium | 26 | 23/26 = 88% | 71%-96% | 0.88 | 387,748 | 11.3 | 104 |
| pb hard | 16 | 16/16 = 100% | 81%-100% | 1.00 | 501,238 | 14.5 | 77 |
| cic all | 58 | 52/58 = 90% | 79%-95% | 0.90 | 531,702 | 20.3 | 62 |
| cic easy | 16 | 12/16 = 75% | 51%-90% | 0.75 | 456,036 | 16.7 | 50 |
| cic medium | 26 | 24/26 = 92% | 76%-98% | 0.92 | 505,734 | 20.5 | 56 |
| cic hard | 16 | 16/16 = 100% | 81%-100% | 1.00 | 649,567 | 23.6 | 83 |

| odysseys | runs | pass | 95% CI | rubric score | tokens | tool calls | secs |
|---|---|---|---|---|---|---|---|
| pb all | 41 | 28/41 = 68% | 53%-80% | 0.87 | 2,951,431 | 50.9 | 382 |
| pb easy | 14 | 12/14 = 86% | 60%-96% | 0.96 | 1,566,351 | 34.2 | 231 |
| pb medium | 11 | 7/11 = 64% | 35%-85% | 0.89 | 2,345,751 | 46.6 | 330 |
| pb hard | 16 | 9/16 = 56% | 33%-77% | 0.77 | 4,579,781 | 68.5 | 549 |
| cic all | 41 | 27/41 = 66% | 51%-78% | 0.81 | 3,204,475 | 55.3 | 325 |
| cic easy | 14 | 7/14 = 50% | 27%-73% | 0.73 | 1,271,824 | 38.6 | 141 |
| cic medium | 11 | 8/11 = 73% | 43%-90% | 0.86 | 1,834,655 | 45.5 | 170 |
| cic hard | 16 | 12/16 = 75% | 51%-90% | 0.84 | 5,837,296 | 76.7 | 592 |

Online-Mind2Web: 2 runs of every task per tool (116 runs; m-8ae51035 is left out, see above). Its judge gives
pass/fail only, so the "rubric score" column is the pass rate. Odysseys: 1 run of all 30 tasks per tool, plus a
second run of 11 easy and medium tasks for both, because the weekly usage cap stopped the second pass. Seven more
second runs, each for only one of the tools, are in the log but left out of the table, so every task has as many
runs per tool on both sides. Two runs spanned a 9-hour system sleep when the Mac ran out of battery mid-run. They
are tagged `ph1-slept` and left out. The Provenance Browser one was rerun; the Claude in Chrome one was an unpaired
second run and was dropped.

</details>

<details><summary>Per task (passes / runs; Odysseys also lists each run's rubric score)</summary>

Online-Mind2Web:

| task | pb pass | cic pass |
|---|---|---|
| e-26810ed9 | 2/2 | 2/2 |
| e-29526b17 | 2/2 | 2/2 |
| e-3ec0f613 | 2/2 | 2/2 |
| e-3f312ae3 | 2/2 | 2/2 |
| e-783ce6a3 | 2/2 | 2/2 |
| e-7b182a50 | 2/2 | 2/2 |
| e-853afd53 | 2/2 | 0/2 |
| e-e7f6cca9 | 2/2 | 0/2 |
| m-04613880 | 2/2 | 2/2 |
| m-07ec4a12 | 2/2 | 2/2 |
| m-2c20d87a | 2/2 | 2/2 |
| m-3adeea76 | 2/2 | 2/2 |
| m-4639a54f | 2/2 | 2/2 |
| m-60cbbbd5 | 2/2 | 2/2 |
| m-6174e5dd | 0/2 | 0/2 |
| m-62c8d970 | 2/2 | 2/2 |
| m-64b76158 | 1/2 | 2/2 |
| m-6b2cfae0 | 2/2 | 2/2 |
| m-b1ce968a | 2/2 | 2/2 |
| m-ba2a469a | 2/2 | 2/2 |
| m-c7c07ec1 | 2/2 | 2/2 |
| h-1c3b747a | 2/2 | 2/2 |
| h-a13e4231 | 2/2 | 2/2 |
| h-b7a9a6b5 | 2/2 | 2/2 |
| h-d02d2368 | 2/2 | 2/2 |
| h-d4fb78b7 | 2/2 | 2/2 |
| h-f158345f | 2/2 | 2/2 |
| h-f2be37a9 | 2/2 ‡ | 2/2 |
| h-f707d765 | 2/2 | 2/2 |

m-8ae51035 is removed (student.com dropped Australia, so the task has no answer on the live site).
‡ One run passed by hand (correct events, filter not shown applied).

Odysseys:

| task | pb pass | cic pass | pb score | cic score |
|---|---|---|---|---|
| e-140960bb | 2/2 | 2/2 | 1.00 1.00 | 1.00 1.00 |
| e-1d395247 | 2/2 | 0/2 | 1.00 1.00 | 0.50 0.50 |
| e-55bd922b | 2/2 | 1/2 | 1.00 1.00 | 1.00 0.75 |
| e-5e09c06a | 2/2 | 2/2 | 1.00 1.00 | 1.00 1.00 |
| e-c8d7c613 | 2/2 | 2/2 | 1.00 1.00 | 1.00 1.00 |
| e-f979f723 | 0/2 | 0/2 | 0.75 0.75 | 0.75 0.75 |
| e-fbcfa176 | 2/2 | 0/2 | 1.00 1.00 | 0.00 0.00 |
| m-0eecee55 | 1/2 | 2/2 | 0.80 1.00 | 1.00 1.00 |
| m-295f11f4 | 1/2 | 0/2 | 0.43 1.00 | 0.29 0.29 |
| m-44f1e021 | 0/1 | 0/1 | 0.71 | 0.86 |
| m-78ddd1aa | 1/1 | 1/1 | 1.00 | 1.00 |
| m-e1aca0ae | 1/1 | 1/1 | 1.00 | 1.00 |
| m-e20742e2 | 1/2 | 2/2 | 0.86 1.00 | 1.00 1.00 |
| m-ec290c1a | 2/2 | 2/2 | 1.00 1.00 | 1.00 1.00 |
| h-03328a94 | 0/1 | 1/1 | 0.86 | 1.00 |
| h-1f90184f | 0/1 | 1/1 | 0.00 | 1.00 |
| h-24705fdf | 1/1 | 1/1 | 1.00 | 1.00 |
| h-2ab5a542 | 1/1 | 1/1 | 1.00 | 1.00 |
| h-304ff89d | 0/1 | 0/1 | 0.17 | 0.00 |
| h-341d7a70 | 1/1 | 1/1 | 1.00 | 1.00 |
| h-4f1f7320 | 1/1 | 1/1 | 1.00 | 1.00 |
| h-543918a5 | 0/1 | 0/1 | 0.50 | 0.83 |
| h-54fdb612 | 0/1 | 0/1 | 0.29 | 0.14 |
| h-8e358ff1 | 0/1 | 0/1 | 0.67 | 0.50 |
| h-a5a6aae5 | 1/1 | 1/1 | 1.00 | 1.00 |
| h-a5d88b69 | 1/1 | 1/1 | 1.00 | 1.00 |
| h-a89f1d8d | 0/1 | 1/1 | 0.86 | 1.00 |
| h-a931f7ba | 1/1 | 1/1 | 1.00 | 1.00 |
| h-adc644f3 | 1/1 | 1/1 | 1.00 | 1.00 |
| h-fe1a5127 | 1/1 | 1/1 | 1.00 | 1.00 |

</details>

**Judge reliability.** The first Odysseys pass clipped the agent's final answer to 1,500 characters in the judge
input, so long deliverables looked incomplete. All 60 first-pass runs were re-judged from their saved transcripts
with the fix (`python3 bench/public_hard.py rejudge-results odysseys ph1 30`). 5 of 60 verdicts flipped: 4 to pass
(2 per tool) and 1 Provenance Browser run to fail. Some of that is plain judge noise, the same order of size as the
differences above.

Online-Mind2Web had a different gap: the judge never saw the final answer. WebJudge judges the action history only,
and our adapter kept only tool calls, so a Claude Code answer (plain text) was dropped. The judge then failed
retrieval runs for "no final answer was given", even when the transcript ended in a clear `ANSWER:` line. The
answer now goes in as the last action, in full. All 130 runs (`ph1` and the `ph2-fix` reruns) were re-judged from
their saved transcripts (`python3 bench/public_hard.py rejudge-results om2w ph1`, then `ph2-fix`). In `ph1`, 13
verdicts flipped: Provenance Browser 4 to pass; Claude in Chrome 8 to pass, 1 to fail. In `ph2-fix`, 3 Provenance
Browser runs flipped to pass. Each re-judged row in bench/results/om2w_runs.jsonl keeps its first verdict as
`old_ok`.

Usage: these runs took the 7-day Claude window from 27% to 44%. That is about 17% (other jobs on the account ran at
the same time, so it is an upper bound), mostly the agents themselves. The judge averaged 12k Sonnet tokens per
Online-Mind2Web run and 245k per Odysseys run.

`python3 bench/run.py run --suite om2w --configs pb,cic --reps 2 --tag T` (or `--suite odysseys`); then
`python3 bench/public_hard.py report om2w T`. Needs `PB_CHROME_HOME` pointing at the daemon the extension is
connected to. `python3 bench/public_hard.py subsets SRC` rebuilds the subsets from the two task files;
`python3 bench/chart_public_hard.py` redraws the graphic from bench/results.

### Independent benchmark: agent-browser-benchmark

[agent-browser-benchmark](https://github.com/umutc/agent-browser-benchmark) by Umut Celik
([write-up](https://umutcelik.com.tr/blog/five-ways-to-drive-a-browser/)) runs Claude Code with Claude Opus 5.5
(effort medium) through five browser tools on 36 local fixture tasks: 22 single-skill probes, 8 realistic tasks,
5 bug hunts and a no-tools baseline. Each answer is checked against what the fixture server actually received. We
added Provenance Browser to their harness as a sixth variant and ran only that one, every tier at their run counts
(134 runs). **The first five rows are their published numbers** (Claude Code 2.1.285, September 2026), copied from
their README. We didn't rerun them. **The last row is our run**, not theirs.

| Variant | Probes solid | Passed (all runs) | Median time | Median input tokens | Fixed context | Cost, 134 runs |
| --- | --- | --- | --- | --- | --- | --- |
| Claude in Chrome | 20/22 | 126/131 | 26 s | 122k | 15.7k | $22.5 |
| Playwright MCP · Chrome | 22/22 | 131/131 | 13 s | 57k | 10.6k | $10.9 |
| Orca browser | 20/22 | 126/131 | 13 s | 33k | 6.4k | $14.9 |
| Safari MCP | 21/22 | 127/131 | 13 s | 38k | 8.5k | $10.7 |
| Playwright MCP · WebKit | 22/22 | 131/131 | 13 s | 57k | 10.6k | $11.6 |
| **Provenance Browser** (our run) | 20/22 | 125/131 | 13 s | 30k | 6.9k | $6.7 |

The columns are defined as in their README. *Probes solid*: passed at least 2 of 3 runs. *Fixed context*: a reply
that uses no tools. *Cost*: Claude Code's list-price `total_cost_usd`. Our row: Provenance Browser 0.3.2, Claude
Code 2.1.337, macOS, December 2026. The agent used the CLI through Bash, with [SKILL.md](src/provenance_browser/SKILL.md)
appended to the system prompt. That's how their harness wires the Orca CLI: Bash limited to `provenance-browser`
commands, in `dontAsk` mode. Every run got a fresh private headless Chromium 153 at 1728×890, the viewport their
Safari, WebKit and Orca lanes ran at. Provenance Browser attached to it with `PROVENANCE_BROWSER_CDP`, because its own
launch is fixed at 1280×900 and the harness rejects anything under 1700 px wide. We ran 2 at a time (they ran 5),
and our medians cover all 131 non-baseline runs (theirs: the parallel phase).

To check for Claude Code version drift, we reran their Playwright MCP · Chrome lane on the baseline (3 runs) and six
probes (once each) with 2.1.337. Fixed context came out at 10.55k vs their 10.62k (−0.6%), and the probes' median
token change was −0.8% (5 of 6 within 1%). The outlier, `k1-controls` at −22%, came from the agent batching two
tool calls into one turn. That Chrome window was 1661 px wide on our display. We allowed this for the drift check
only.

One harness fix: Claude Code 2.1.337 loads `~/.claude/CLAUDE.md` and auto-memory even with
`--setting-sources project`, so the runner now sets `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` and
`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`. We threw out a first full pass made without them: the runner machine's own
CLAUDE.md sent logins to the user's Chrome, and the agent declined the login task 5/5.

The 6 misses, all probes (realistic tasks 40/40, bug hunts 25/25):

- `k1-print` 0/3: there's no print-media emulation. The agent called `window.print()`, which fired the page's
  `beforeprint` handler and revealed the code, but `matchMedia('print')` was false when the page reported it, so the
  checker failed the run. Twice the agent still claimed completion.
- `k1-network` 2 of 3 failed: `network` shows method, status and URL, but no request bodies. It also listed the POST
  as `ERR_ABORTED` even though the server got it. Two runs gave up instead of guessing. The run that passed hooked
  `fetch` and replayed the page in an iframe.
- `k1-cookie` 1 of 3 failed: the agent exported the HttpOnly cookie but wouldn't print it, because the tool marks
  cookie exports as secret.

`k1-responsive` passed 3/3 with no resize command: the agent loaded the page in a 400 px iframe, which the
checker accepts. Every run record is in [bench/results/abb_runs.jsonl](bench/results/abb_runs.jsonl), the drift
runs in [bench/results/abb_drift_runs.jsonl](bench/results/abb_drift_runs.jsonl), and the harness change in
[bench/abb-variant.patch](bench/abb-variant.patch) (applies to umutc/agent-browser-benchmark at `72e9a71`).

## Why it's built this way

| choice | grounded in |
|---|---|
| Compact viewport snapshot, folded link runs | Region4Web [2605.07134](https://arxiv.org/abs/2605.07134), WebChallenger [2606.10423](https://arxiv.org/abs/2606.10423), D2Snap [2508.04412](https://arxiv.org/abs/2508.04412) |
| Diffs after actions, auto-wait | Agent-E [2407.13032](https://arxiv.org/abs/2407.13032), Read More, Think More [2604.01535](https://arxiv.org/abs/2604.01535), Signal-Driven Observation [2606.06708](https://arxiv.org/abs/2606.06708) |
| Local lexical `find`, hints for unnamed icons | Lexical Coupling [2608.21794](https://arxiv.org/abs/2608.21794) |
| Two tools, batched steps | AgentOccam [2410.13825](https://arxiv.org/abs/2410.13825), CodeAct [2402.01030](https://arxiv.org/abs/2402.01030), WALT [2510.01524](https://arxiv.org/abs/2510.01524) |
| Marked vision crops (≤640 px) only on demand | VisualWebArena [2401.13649](https://arxiv.org/abs/2401.13649), SeeAct [2401.01614](https://arxiv.org/abs/2401.01614), Set-of-Mark [2310.11441](https://arxiv.org/abs/2310.11441) |
| Labelled grid over canvases, clicks addressed to a named picture | Axis-Grid scaffold [2509.11548](https://arxiv.org/abs/2509.11548) |
| Pictures kept as handles, fetched again only when asked | Observation masking [2508.21433](https://arxiv.org/abs/2508.21433), SimpAgent [2507.03730](https://arxiv.org/abs/2507.03730) |

## Logins

Anything that needs an account goes through your real Chrome, never the private profile. `login <url>` opens the
page in front in your Chrome for you to sign in; if the extension isn't connected it stops and says how to connect
it (`provenance-browser setup chrome`) instead of falling back. When a page on the private browser hits a sign-in
wall or a password field, the output tells the agent to retry with `--target chrome`. The old behaviour (a visible
private-profile window to sign in once) is still there, but only with an explicit `--target own login <url>`.

## Safety

Captchas are flagged, never solved. Password and payment fields are refused without explicit confirmation. Page
text is treated as data, not instructions. In your Chrome the agent stays in its own tab group, `chrome://` and
extension pages are off limits, and pairing is local-only with a mutual HMAC check
([details](src/provenance_browser/extension/README.md)).

## Several agents at once

Any number of agents can share one machine. Each agent session (Claude Code, Codex, an MCP server process, a
`Browser()` in Python, or `--session` / `PROVENANCE_BROWSER_SESSION`) has its own current tab: commands without
`--tab` only touch tabs that session opened, `open` never navigates another session's tab, and `close` (or
`close --all`) only closes the session's own tabs, never the user's. Daemons from different checkouts, versions or
state folders share the one Chrome extension: the first one owns the extension's port and the others relay through
it, taking over when it exits, so none of them reports the extension as disconnected.

## Configuration

Environment variables, all prefixed `PROVENANCE_BROWSER_`:

| name | default | |
|---|---|---|
| `TARGET` | auto | `chrome`, `own`, or auto (Chrome when the extension is connected); `login` ignores it |
| `HOME` | `~/.provenance-browser` | profile, downloads, screenshots, pairing token, socket |
| `EXT_PORT` | `18765` | extension websocket port; `0` turns the bridge off |
| `GROUP` | `Provenance` | the agent's tab group in Chrome |
| `IDLE` | `1800` | daemon exits after this many idle seconds |
| `VISION` / `VISION_MAX` | `auto` / `640` | vision fallback and crop size |
| `MAX_OUT` | `12000` | output cap, characters |
| `MCP_IMAGES` | `auto` | inline images over MCP: `auto`, `all`, `off` |
| `CDP` | | attach to a Chrome started with `--remote-debugging-port` |

## Development

```sh
pip install -e ".[dev]" && playwright install chromium
python3 -m unittest tests.test_unit tests.test_daemon tests.test_mcp   # fast
python3 -m unittest tests.test_e2e tests.test_extension                # real browser + extension
python3 bench/run.py table --suite hard                                # published results (fixtures are private)
```

## License

MIT
