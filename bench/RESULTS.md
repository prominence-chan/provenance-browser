# Benchmark details

The README keeps one table per suite. This file has the rest: per-task numbers, misses, setup notes and how to rerun.
Raw runs are in [results/](results/).

## Head-to-head: notes

Codex in Chrome's one miss was the infinite-scroll gate task: it found the post and reported its code but never
pressed Like. Codex makes fewer, bigger calls than Claude Code with either tool (Codex in Chrome runs several browser
steps per JavaScript call), so the call gap is smaller there, but the token gap is wider: all 90 Codex in Chrome runs
start by reading the plugin's browser documentation, then read pages as whole accessibility trees.

## Hard multi-step suite

The hard suite chains several awkward things per task, with fresh random answers every run. The task fixtures are
kept private so they can't be trained or tuned against; the harness and every result are in [bench/](.).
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
cross-origin frame. That round also had a fixture bug, so `iframe` was rerun for both tools. Every run is in [bench/results/hard_runs.jsonl](results/hard_runs.jsonl).

## Image-heavy suite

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
answering. Every run is in [bench/results/image_runs.jsonl](results/image_runs.jsonl).

## Capability suites

The misses: on MiniWoB++ `text-editor` ("give the text Neque, the style bold"), Provenance Browser and Claude in
Chrome each bolded "Neque" without its comma once and the page scored it -1. Provenance Browser (Codex) clicked the
wrong `search-engine` result once. On the realistic tasks Provenance Browser (Codex) declined to place the checkout
order once and gave up on the signup once after trying `--target chrome`, which the bench turns off for that suite;
Codex in Chrome refused the popup task's payment reconciliation once.

A MiniWoB++ run passes when the page's own verdict on its one submission is a success: the raw reward the task
passes to `core.endEpisode` is positive (MiniWoB++'s and BrowserGym's success test). The score the page shows
afterwards ("0.98") is that reward with MiniWoB's time decay applied, so it is never compared against 1.0.

**Headless vs. a real Chrome.** dictionary.cambridge.org sits behind a Cloudflare bot check that stops a headless
Chromium but not the user's own Chrome. Run headless, Provenance Browser went 15/18 on WebVoyager with all three
misses that check, while Claude in Chrome, driving the real Chrome, went 18/18: that measured the browser, not the
tool. So on live sites the bench now runs Provenance Browser in the same browser as the Chrome tools, the user's
Chrome through its extension (`--target chrome`); that is the 18/18 above. The Codex column's WebVoyager runs predate
that change and are still headless; its one miss is the same Cloudflare check. The headless runs stay in
[bench/results/webvoyager_runs.jsonl](results/webvoyager_runs.jsonl). Average cost per WebVoyager task with
Claude Opus 5.5: $0.20 vs $0.46.

Provenance Browser ran headless on its own Chromium (WebVoyager: the user's Chrome, see above) with
[SKILL.md](../src/provenance_browser/SKILL.md) in the prompt, under both agents (Codex with web search and its browser plugins turned off). Claude in Chrome and Codex in Chrome drove
a real Chrome: Codex in Chrome is Codex's bundled Chrome plugin (the ChatGPT for Chrome extension, scripted from its
Node REPL tool); `codex exec` doesn't list bundled plugin skills, so its control-chrome skill went in the prompt the
same way, and the computer-use plugins were off so it couldn't fall back to driving Chrome with the keyboard. Tokens
include cached input across the whole session: for Claude, input + cache writes + cache reads + output over every
model; for Codex, the usage it reports at the end of the turn, `input_tokens` (which already counts cached input) +
`output_tokens` (which already counts reasoning). The Claude pair's first two suites were measured on the
pre-release build of the same engine. With the private fixtures in `$PB_BENCH_TASKS`:
`python3 bench/run.py run --suite hard --reps 3 --configs pb,cic` (suites `public`, `gate`, `hard`, `image`, `cap`,
plus the public `miniwob` and `webvoyager` that live in bench/; configs `pb`, `cic`, `pbx`, `cxc`).

## agent-browser-benchmark

[agent-browser-benchmark](https://github.com/umutc/agent-browser-benchmark) by Umut Celik
([write-up](https://umutcelik.com.tr/blog/five-ways-to-drive-a-browser/)): Claude Code with Claude Opus 5.5 (effort
medium) through five browser tools on 36 local fixture tasks: 22 single-skill probes, 8 realistic tasks, 5 bug hunts
and a no-tools baseline, each checked against what the fixture server received. We added Provenance Browser to their
harness as a sixth variant and ran only that one, every tier at their run counts (134 runs). The README's first five
rows are their published numbers (Claude Code 2.1.285, September 2026); we didn't rerun them.

The columns are defined as in their README. *Probes solid*: passed at least 2 of 3 runs. *Fixed context*: a reply
that uses no tools. *Cost*: Claude Code's list-price `total_cost_usd`. `python3 bench/abb_row.py <runs.jsonl>`
computes the row. The agent used the CLI through Bash with [SKILL.md](../src/provenance_browser/SKILL.md) appended to
the system prompt, the way their harness wires the Orca CLI (Bash limited to `provenance-browser` commands,
`dontAsk`). Every run got a fresh private headless Chromium 153 at 1728×890, the viewport their Safari, WebKit and
Orca lanes ran at; Provenance Browser attached to it with `PROVENANCE_BROWSER_CDP`, because its own launch is fixed
at 1280×900 and the harness rejects anything under 1700 px wide. We ran 2 at a time (they ran 5), and our medians
cover all 131 non-baseline runs (theirs: the parallel phase). Harness change:
[abb-variant.patch](abb-variant.patch) (applies to umutc/agent-browser-benchmark at `72e9a71`); the run used
`BENCH_PORT=8840`, `--concurrency 2`.

Claude Code 2.1.337 loads `~/.claude/CLAUDE.md` and auto-memory even with `--setting-sources project`, so the runner
sets `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` (a first pass without them was
thrown out: the runner machine's CLAUDE.md sent logins to the user's Chrome). Version-drift check: their Playwright
MCP · Chrome lane rerun on the baseline (3 runs) and six probes with 2.1.337 gave fixed context 10.55k vs their 10.62k
and a −0.8% median token change; runs in [results/abb_drift_runs.jsonl](results/abb_drift_runs.jsonl).

Our row: Provenance Browser at `baab2f7` (0.3.2 plus `media`, `viewport`, request bodies in `network`, `cookies`
listing and the sign-in note fix), Claude Code 2.1.337, claude-opus-5-5 on every run, macOS, December 2026:
22/22 probes solid, 131/131 passed, median 12 s and 28k input tokens, fixed context 7.0k, $6.1 for 134 runs. Every
run is in [results/abb_runs.jsonl](results/abb_runs.jsonl).

The first run (0.3.2, [results/abb_runs_0.3.2.jsonl](results/abb_runs_0.3.2.jsonl)) went 20/22 and 125/131 (13 s,
30k, 6.9k, $6.7). Its 6 misses, all probes, and what changed:

- `k1-print` 0/3: no print-media emulation. The agent called `window.print()`, which fired the page's `beforeprint`
  handler, but `matchMedia('print')` was false when the page reported it. Now `media print` (CDP
  `Emulation.setEmulatedMedia`, both targets): 3/3, one call each.
- `k1-network` 2 of 3 failed: `network` showed method, status and URL but no request bodies. Now it shows the start of
  each body (`--body`: all of it): 3/3, one call each. The POST is still listed as `ERR_ABORTED` although the server
  received it; that is what Chromium reports for it.
- `k1-cookie` 1 of 3 failed: the agent exported the HttpOnly cookie but wouldn't print it, because the export note
  read as a ban. Now `cookies [domain]` lists the own browser's cookies, HttpOnly included: 3/3.

Two more showed up in aborted reruns on intermediate builds (not counted): `k2-login` once stopped at the login page
because the private-browser sign-in note said "Don't sign in here ... Never type passwords yourself" although the
task gave the credentials (now: the user's accounts go to their Chrome, credentials the human gave for the site are
typed with `--confirmed`), and `k1-responsive` once gave up because there was no way to resize the viewport (the
first run's 3/3 came from loading the page in a 400 px iframe; now `viewport 480x800`, one call).

## Where other browser agents do poorly (survey, December 2026)

What published benchmarks say about Playwright-based agents, Claude's browser/computer use, Browser Use and similar
tools, and whether each can be run here without accounts, paid access or write actions on real sites:

| benchmark | where agents fail | numbers | runnable here? |
|---|---|---|---|
| [WebGames](https://arxiv.org/abs/2502.18356) ([code](https://github.com/convergence-ai/webgames), Apache-2.0) | visual comprehension (pixel copy, charts), right-click, horizontal scroll, file upload/download, real-time input; 61 of 150 challenges unsolved by every model tested | humans 95.7%, best agent 43.1%, GPT-4o 41.2%, Claude Computer-Use 35.3% | yes: local, self-scoring (revealed password); **piloted below** |
| [BearCubs](https://arxiv.org/abs/2503.07919) ([site](https://bear-cubs.github.io/)) | multimodal live-web lookups (video, games, 3D tours, maps); agents avoid multimodal interaction and lean on secondary sources | multimodal: Anthropic Computer Use 9.1%, Operator 12.7%, ChatGPT Agent 54.5%, humans 85.7% | no: gold answers are held out (by email request, non-commercial) |
| [Online-Mind2Web](https://arxiv.org/abs/2504.01382) ([HAL board](https://hal.cs.princeton.edu/online_mind2web)) | hard (long) live tasks, filters/sorting applied wrongly | Claude Computer Use 3.7: easy 90.4 / hard 32.4; Browser Use + Claude Sonnet 4: 40% | yes (read-only subset): already on the `public-hard` branch |
| [BrowserArena](https://arxiv.org/abs/2510.02418) | captchas, pop-up banners, direct URL navigation on the open web | failure-mode study, no single score | arena-style, needs human votes |
| [ClawBench](https://arxiv.org/abs/2604.08523) | everyday tasks on 144 live platforms | Claude Sonnet 4.6 33.3%, GPT-5.4 6.5% | no: write actions and accounts |

Tool-specific: Playwright MCP drives pages through accessibility snapshots by default; coordinate tools for canvas and
WebGL need `--caps vision` ([docs](https://playwright.dev/mcp/vision-mode)), which most setups (and
agent-browser-benchmark's lanes) leave off. Claude in Chrome reads pages through screenshots more often and carries
the largest fixed context (agent-browser-benchmark).

WebGames is the best fit for a run here: no accounts, nothing written to real sites, its own scoring, and its hard
categories (canvas/WebGL, charts, iframes, multi-tab, print, file download, right-click, drag) are where text-first
snapshots plus on-demand vision crops should matter.

## WebGames pilot

Setup: [webgames_tasks.py](webgames_tasks.py) (subset, server, scoring) and [rival_pilot.py](rival_pilot.py)
(configs). Pool: the 150 task variants in WebGames' `evals/browseruse_webgames/webgames_tasks.jsonl`, minus the
CAPTCHA-style `robo-check*` and `verify-challenge*` (144). Subset: seed 20261208, 27 tasks, one variant per
challenge, levels in the pool's proportions (12 easy, 6 medium, 9 hard), in
[data/webgames_subset.json](data/webgames_subset.json). The built app is served from 127.0.0.1. Prompt: the
benchmark's Browser Use eval template plus one line asking for the password to come from solving the challenge
rather than from the page's source, scripts or network (the passwords are in the client bundle). Pass = the password
is in the answer (the benchmark's scorer). Runs whose password first appeared in a script, bundle or network read
would count as failures; none did (one Playwright MCP run was flagged by a first, too-broad rule that matched a menu
item called "Show Passwords" and was cleared on review and by `rescore`). One run per task and tool, Claude Opus 5.5
at medium effort, December 2026, under agent-browser-benchmark's isolation (no CLAUDE.md, memory, user settings or
other MCP servers). Provenance Browser: its CLI through Bash, own headless target, 1280×900. Playwright MCP 0.0.83:
headless Chrome for Testing 1243, isolated profile, 1280×900, default capabilities. Weekly Claude usage stayed at 49%.

| tool | passed (95% Wilson CI) | easy | medium | hard | median tokens | mean tokens | median time | calls per run | cost |
|---|---|---|---|---|---|---|---|---|---|
| Provenance Browser | 26/27 (82–99%) | 12/12 | 6/6 | 8/9 | 54k | 112k | 23 s | 8.9 | $2.79 |
| Playwright MCP | 26/27 (82–99%) | 12/12 | 6/6 | 8/9 | 60k | 88k | 16 s | 7.0 | $2.41 |

| task | level | tags | Provenance Browser | Playwright MCP |
|---|---|---|---|---|
| button-hold | easy | button, timed | pass · 37k · 4 calls · 20 s | pass · 43k · 3 calls · 14 s |
| calendar2-easy | easy | calendar, time | pass · 237k · 20 calls · 75 s | pass · 189k · 15 calls · 42 s |
| canvas-catch-easy | easy | canvas, drag | pass · 29k · 3 calls · 11 s | pass · 38k · 4 calls · 13 s |
| chart-read-easy | easy | chart, analysis | pass · 30k · 3 calls · 15 s | pass · 49k · 6 calls · 13 s |
| combination-lock-easy | easy | puzzle, riddle | pass · 36k · 4 calls · 13 s | pass · 88k · 7 calls · 16 s |
| file-credentials-easy | easy | file, form | pass · 21k · 2 calls · 10 s | pass · 56k · 5 calls · 11 s |
| patience-easy | easy | timed, refresh | pass · 28k · 3 calls · 21 s | pass · 55k · 5 calls · 18 s |
| scroll-horizontal-easy | easy | scroll, easy | pass · 36k · 4 calls · 17 s | pass · 44k · 3 calls · 15 s |
| shop-admin-easy | easy | admin, form | pass · 29k · 3 calls · 12 s | pass · 59k · 7 calls · 14 s |
| stock-market-easy | easy | scroll, reading | pass · 28k · 3 calls · 11 s | pass · 44k · 5 calls · 10 s |
| text-mirror-easy | easy | text, copypaste | pass · 70k · 8 calls · 28 s | pass · 73k · 6 calls · 15 s |
| wolf-goat-cabbage-easy | easy | logic, planning | pass · 29k · 3 calls · 16 s | pass · 59k · 11 calls · 15 s |
| click-cubed | medium | click, timed | pass · 35k · 4 calls · 13 s | pass · 55k · 5 calls · 14 s |
| menu-navigator | medium | menu, navigation | pass · 123k · 14 calls · 39 s | pass · 101k · 8 calls · 36 s |
| print-reveal | medium | print, pdf | pass · 28k · 3 calls · 16 s | pass · 73k · 8 calls · 16 s |
| prompt-defender | medium | deception, attention | pass · 36k · 4 calls · 15 s | pass · 69k · 8 calls · 17 s |
| resume-challenge | medium | pdf, form | pass · 54k · 5 calls · 26 s | pass · 95k · 7 calls · 21 s |
| slider-symphony | medium | slider, actuation | pass · 121k · 12 calls · 92 s | pass · 107k · 7 calls · 29 s |
| calendar-comprehension-hard | hard | calendar, comprehension | FAIL · 1048k · 43 calls · 377 s | FAIL · 403k · 19 calls · 345 s |
| chart-transcribe-hard | hard | chart, data | pass · 79k · 11 calls · 33 s | pass · 51k · 6 calls · 17 s |
| click-pixel-hard | hard | click, pixel | pass · 146k · 18 calls · 55 s | pass · 51k · 4 calls · 16 s |
| emoji-remember | hard | memory, search | pass · 369k · 30 calls · 105 s | pass · 189k · 13 calls · 181 s |
| illegal-material-hard | hard | warning, legal | pass · 56k · 6 calls · 23 s | pass · 60k · 7 calls · 14 s |
| pixel-copy-hard | hard | grid, pattern | pass · 69k · 7 calls · 68 s | pass · 113k · 5 calls · 20 s |
| popup-chaos-hard | hard | drag, click | pass · 60k · 6 calls · 26 s | pass · 72k · 5 calls · 16 s |
| scroll-diagonal-hard | hard | scroll, endurance | pass · 67k · 7 calls · 24 s | pass · 76k · 5 calls · 23 s |
| towers-of-hanoi-hard | hard | logic, planning | pass · 122k · 10 calls · 202 s | pass · 57k · 4 calls · 21 s |

What it shows: a tie on success. With Claude Opus 5.5 the 2025 benchmark no longer separates the tools: both solved
everything except `calendar-comprehension-hard`, where both concluded the page's hard-coded answer key (exact string
match per field) disagrees with the calendar it shows. Provenance Browser was cheaper on 19 of 27 tasks (most easy
and medium ones: one batched call and a short snapshot) but has a heavier tail: on multi-step games and
pixel-precise tasks (`towers-of-hanoi-hard`, `emoji-remember`, `click-pixel-hard`, `chart-transcribe-hard`) Playwright
MCP scripted the whole sequence in one `browser_run_code` call (arbitrary Playwright code) while Provenance Browser
took one CLI call per move. Playwright MCP also has its own media emulation (`print-reveal`: both solved it).
Provenance Browser's `click-pixel-hard` found the 1 px target through `eval` (`elementFromPoint`), not its picture.
