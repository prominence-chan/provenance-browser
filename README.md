<div align="center">

<img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks.svg" alt="Tokens and tool calls per run, regular gate and hard multi-step: Provenance Browser vs Claude in Chrome (Claude Opus 5.5) and vs Codex in Chrome (GPT-6.2-Sol)" width="100%">

# Provenance Browser

Fast, low-token browser tool for AI agents — CLI, MCP server, Python API, and Chrome extension.

[![CI](https://github.com/yufanwang07/provenance-browser/actions/workflows/ci.yml/badge.svg)](https://github.com/yufanwang07/provenance-browser/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/provenance-browser?color=f07a1a&cacheSeconds=3600)](https://pypi.org/project/provenance-browser/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-stdio-1d2330)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-8a94a6)](LICENSE)

</div>

Drives either your own logged-in Chrome (inside a dedicated tab group) or a private headless Chromium, backed by one warm daemon shared across CLI, MCP, and Python.

Instead of full-page screenshots or raw DOM dumps, pages are turned into short text snapshots with element refs (`e12`), and actions return only what changed. Cropped screenshots are sent only when text isn't enough.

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

## Install

```sh
pip install "provenance-browser[own]" && playwright install chromium
provenance-browser setup all --prefer  # Claude Code, Codex, Provenance, agy, Gemini CLI, Cursor
provenance-browser setup chrome        # optional: connect to your real Chrome
```

`setup all` wires the MCP server into each installed client (or pass names like `setup claude codex`). `--prefer` also installs [SKILL.md](src/provenance_browser/SKILL.md), adds a short preference note to client instructions, and disables competing built-in browser tools where supported (backing up edited configs to `.bak`; preview with `--dry-run`).

## Usage

```sh
provenance-browser open news.ycombinator.com
provenance-browser click find=new
provenance-browser find "comments"
provenance-browser screenshot --region 0,0,800,400
```

Targets can be refs (`e12`), `find=<words>`, `text=<visible text>`, CSS selectors, or `shot#3@x,y` on a crop. Run `provenance-browser help all` for every command.

- **MCP**: `provenance-browser mcp` exposes two tools (`browser`, `browser_batch`, ~550 tokens total).
- **CLI + Skill**: shell agents can skip MCP and load [SKILL.md](src/provenance_browser/SKILL.md) (~770 tokens).
- **Python**:

```python
from provenance_browser import Browser
with Browser(target="own") as b:
    print(b("open", "example.com"))
```

## Benchmarks

### Public hard benchmarks

Three public benchmarks run head-to-head against Claude in Chrome (Claude Code with Opus 5.5, same Chrome): [Online-Mind2Web](https://github.com/OSU-NLP-Group/Online-Mind2Web) (live web, 28 tasks × 2), [Odysseys](https://github.com/ljang0/Odysseys) (live web, 29 long-horizon tasks, 35 runs), and [WebGames](https://github.com/convergence-ai/webgames) (local browser challenges, 27 tasks).

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-public-hard.svg" alt="Online-Mind2Web, Odysseys and WebGames, Provenance Browser vs Claude in Chrome: pass rate with 95% interval, paired difference, tokens, dollars and time per run" width="100%"></p>

| benchmark | Provenance Browser | Claude in Chrome | paired difference |
|---|---|---|---|
| Online-Mind2Web (28 tasks × 2) | 52/56 = 93% · 334k tok · $0.30 · 47 s | 48/56 = 86% · 530k tok · $0.52 · 61 s | +7.1 pts (−7.1 to +21.4) |
| Odysseys (29 tasks, 35 runs) | 27/35 = 77% · 2.45M tok · $1.30 · 249 s | 24/35 = 69% · 3.00M tok · $1.69 · 263 s | +1.7 pts (−17.2 to +20.7) |
| WebGames (27 tasks × 1) | 26/27 = 96% · 83k tok · $0.08 · 39 s | 22/27 = 81% · 241k tok · $0.19 · 52 s | +14.8 pts (+3.7 to +29.6) |

### agent-browser-benchmark

[agent-browser-benchmark](https://github.com/umutc/agent-browser-benchmark) (Claude Code + Opus 5.5 on 20 local probes, realistic tasks, and bug hunts; 125 runs per harness).

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-abb.svg" alt="agent-browser-benchmark, Provenance Browser vs Claude in Chrome, Playwright MCP on Chrome and WebKit, Orca and Safari MCP" width="100%"></p>

| Variant | Probes solid | Passed | Median time | Median input tokens | Fixed context | Total cost |
| --- | --- | --- | --- | --- | --- | --- |
| **Provenance Browser** | 20/20 | 125/125 | 13 s | **29k** | 6.9k | **$6.1** |
| Claude in Chrome | 19/20 | 122/125 | 26 s | 121k | 15.7k | $21.4 |
| Playwright MCP · Chrome | 20/20 | 125/125 | 13 s | 57k | 10.6k | $10.6 |
| Orca browser | 19/20 | 123/125 | 13 s | 33k | 6.4k | $14.3 |
| Safari MCP | 19/20 | 121/125 | 13 s | 38k | 8.5k | $10.2 |
| Playwright MCP · WebKit | 20/20 | 125/125 | 14 s | 57k | 10.6k | $11.1 |

### Core & capability suites

Head-to-head against Claude in Chrome (Opus 5.5) and Codex in Chrome (GPT-6.2-Sol, medium) across public sites, capability gates, hard multi-step/image fixtures, [MiniWoB++](https://github.com/Farama-Foundation/miniwob-plusplus), and [WebVoyager](https://github.com/MinorJerry/WebVoyager) (3 runs/task).

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-full.svg" alt="Tokens and tool calls per run for every suite: public sites, capability gate, hard multi-step, image-heavy" width="100%"></p>

| suite | Provenance Browser (Claude) | Claude in Chrome | saving | Provenance Browser (Codex) | Codex in Chrome | saving |
|---|---|---|---|---|---|---|
| Public sites (5 tasks) | 15/15 · 101k · 20 s | 15/15 · 369k · 39 s | **3.6×** | 15/15 · 75k · 16 s | 15/15 · 260k · 27 s | **3.5×** |
| Capability gate (11 tasks) | 33/33 · 136k · 20 s | 33/33 · 356k · 46 s | **2.6×** | 33/33 · 77k · 17 s | 32/33 · 259k · 28 s | **3.4×** |
| Hard multi-step (7 tasks) | 21/21 · 220k · 30 s | 21/21 · 574k · 69 s | **2.6×** | 21/21 · 107k · 22 s | 21/21 · 375k · 34 s | **3.5×** |
| Image-heavy (7 tasks) | 21/21 · 218k · 30 s | 21/21 · 393k · 50 s | **1.8×** | 21/21 · 81k · 22 s | 21/21 · 219k · 30 s | **2.7×** |
| MiniWoB++ (12 tasks) | 35/36 · 166k · 26 s | 35/36 · 385k · 52 s | **2.3×** | 35/36 · 124k · 22 s | 36/36 · 281k · 28 s | **2.3×** |
| WebVoyager (6 tasks, live) | 18/18 · 156k · 26 s | 18/18 · 391k · 62 s | **2.5×** | 18/18 · 130k · 35 s | 18/18 · 327k · 30 s | **2.5×** |
| Realistic tasks (10, private) | 30/30 · 278k · 48 s | 30/30 · 716k · 99 s | **2.6×** | 28/30 · 151k · 25 s | 29/30 · 401k · 37 s | **2.7×** |

Full breakdown, methodology, and per-task tables: [bench/RESULTS.md](https://github.com/yufanwang07/provenance-browser/blob/benchmarks/bench/RESULTS.md) (all benchmark scripts and raw logs live on the [`benchmarks`](https://github.com/yufanwang07/provenance-browser/tree/benchmarks) branch).

## Logins & safety

- **Logins**: authenticated sites always use your real Chrome (`login <url>` opens a tab there for you to sign in); the private profile never holds your logins.
- **Safety**: captchas are flagged, never solved; password/payment fields require explicit confirmation; the Chrome extension stays in its own tab group, blocks `chrome://` and extension pages, and pairs locally with mutual HMAC ([details](src/provenance_browser/extension/README.md)).

## Configuration

All environment variables are prefixed `PROVENANCE_BROWSER_`:

| name | default | description |
|---|---|---|
| `TARGET` | `auto` | `chrome`, `own`, or `auto` (Chrome when connected) |
| `HOME` | `~/.provenance-browser` | profile, downloads, screenshots, pairing token, socket |
| `EXT_PORT` | `18765` | extension websocket port (`0` disables bridge) |
| `GROUP` | `Provenance` | Chrome tab group name |
| `IDLE` | `1800` | daemon idle timeout (seconds) |
| `VISION` / `VISION_MAX` | `auto` / `640` | vision fallback and crop size |
| `MAX_OUT` | `12000` | output character cap |
| `MCP_IMAGES` | `auto` | inline images over MCP (`auto`, `all`, `off`) |
| `CDP` | | attach to a Chrome started with `--remote-debugging-port` |

## Development

```sh
pip install -e ".[dev]" && playwright install chromium
python3 -m unittest tests.test_unit tests.test_daemon tests.test_mcp   # fast
python3 -m unittest tests.test_e2e tests.test_extension                # real browser + extension
```

MIT.
