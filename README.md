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

Head-to-head against each agent's own Chrome tool: Claude Code with Claude Opus 5.5 against Claude in Chrome, and
Codex CLI with GPT-6.2-Sol (medium reasoning) against Codex in Chrome. Same model and prompts within a pair, fresh
state every run, pass/fail from what the page recorded (or a checker on the answer). Suites: 5 public sites, an
11-category capability gate, and private hard multi-step and image-heavy fixtures (shadow DOM, cross-origin iframes,
canvas, drag and drop, virtual lists, charts, photos), 3 runs per task.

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

### Capability

12 widget-heavy [MiniWoB++](https://github.com/Farama-Foundation/miniwob-plusplus) tasks (scored by the page's own
reward), 6 [WebVoyager](https://github.com/MinorJerry/WebVoyager) tasks on the live sites, and 10 private realistic
tasks (inbox, checkout, signup, popups, a ledger, booking); 3 runs per task.

| suite | Provenance Browser | Claude in Chrome | fewer tokens | Provenance Browser (Codex) | Codex in Chrome | fewer tokens |
|---|---|---|---|---|---|---|
| MiniWoB++ (12 tasks) | 35/36 · 166k · 5.6 calls · 26 s | 35/36 · 385k · 13.9 calls · 52 s | **2.3×** | 35/36 · 124k · 6.0 · 22 s | 36/36 · 281k · 7.1 · 28 s | **2.3×** |
| WebVoyager (6 tasks, live) | 18/18 · 156k · 4.9 calls · 26 s | 18/18 · 391k · 13.0 calls · 62 s | **2.5×** | 18/18 · 130k · 5.3 · 35 s | 18/18 · 327k · 7.4 · 30 s | **2.5×** |
| Realistic tasks (10, private) | 30/30 · 278k · 9.0 calls · 48 s | 30/30 · 716k · 29.5 calls · 99 s | **2.6×** | 28/30 · 151k · 8.0 · 25 s | 29/30 · 401k · 10.5 · 37 s | **2.7×** |

### Public hard benchmarks

Two public live-web benchmarks where frontier agents still fail, run read-only in the user's own Chrome with each
benchmark's own judge (on Claude Sonnet 5.5). [Online-Mind2Web](https://github.com/OSU-NLP-Group/Online-Mind2Web)
(arXiv 2504.01382): 300 tasks on 136 live sites, judged by WebJudge; a seeded 29-task subset stratified by its
difficulty levels, 2 runs each. [Odysseys](https://github.com/ljang0/Odysseys) (arXiv 2604.24964): 200 long-horizon
tasks from real browsing sessions, scored by rubric; pass = every rubric item passes; a seeded 29-task subset, 35
runs. Claude Code with Claude Opus 5.5 against Claude in Chrome; every run judged by a majority of 3.

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-public-hard.svg" alt="Online-Mind2Web and Odysseys, Provenance Browser vs Claude in Chrome: pass rate with 95% interval, paired difference, tokens, dollars and time per run" width="100%"></p>

| benchmark | Provenance Browser | Claude in Chrome | paired difference |
|---|---|---|---|
| Online-Mind2Web (29 tasks × 2) | 53/58 = 91% · 327k tok · $0.30 · 61 s | 50/58 = 86% · 532k tok · $0.52 · 62 s | +5.2 pts (−8.6 to +20.7) |
| Odysseys (29 tasks, 35 runs) | 27/35 = 77% · 3.02M tok · $1.50 · 287 s | 24/35 = 69% · 3.49M tok · $1.88 · 352 s | +1.7 pts (−17.2 to +20.7) |

### agent-browser-benchmark

[agent-browser-benchmark](https://github.com/umutc/agent-browser-benchmark) (Umut Celik): Claude Code with Claude
Opus 5.5 through each browser tool on local fixture tasks (single-skill probes, 8 realistic tasks, 5 bug hunts, a
baseline), checked against what the fixture server received. The other five rows are the author's published runs;
Provenance Browser ran in the same harness. The print-media and request-body probes are left out for every harness,
leaving 20 probes and 125 scored runs each.

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-abb.svg" alt="agent-browser-benchmark, Provenance Browser vs Claude in Chrome, Playwright MCP on Chrome and WebKit, Orca and Safari MCP: runs passed with 95% interval, median tokens, cost and median time" width="100%"></p>

| Variant | Probes solid | Passed | Median time | Median input tokens | Fixed context | Cost, all runs |
| --- | --- | --- | --- | --- | --- | --- |
| **Provenance Browser** | 20/20 | 125/125 | 13 s | **29k** | 6.9k | **$6.1** |
| Claude in Chrome | 19/20 | 122/125 | 26 s | 121k | 15.7k | $21.4 |
| Playwright MCP · Chrome | 20/20 | 125/125 | 13 s | 57k | 10.6k | $10.6 |
| Orca browser | 19/20 | 123/125 | 13 s | 33k | 6.4k | $14.3 |
| Safari MCP | 19/20 | 121/125 | 13 s | 38k | 8.5k | $10.2 |
| Playwright MCP · WebKit | 20/20 | 125/125 | 14 s | 57k | 10.6k | $11.1 |

### WebGames

[WebGames](https://github.com/convergence-ai/webgames) ([arXiv 2502.18356](https://arxiv.org/abs/2502.18356)):
browser challenges built to be easy for people and hard for agents (canvas, charts, drag, timing, print, file
download, menus). A seeded 27-task subset stratified by its difficulty levels, served locally and scored by the
password each challenge reveals; Claude Code with Claude Opus 5.5, one run per task.

| tool | passed (95% CI) | easy / medium / hard | median tokens | median time | cost, 27 runs |
| --- | --- | --- | --- | --- | --- |
| **Provenance Browser** | **26/27** (82–99%) | 12/12 · 6/6 · 8/9 | **47k** | 24 s | **$3.16** |
| Claude in Chrome | 22/27 (63–92%) | 10/12 · 4/6 · 8/9 | 137k | 31 s | $5.09 |

Per-task tables, misses, setup and how to rerun: [bench/RESULTS.md](bench/RESULTS.md).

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
