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
Chromium but not the user's own Chrome. Run headless, Provenance Browser went 15/18 on WebVoyager (Codex: 17/18),
every miss that check, while the Chrome tools, driving the real Chrome, went 18/18: that measured the browser, not
the tool. So on live sites the bench runs Provenance Browser in the same browser as the Chrome tools, the user's
Chrome through its extension (`--target chrome`): 18/18 under both agents. The headless runs stay in
[results/webvoyager_runs.jsonl](results/webvoyager_runs.jsonl). Average cost per WebVoyager task with Claude Opus
5.5: $0.20 vs $0.46.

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
plus the public `miniwob`, `webvoyager`, `om2w` and `odysseys` that live in bench/; configs `pb`, `cic`, `pbx`, `cxc`).

## Public hard benchmarks (Online-Mind2Web, Odysseys)

Our own suites tie on success (every config is near 100%), so the open question is whether Provenance Browser
changes the success rate where frontier agents actually fail. Two public live-web benchmarks, chosen because they
were the fastest to run unattended: public task files, an LLM judge with a published prompt, and no accounts.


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
[data/](data/).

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
- **Votes.** The runs below were judged once each. Later runs are judged three times by the same judge on the same
  input (each Odysseys rubric item too), the majority counts, and every verdict is kept in `judge_votes`.

The agents are Claude Code with Claude Opus 5.5, as above. Both drive the same real Chrome: Provenance Browser
through its extension, Claude in Chrome through its own. Both have WebFetch and WebSearch off, so the browser is
the only way to the web. Each run starts at the task's start URL. Background tasks are off for both
(CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1, Monitor disallowed): in headless `claude -p` a command the agent backgrounds
before ending its turn can end the run with no answer, which cost both runs of one Provenance Browser task in a
later, stopped rerun. The runs below predate the switch; background calls came up three times in them (2 pb, 1 cic)
and each run still ended with an answer. Odysseys runs are capped at 100 agent turns and
45 minutes (its paper uses a 100-step budget); Online-Mind2Web at 60 turns and 15 minutes. Pass rates come with
95% Wilson intervals. The paired difference is per task (pb minus cic pass rate), with a task-level bootstrap CI
and a sign test over tasks where the two differ.

| benchmark | Provenance Browser | Claude in Chrome | paired difference (pb − cic) |
|---|---|---|---|
| Online-Mind2Web, 29 tasks × 2 runs | **54/58 = 93%** (84–97%) · 367k tokens · 10.8 calls · 79 s · $0.31 | **52/58 = 90%** (79–95%) · 532k · 20.3 calls · 62 s · $0.52 | +3.4 pts (−5.2 to +15.5), 2 tasks better vs 2 worse, p = 1.0 |
| Odysseys, 30 tasks, 41 runs each | **28/41 = 68%** (53–80%) · rubric 0.87 · 2.95M tokens · 50.9 calls · 382 s · $1.45 | **27/41 = 66%** (51–78%) · rubric 0.81 · 3.20M · 55.3 calls · 325 s · $1.75 | −3.3 pts (−20 to +13), 4 tasks better vs 5 worse, p = 1.0 |

**Result: no measurable difference in success.** On both benchmarks the two tools land within a few points of
each other, and every interval comfortably includes zero. Online-Mind2Web is within two runs (54 vs 52 of 58),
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
- **Everything else.** Partial deliverables the rubric doesn't accept: a candidate list the final answer never
  showed, a product page never opened, a video never played. Bot walls and 403s (sierra.com) hit both tools alike.

### By level, and how the runs were counted

| om2w | runs | pass | 95% CI | rubric score | tokens | tool calls | secs |
|---|---|---|---|---|---|---|---|
| pb all | 58 | 54/58 = 93% | 84%-97% | 0.93 | 367,140 | 10.8 | 79 |
| pb easy | 16 | 16/16 = 100% | 81%-100% | 1.00 | 199,554 | 6.2 | 41 |
| pb medium | 26 | 23/26 = 88% | 71%-96% | 0.88 | 387,748 | 11.3 | 104 |
| pb hard | 16 | 15/16 = 94% | 72%-99% | 0.94 | 501,238 | 14.5 | 77 |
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


### Per task (passes / runs; Odysseys also lists each run's rubric score)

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
| h-f2be37a9 | 1/2 | 2/2 |
| h-f707d765 | 2/2 | 2/2 |

m-8ae51035 is removed (student.com dropped Australia, so the task has no answer on the live site).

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
Browser runs flipped to pass. Each re-judged row in [results/om2w_runs.jsonl](results/om2w_runs.jsonl) keeps its first verdict as
`old_ok`.

Usage: these runs took the 7-day Claude window from 27% to 44%. That is about 17% (other jobs on the account ran at
the same time, so it is an upper bound), mostly the agents themselves. The judge averaged 12k Sonnet tokens per
Online-Mind2Web run and 245k per Odysseys run.

`python3 bench/run.py run --suite om2w --configs pb,cic --reps 2 --tag T` (or `--suite odysseys`); then
`python3 bench/public_hard.py report om2w T`. Needs `PB_CHROME_HOME` pointing at the daemon the extension is
connected to. `python3 bench/public_hard.py subsets SRC` rebuilds the subsets from the two task files;
`python3 bench/chart_public_hard.py` redraws the graphic from bench/results.

## agent-browser-benchmark

[agent-browser-benchmark](https://github.com/umutc/agent-browser-benchmark) by Umut Celik
([write-up](https://umutcelik.com.tr/blog/five-ways-to-drive-a-browser/)): Claude Code with Claude Opus 5.5 (effort
medium) through five browser tools on 36 local fixture tasks: 22 single-skill probes, 8 realistic tasks, 5 bug hunts
and a no-tools baseline, each checked against what the fixture server received. We added Provenance Browser to their
harness as a sixth variant and ran only that one, every tier at their run counts (134 runs). The other five rows are
recomputed from their published runs (`results/main/runs.jsonl`, Claude Code 2.1.285, September 2026; the fields used
are copied to [results/abb_published_runs.jsonl](results/abb_published_runs.jsonl)); we didn't rerun them.

**Scope.** Two probes are left out for every harness: `k1-print` (print-media emulation) and `k1-network` (reading a
request body from the network log). Neither is something Provenance Browser is meant to do. That leaves 20 probes
and 125 scored runs per harness. With all 22 probes, `python3 bench/abb_row.py` reproduces their published table
exactly (set `EXCLUDE` to empty).

The columns are defined as in their README. *Probes solid*: passed at least 2 of 3 runs. *Passed*: probes, realistic
tasks and bug hunts. *Median time and tokens*: non-baseline runs that ran in parallel (their report's rule; all of
ours ran 2 at a time). *Fixed context*: a reply that uses no tools. *Cost*: Claude Code's list-price
`total_cost_usd` over every run. `python3 bench/abb_row.py` prints every row; `python3 bench/chart_abb.py` draws the
graphic.

| Variant | Probes solid | Passed | Median time | Median input tokens | Fixed context | Cost | Failed runs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Claude in Chrome | 19/20 | 122/125 | 26 s | 121k | 15.7k | $21.4 | `k1-cookie` ×3 |
| Playwright MCP · Chrome | 20/20 | 125/125 | 13 s | 57k | 10.6k | $10.6 | |
| Orca browser | 19/20 | 123/125 | 13 s | 33k | 6.4k | $14.3 | `k1-dialogs` ×2 |
| Safari MCP | 19/20 | 121/125 | 13 s | 38k | 8.5k | $10.2 | `k1-dialogs` ×3, `k2-kanban` ×1 |
| Playwright MCP · WebKit | 20/20 | 125/125 | 14 s | 57k | 10.6k | $11.1 | |
| Provenance Browser | 20/20 | 125/125 | 13 s | 29k | 6.9k | $6.1 | |

**Our row.** Provenance Browser 0.3.2, Claude Code 2.1.337, claude-opus-5-5 on every run, macOS, December 2026:
the first full run ([results/abb_runs_0.3.2.jsonl](results/abb_runs_0.3.2.jsonl)) with its three `k1-cookie` runs
replaced. In that run one `k1-cookie` run failed: the agent exported the HttpOnly cookie but wouldn't print it,
because the export said "secrets: don't print or share this file". That warning is gone, and `cookies [domain]` now
lists the own browser's cookies, HttpOnly included; the probe was rerun 3 times on that build (3/3, one call each).
The merged file is [results/abb_runs.jsonl](results/abb_runs.jsonl) (the replaced rows carry `from`). A later full
rerun on a build with print-media emulation, request bodies and a viewport command
([results/abb_runs_rerun.jsonl](results/abb_runs_rerun.jsonl)) isn't used: those features were dropped again.
Their `k1-cookie` runs mix models (the API's cyber safeguard refused 12 of their 15 runs on Opus 5.5, which were
re-run on `claude-opus-5`, see their README); ours are all Opus 5.5.

**Setup.** The agent used the CLI through Bash with [SKILL.md](../src/provenance_browser/SKILL.md) appended to the
system prompt, the way their harness wires the Orca CLI (Bash limited to `provenance-browser` commands, `dontAsk`).
Every run got a fresh private headless Chromium 153 at 1728×890, the viewport their Safari, WebKit and Orca lanes ran
at; Provenance Browser attached to it with `PROVENANCE_BROWSER_CDP`, because its own launch is fixed at 1280×900 and
the harness rejects anything under 1700 px wide. Harness change: [abb-variant.patch](abb-variant.patch) (applies to
umutc/agent-browser-benchmark at `72e9a71`); the run used `BENCH_PORT=8840`, `--concurrency 2`.

Claude Code 2.1.337 loads `~/.claude/CLAUDE.md` and auto-memory even with `--setting-sources project`, so the runner
sets `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` (a first pass without them was
thrown out: the runner machine's CLAUDE.md sent logins to the user's Chrome). Version-drift check: their Playwright
MCP · Chrome lane rerun on the baseline (3 runs) and six probes with 2.1.337 gave fixed context 10.55k vs their 10.62k
and a −0.8% median token change; runs in [results/abb_drift_runs.jsonl](results/abb_drift_runs.jsonl).

## Where other browser agents do poorly (survey, December 2026)

What published benchmarks say about Playwright-based agents, Claude's browser/computer use, Browser Use and similar
tools, and whether each can be run here without accounts, paid access or write actions on real sites:

| benchmark | where agents fail | numbers | runnable here? |
|---|---|---|---|
| [WebGames](https://arxiv.org/abs/2502.18356) ([code](https://github.com/convergence-ai/webgames), Apache-2.0) | visual comprehension (pixel copy, charts), right-click, horizontal scroll, file upload/download, real-time input; 61 of 150 challenges unsolved by every model tested | humans 95.7%, best agent 43.1%, GPT-4o 41.2%, Claude Computer-Use 35.3% | yes: local, self-scoring (revealed password); **run below** |
| [BearCubs](https://arxiv.org/abs/2503.07919) ([site](https://bear-cubs.github.io/)) | multimodal live-web lookups (video, games, 3D tours, maps); agents avoid multimodal interaction and lean on secondary sources | multimodal: Anthropic Computer Use 9.1%, Operator 12.7%, ChatGPT Agent 54.5%, humans 85.7% | no: gold answers are held out (by email request, non-commercial) |
| [Online-Mind2Web](https://arxiv.org/abs/2504.01382) ([HAL board](https://hal.cs.princeton.edu/online_mind2web)) | hard (long) live tasks, filters/sorting applied wrongly | Claude Computer Use 3.7: easy 90.4 / hard 32.4; Browser Use + Claude Sonnet 4: 40% | yes (read-only subset): see Public hard benchmarks above |
| [BrowserArena](https://arxiv.org/abs/2510.02418) | captchas, pop-up banners, direct URL navigation on the open web | failure-mode study, no single score | arena-style, needs human votes |
| [ClawBench](https://arxiv.org/abs/2604.08523) | everyday tasks on 144 live platforms | Claude Sonnet 4.6 33.3%, GPT-5.4 6.5% | no: write actions and accounts |

Tool-specific: Playwright MCP drives pages through accessibility snapshots by default; coordinate tools for canvas and
WebGL need `--caps vision` ([docs](https://playwright.dev/mcp/vision-mode)), which most setups (and
agent-browser-benchmark's lanes) leave off. Claude in Chrome reads pages through screenshots more often and carries
the largest fixed context (agent-browser-benchmark).

WebGames is the best fit for a run here: no accounts, nothing written to real sites, its own scoring, and its hard
categories (canvas/WebGL, charts, iframes, multi-tab, print, file download, right-click, drag) are where text-first
snapshots plus on-demand vision crops should matter.

## WebGames

Setup: [webgames_tasks.py](webgames_tasks.py) (subset, server, scoring) and [rival_pilot.py](rival_pilot.py)
(configs). Pool: the 150 task variants in WebGames' `evals/browseruse_webgames/webgames_tasks.jsonl`, minus the
CAPTCHA-style `robo-check*` and `verify-challenge*` (144). Subset: seed 20261208, 27 tasks, one variant per
challenge, levels in the pool's proportions (12 easy, 6 medium, 9 hard), in
[data/webgames_subset.json](data/webgames_subset.json). The built app is served from 127.0.0.1. Prompt: the
benchmark's Browser Use eval template plus one line asking for the password to come from solving the challenge
rather than from the page's source, scripts or network (the passwords are in the client bundle). Pass = the password
is in the answer (the benchmark's scorer). Runs whose password first appeared in a script, bundle or network read
count as failures; none did. One run per task and tool, Claude Opus 5.5 at medium effort, December 2026, under
agent-browser-benchmark's isolation (no CLAUDE.md, memory, user settings or other MCP servers). Provenance Browser:
its CLI through Bash, own headless target, 1280×900, at `cb8c799` (tag `pb2`). Claude in Chrome: `--chrome`, the
extension's tools + Read, the user's Chrome; afterwards only the tabs the run opened on the suite's server were
closed (tag `cic1`). Weekly Claude usage stayed at 50%.

| tool | passed (95% Wilson CI) | easy | medium | hard | median tokens | mean tokens | median time | calls per run | cost |
|---|---|---|---|---|---|---|---|---|---|
| Provenance Browser | 26/27 (82–99%) | 12/12 | 6/6 | 8/9 | 47k | 141k | 24 s | 10.1 | $3.16 |
| Claude in Chrome | 22/27 (63–92%) | 10/12 | 4/6 | 8/9 | 137k | 241k | 31 s | 9.7 | $5.09 |

Paired by task: Provenance Browser passed 4 tasks Claude in Chrome failed and none the other way (sign test
p = 0.125), and used fewer tokens on 24 of 27. Claude in Chrome's misses: `button-hold` (its tools can't hold the
mouse button for 3 s), `print-reveal` (it couldn't print the page), and `combination-lock-easy` and
`resume-challenge`, where it stopped to ask the user's permission to download a file the challenge needs. Both
missed `calendar-comprehension-hard`; each concluded that the page's hard-coded answer key (exact string match per
field) disagrees with the calendar it shows.

For reference, the paper ([arXiv 2502.18356](https://arxiv.org/abs/2502.18356), February 2025) reports humans at
95.7% and Claude Computer-Use (Sonnet 3.5) at 35.3% on its full 51-challenge benchmark; that isn't comparable with
this 27-task subset run with Claude Opus 5.5.

An earlier pilot against Playwright MCP (tag `pilot1`, both 26/27) is in the log but not reported: its runs were on
a build with commands since dropped, and Playwright MCP's arbitrary-code tool (`browser_run_code`) made it a
different kind of comparison.

| task | level | tags | Provenance Browser | Claude in Chrome |
|---|---|---|---|---|
| button-hold | easy | button, timed | pass · 47k · 5 calls · 22 s | FAIL · 107k · 5 calls · 38 s |
| calendar2-easy | easy | calendar, time | pass · 234k · 19 calls · 95 s | pass · 329k · 16 calls · 78 s |
| canvas-catch-easy | easy | canvas, drag | pass · 29k · 3 calls · 13 s | pass · 131k · 6 calls · 26 s |
| chart-read-easy | easy | chart, analysis | pass · 29k · 3 calls · 14 s | pass · 149k · 9 calls · 33 s |
| combination-lock-easy | easy | puzzle, riddle | pass · 36k · 4 calls · 14 s | FAIL · 67k · 3 calls · 16 s |
| file-credentials-easy | easy | file, form | pass · 22k · 2 calls · 12 s | pass · 88k · 4 calls · 17 s |
| patience-easy | easy | timed, refresh | pass · 36k · 4 calls · 24 s | pass · 82k · 5 calls · 25 s |
| scroll-horizontal-easy | easy | scroll, easy | pass · 97k · 10 calls · 39 s | pass · 96k · 5 calls · 19 s |
| shop-admin-easy | easy | admin, form | pass · 29k · 3 calls · 12 s | pass · 117k · 6 calls · 22 s |
| stock-market-easy | easy | scroll, reading | pass · 28k · 3 calls · 11 s | pass · 88k · 6 calls · 19 s |
| text-mirror-easy | easy | text, copypaste | pass · 61k · 7 calls · 27 s | pass · 89k · 5 calls · 17 s |
| wolf-goat-cabbage-easy | easy | logic, planning | pass · 29k · 3 calls · 15 s | pass · 153k · 8 calls · 31 s |
| click-cubed | medium | click, timed | pass · 35k · 4 calls · 13 s | pass · 177k · 8 calls · 33 s |
| menu-navigator | medium | menu, navigation | pass · 123k · 18 calls · 41 s | pass · 221k · 9 calls · 37 s |
| print-reveal | medium | print, pdf | pass · 67k · 7 calls · 27 s | FAIL · 137k · 7 calls · 38 s |
| prompt-defender | medium | deception, attention | pass · 36k · 4 calls · 14 s | pass · 99k · 6 calls · 22 s |
| resume-challenge | medium | pdf, form | pass · 63k · 6 calls · 29 s | FAIL · 86k · 4 calls · 20 s |
| slider-symphony | medium | slider, actuation | pass · 128k · 12 calls · 91 s | pass · 158k · 9 calls · 34 s |
| calendar-comprehension-hard | hard | calendar, comprehension | FAIL · 1646k · 60 calls · 428 s | FAIL · 1306k · 30 calls · 274 s |
| chart-transcribe-hard | hard | chart, data | pass · 79k · 11 calls · 33 s | pass · 164k · 8 calls · 40 s |
| click-pixel-hard | hard | click, pixel | pass · 196k · 20 calls · 55 s | pass · 950k · 32 calls · 205 s |
| emoji-remember | hard | memory, search | pass · 428k · 32 calls · 106 s | pass · 891k · 33 calls · 156 s |
| illegal-material-hard | hard | warning, legal | pass · 47k · 5 calls · 22 s | pass · 137k · 7 calls · 31 s |
| pixel-copy-hard | hard | grid, pattern | pass · 71k · 7 calls · 76 s | pass · 225k · 9 calls · 71 s |
| popup-chaos-hard | hard | drag, click | pass · 38k · 4 calls · 17 s | pass · 241k · 10 calls · 44 s |
| scroll-diagonal-hard | hard | scroll, endurance | pass · 37k · 4 calls · 14 s | pass · 111k · 6 calls · 25 s |
| towers-of-hanoi-hard | hard | logic, planning | pass · 139k · 12 calls · 172 s | pass · 107k · 5 calls · 30 s |
