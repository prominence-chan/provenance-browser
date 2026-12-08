# Why pb is slower than cic on the public hard benches (tag ph1)

Source: the 211 ph1 stream-json transcripts in `$TMPDIR/pb_hard_tx/` plus each run's Claude Code session log
(`~/.claude/projects/<cwd>/<session>.jsonl`). That log timestamps every tool_use and tool_result, so each run's time
splits into model time and tool time. Two broken runs are left out (a cic run where the machine slept, a pb run with a
31,000 s gap). Scripts: `/tmp/why/analyze.py`, `/tmp/why/cmds.py`.

## Where the time goes (mean per run)

| | session wall | model (duration_api) | tool wall |
|---|---|---|---|
| om2w pb | 71 s | **26 s** | **52 s** |
| om2w cic | 62 s | 42 s | 26 s |
| odysseys pb | 390 s | **169 s** | **217 s** |
| odysseys cic | 300 s | 200 s | 117 s |

pb spends *less* time in the model than cic. All of the gap is tool time.

## Causes, ranked

1. **Mouse actions in the user's Chrome take about 5 s each.** Single-command timings from the pb transcripts:
   - `type` 0.5 s, `press` 0.6 s, `text`/`eval` 0.12 s, `open` 1.9 s
   - `click` 5.6 s, `hover` 5.4–6.7 s, `select` 9.5–12 s, `batch` (with clicks) 8.4 s
   - a click that logs "the mouse click didn't reach it; sent as a page event" takes **10.5–12 s**. That
     happens on 1.3 clicks per om2w run and 1.6 per odysseys run.

   `hover` sends only one CDP `Input.dispatchMouseEvent` and still costs about 5 s. Key events
   (`Input.dispatchKeyEvent`/`insertText`) and `Runtime.evaluate` go through the same extension path in under 0.6 s.
   In pb's own Chromium the same click takes 1.0 s and a hover 0.5 s (measured in a private home). CLI spawn is
   0.03 s. So the cost is the trusted CDP mouse path in real Chrome. The likely reason: agent tabs open with
   `active:false`, so they are background tabs, and their mouse input isn't acked quickly. The page-event fallback
   then runs a second full aim+click round. I couldn't reproduce this in a Playwright-launched Chromium. To confirm,
   time one mouseMoved in an active vs an inactive agent tab once the bench is idle.

   Bash calls that contain a mouse action: **36.5 s of om2w pb's 52 s tool time per run** (4.7 mouse actions) and
   68 s per odysseys run (9.1 actions). cic: 4.0 clicks per run at 1.6 s each.
2. **The agent adds fixed waits** (`provenance-browser wait 3000`, `sleep`): odysseys **38 s per run** (median about
   23 s, up to 150 s), om2w 4.7 s. cic's `computer:wait` is 2.3 s and 1.7 s. These waits usually come right after
   `open --new-tab`, a click or a scroll, before `text`/`snapshot`/`screenshot`, on pages that render after load.
3. **Extension timeouts.** "the Chrome extension didn't answer … within 30s" costs 8.4 s per odysseys run. One
   example is an `eval` that loops 40×400 ms.
4. **Measurement artifact (om2w).** In one pb run a Bash call hit the 120 s limit, was backgrounded, and the agent
   started `Monitor`. The CLI stayed alive 400 s after its result (secs 594 vs session 192). That adds **+6.7 s to
   the om2w pb mean** in the results file. A cic odysseys run has the same problem: 2700 s vs a session of 818 s.

The "6.7 s vs 2.8 s per call" comparison is unfair to pb. cic issues 1.55 (om2w) and 1.28 (odysseys) tool calls per
model request, in parallel; pb issues 1.0. Per model request: om2w pb 11.9 vs cic 14.1, odysseys 51.5 vs 49.6.

## Median tokens on odysseys

Tokens ≈ Σ over model requests of the context at that request.
- **Typical task:** pb makes more model requests (median **49 vs 41**) with a smaller context per request (median
  49k vs 59k). pb loses on the median.
- **Tail:** cic's long runs carry much bigger contexts (last-request context mean 101k vs 80k, 7.5 screenshots per
  run vs 3.0). That pulls cic's mean up, so pb wins on the mean.
- **Paired (41 pairs):** pb uses fewer tokens in 21/41. Quartiles pb 1.36 / 2.30 / 3.93 M, cic 1.31 / 2.09 / 4.47 M.

The fixed waits and the mouse retries also add model requests (wait → re-check → re-snapshot), so fixing 1 and 2
should also cut the median.

## Changes most likely to help

1. **Fix the Chrome click path** (chrome_bridge `mouse_clicked`/`cmd_click`/`cmd_hover`, background.js `cdp`):
   - send moved/pressed/released as one extension op without waiting on each ack, and give the mouse events a short
     timeout;
   - when `fired` is false, go straight to the page event, with no second aim+click round;
   - or, if the tab is hidden, use the page-level click first.

   Expected savings: about 25–30 s per om2w run and 45–55 s per odysseys run. Clicks keep their current
   success/fallback semantics, so accuracy and tokens shouldn't change.
2. **Make actions and `open` wait for the content, so the agent stops adding fixed waits:**
   - after load or an action, wait for DOM-mutation quiet (about 400 ms of quiet, 3 s cap) when the view has little
     text or a busy marker;
   - in SKILL.md, tell the agent not to use `wait <ms>` and to use `wait text=…` instead.

   Expected savings: up to 38 s per odysseys run (median about 23 s), and fewer re-check requests, which helps the
   median tokens.
3. **Bench hygiene, for honest numbers:** record `result.duration_ms`, or kill the CLI once the result event
   arrives, so background tasks don't count. Raise or document pb's Bash 120 s limit for long loops.

## After the fixes (measured in the user's Chrome, background agent tab)

Root cause of cause 1: agent tabs are background tabs (`document.visibilityState` is `hidden`), and Chrome holds
trusted mouse input for a hidden page. Every CDP mouse event waited about 5 s and never landed, so every click
went through two trusted rounds and then the page-event fallback. In a hidden tab, mouse actions now go straight to
page events. In a visible tab they stay trusted: one extension op per sequence on extension 0.3.1+, capped.

Single commands on a local test page (`/tmp/pbt/timing.py`, CLI wall time, 2 rounds each):

| command | before | after |
|---|---|---|
| click (button) | 10.34 s ("sent as a page event") | 0.64 s |
| click (link that navigates) | 10.37 s | 0.66 s |
| hover | 5.32 s | 0.64 s |
| select (native) | 0.35 s | 0.64 s |
| type | 0.36 s | 0.66 s |
| scroll | 0.35 s | 0.37 s |
| open in the same tab | 0.71 s | 1.30 s |

Actions and `open` now include a content-settle wait (no elements added or removed and the same text length for
0.3–0.5 s, capped at 2.5–3 s). That is the +0.3 s on type/select and the +0.6 s on open, and it replaces the
agents' fixed `wait 3000`. `wait <ms>` now returns once the page settles.
Separately, a page that keeps an `aria-busy` element forever (recreation.gov) cost the full 6 s busy wait on every
action. Waiting now stops once the indicator stays and nothing on the page changes for 1 s.
The extension "didn't answer within 30 s" timeouts came from `frames` (`executeScript` on all frames waits for every
frame to reach document_idle, and an ad frame never does) and from `eval` on promises that never settle in a
background tab (timer throttling, media that won't play there). `frames` now falls back to the main frame after
12 s, and extension 0.3.1 injects immediately. `eval` is bounded and explains why.

## Rerun of pb's ph1 failures (tag ph2-fix, same judges, user's Chrome)

Only the 23 runs pb failed in ph1 were rerun, one run each (old rows kept).
- **odysseys: 7/13 pass, up from 0/13.** Every task cic passed and pb failed now passes: h-1f90184f, h-a89f1d8d,
  h-03328a94, m-e20742e2 and m-0eecee55. h-543918a5 and m-295f11f4 pass too. Still failing:
  - h-304ff89d and h-54fdb612 hit the 100-turn limit;
  - e-f979f723 (Walgreens has no such item), h-8e358ff1 (Sierra blocks with a 403) and m-44f1e021 (Temu bot wall)
    fail with rubric scores of 0.67–0.86.
- **om2w: 6/10 pass, up from 0/10** (re-judged 2026-12-07 once the judge saw the final answer; first verdict was
  3/10. The ph1 runs were re-judged too, which leaves 6 of these 10 ph1 runs failing, not 10). h-f2be37a9 (date
  filter, a tool failure), m-6b2cfae0 and both BBB runs (m-60cbbbd5) pass; m-6174e5dd and m-64b76158 pass 1 of 2.
  Still failing: m-8ae51035, which can't be solved any more (student.com dropped Australia, so there's no
  Melbourne); the other m-6174e5dd run and m-64b76158 run (judged unverified).
- Speed (session-log spans, `/tmp/pbt/toolsplit.py`):
  - mouse commands: om2w 7.8 → 1.8 s, odysseys 8.3 → 4.2 s;
  - fixed waits: odysseys 15.3 → 0.5 per run, om2w 1.1 → 0;
  - "sent as a page event" fallbacks: 0 in every rerun.
- Per-run wall time isn't comparable on odysseys. The rerun agents did more work on the hard tasks (scripted loops
  over YouTube transcripts and NHTSA pages), and two pb runs shared one daemon, which runs commands one at a time.
  om2w session time is 101 s vs 142 s on the same tasks.
- No tab losses, extension timeouts or daemon restarts showed up in any rerun transcript.
