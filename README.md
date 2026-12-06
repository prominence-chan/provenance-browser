<p align="center"><img src="assets/icon.png" width="96" alt="Provenance Browser"></p>

# Provenance Browser

A fast, token-efficient browser harness for AI agents. One persistent daemon keeps a real browser warm. The
**CLI**, a **stdio MCP server** and a **Python API** all drive it and share the same tabs, logins and element refs.

- **Two targets, same commands.** `chrome` is your own logged-in Chrome, through the *Provenance Browser Bridge*
  extension. The agent only works in its own orange tab group. `own` is a private Playwright Chromium with its own
  persistent profile. The default is `chrome` when the extension is connected, otherwise `own`.
- **Text first.** Pages come back as one line per interactive element (`e12 button "Send"`). Runs of plain links
  fold onto one line. After every action you get only what changed (`+` new, `~` changed, `-` gone), and
  `text --grep` returns just the lines you need.
- **Vision only when needed.** If an action fails or changes nothing, `find` misses, or canvas, charts or unnamed
  icons come into view, you get one small crop (640 px or less) with the refs drawn on it. Then act by ref or with
  `@x,y`.
- **Batching.** `batch "open …" "type …" "click …" "text --grep …"` runs several steps in one round trip.
- **Fast.** IPC is newline-delimited JSON over a private Unix socket. A warm round trip takes about 25 µs, and a
  full CLI invocation about 20 ms. The CLI never imports Playwright, urllib or http.
- **Safe defaults.** It flags captchas and never solves them. It refuses to type into password and payment fields
  without explicit confirmation. Page text is treated as data. In your Chrome, `chrome://`, extension and Web Store
  pages are off limits, and pairing is local-only with a mutual HMAC check.

## Install

```sh
pip install -e .                    # or: pip install .  (Python 3.9+, no required dependencies)
pip install playwright && playwright install chromium   # for the private `own` browser
provenance-browser setup chrome     # optional, once: connect your own Chrome (one Approve click)
```

## Use it

```sh
provenance-browser open en.wikipedia.org
provenance-browser type 'find=search box' 'Ada Lovelace' --submit
provenance-browser text --grep "born|died"
provenance-browser batch "open news.ycombinator.com" "click 'find=new'" "snapshot"
provenance-browser help all         # every command and flag
```

Targets accept a ref (`e12`), `find=<words>` (the best match), `text=<visible text>`, a CSS selector, or `@x,y`
(pixels in the last picture this tab returned).

## Agent clients (MCP)

```sh
provenance-browser setup                 # prints the config for each client and whether it's wired
provenance-browser setup claude          # Claude Code (claude mcp add --scope user …, or ~/.claude.json)
provenance-browser setup codex           # Codex       (~/.codex/config.toml, [mcp_servers.provenance-browser])
provenance-browser setup provenance      # Provenance  (~/.provenance/config.toml)
provenance-browser setup all --skill     # all three, plus SKILL.md in each client's skills folder
```

The MCP server (`provenance-browser mcp`) exposes two tools using the CLI's syntax: `browser`
(`{"cmd": "click find=send"}`) and `browser_batch` (`{"steps": [...]}`). Measured with `tiktoken cl100k_base`, the
entire MCP surface (`tools/list` + `initialize.instructions`) is **491 tokens** (1,643 bytes). Screenshots and strong
vision crops come back as image content. Every call goes to the same daemon as the CLI, so an agent can mix both.

For agents with a shell, the CLI plus [SKILL.md](SKILL.md) (44-token frontmatter, 582 tokens full; `help` is 353
tokens) is leaner still: no MCP schema sits in context until the skill is invoked.

## Design & measurements

Each design choice is grounded in browser-agent research and head-to-head measurements (Claude Opus 5.5, `claude -p`):

- **Compact viewport AX/DOM snapshot + link folding.** Full DOMs run 10k–100k tokens and hurt weaker models; viewport
  scoping, folded lists, and compact element lines cut observation size without losing recall (Region4Web
  [arXiv:2605.07134](https://arxiv.org/abs/2605.07134), WebChallenger
  [arXiv:2606.10423](https://arxiv.org/abs/2606.10423), D2Snap [arXiv:2508.04412](https://arxiv.org/abs/2508.04412)).
- **Incremental diffs + auto-wait.** Printing only `+`/`~`/`-` changes after actions and waiting for client-side
  navigation/loading avoids full re-snapshots and extra confirmation turns (Agent-E
  [arXiv:2407.13032](https://arxiv.org/abs/2407.13032), Read More, Think More
  [arXiv:2604.01535](https://arxiv.org/abs/2604.01535), Signal-Driven Observation
  [arXiv:2606.06708](https://arxiv.org/abs/2606.06708)).
- **Local lexical `find` + unnamed-control hints.** BM25/lexical matching beats embeddings at top-1 on Mind2Web except
  on unlabeled icons, so unnamed controls inherit hints from nearby text, `data-icon`, or `<use href>` (Lexical
  Coupling [arXiv:2608.21794](https://arxiv.org/abs/2608.21794)).
- **Minimal tool surface + action batching.** Fewer tools and compound batched actions cut total calls, which dominate
  billable tokens when every turn re-reads the prompt base (AgentOccam
  [arXiv:2410.13825](https://arxiv.org/abs/2410.13825), CodeAct [arXiv:2402.01030](https://arxiv.org/abs/2402.01030),
  WALT [arXiv:2510.01524](https://arxiv.org/abs/2510.01524)).
- **On-demand Set-of-Mark vision crop (<= 640 px JPEG).** Text/refs handle standard DOMs more reliably than
  screenshots alone; marked crops trigger only on errors, no-ops, canvas/charts, or unnamed controls (VisualWebArena
  [arXiv:2401.13649](https://arxiv.org/abs/2401.13649), SeeAct [arXiv:2401.01614](https://arxiv.org/abs/2401.01614),
  Set-of-Mark [arXiv:2310.11441](https://arxiv.org/abs/2310.11441)).

Measured head-to-head against Claude in Chrome (same model and tasks, own headless target vs real Chrome):

| suite | tasks | Provenance Browser | Claude in Chrome | ratio |
|---|---|---|---|---|
| 5 public-site tasks (wiki, pydocs, GitHub release, forms, dynamic controls) | 15 runs each | 15/15 · 101k tok · 3.1 calls | 15/15 · 369k tok · 13.2 calls | **3.6× fewer tokens** |
| 11-category no-regression gate (canvas, images, unnamed icons, shadow DOM, cross-origin iframes, custom pickers, DnD, hover menus, infinite scroll, modals, failure retry) | 33 runs each | 33/33 · 136k tok · 4.6 calls | 33/33 · 356k tok · 13.8 calls | **2.6× fewer tokens** |

## Python

```python
from provenance_browser import Browser
with Browser(target="own") as b:
    print(b("open", "example.com"))
    print(b("click", "find=more information"))
```

## Layout

```
src/provenance_browser/
  cli.py                thin client: flag parsing, one socket round trip, print (hot path imports only stdlib)
  client.py             find/start the daemon, one-shot and persistent connections, restart on code change
  daemon.py             persistent server: Unix-socket IPC, Hub (target routing, batch), idle exit
  snapshot.py           compact element lines, link folding, incremental diff, fuzzy find, text --grep
  vision.py             annotated crop fallback, @x,y mapping
  actions.py            shared command logic for both targets (resolve refs, act, report changes, check, drag, …)
  playwright_backend.py private Chromium (persistent profile, headed login, --cdp attach)
  chrome_bridge.py      stdlib websocket server for the extension + the ChromeTarget (tab-group scoped)
  pairing.py            token file, one-time pairing window, extension detection
  chrome_setup.py       Load unpacked / Web Store install, policy profile, zero-paste pairing
  mcp_server.py         stdio MCP server (JSON-RPC 2.0, stdlib)
  integrations.py       `setup` for Claude Code, Codex, Provenance (+ SKILL.md)
  extension/            the Provenance Browser Bridge (MV3; `extension/` at the repo root links here)
```

## Configuration

Every setting is an environment variable `PROVENANCE_BROWSER_<NAME>`. The legacy `BROWSER_PY_<NAME>` spelling is
accepted too.

| name | default | meaning |
|---|---|---|
| `HOME` | `~/.provenance-browser` | state: profile, downloads, screenshots, pairing token, daemon socket |
| `TARGET` | auto | `chrome`, `own` or auto |
| `EXT_PORT` | `18765` | the extension's localhost websocket port (`0` turns the bridge off) |
| `GROUP` | `Provenance` | the agent's tab group title in Chrome |
| `IDLE` | `1800` | the daemon exits after this many idle seconds (not while the extension is connected) |
| `VISION` / `VISION_MAX` | `auto` / `640` | the vision fallback and its crop size |
| `MAX_OUT` | `12000` | output cap in characters |
| `MCP_IMAGES` | `auto` | `auto`: screenshots and strong crops are inlined; `all` or `off` |
| `CDP` | none | drive a Chrome started with `--remote-debugging-port` instead |

## Chrome extension

[extension/README.md](extension/README.md) covers setup, the pairing security model and the install options.
The manifest `"key"` pins the extension ID, so updates and folder moves never break pairing. To regenerate the
icons from a square source, run `python3 scripts/make_icons.py <icon.png>`.

## Tests

```sh
python3 -m unittest tests.test_unit tests.test_daemon tests.test_mcp   # fast: no browser needed except test_mcp
python3 -m unittest tests.test_e2e tests.test_extension                # Playwright: own target + the real extension
```

## License

MIT
