# Research notes: capability

What published work says about raising task success (not just token cost) for a text-first browser harness.
Numbers below come from the papers and READMEs as read on 2026-12-06. "Not reported" means the source has no figure.

## Sources

### Read More, Think More: Revisiting Observation Reduction for Web Agents ([arXiv 2604.01535](https://arxiv.org/abs/2604.01535))
- Benchmark: WorkArena L1 only (330 tasks, 15 steps max, id-based grounding, AgentLab). It does not use WebArena.
- Full HTML (with CSS layout info) beats a compact a11y tree for strong models: Claude Sonnet 4.6 52.4 -> 67.0 (+14.6 pp),
  gpt-5.1 high 55.8 -> 73.3 (+17.5 pp), gpt-5.1 low +8.8, gemini-2.5-flash +11.2 (16k thinking) vs +6.0 (128).
  It hurts weaker and open models: gpt-oss-20b high -18.8, o3-mini high -7.6, Llama-3.1-70B -14.6. The 17.5 pp claim checks out.
- Cost is about 8.4x the input (gpt-5.1 high: 6,720 a11y vs 56,653 HTML tokens). By category, HTML helped Filter/Sort/Dashboard
  tasks and hurt Form/Knowledge/Catalog tasks. "Intercepted" click errors (target covered) dropped with HTML.
- History (a11y): most settings gain 2-11 pp. Diff history over 9 steps uses 13,670 tokens vs 39,011 for full history and
  matches or beats it for gpt-5.1 low (53.3 vs 50.9) and o3-mini (46.1 vs 43.3). History lowers the rate of repeated actions.

### Efficient GUI Agents: A Systems Survey ([arXiv 2609.02309](https://arxiv.org/abs/2609.02309))
- A survey (EMNLP 2026 workshop) with no new experiments. Recurring ideas: selective reading, recoverable memory instead of
  raw history replay, verification-aware control, hybrid GUI/code runtimes.
- Cited figures: FocusAgent and LineRetriever prune 50-80% of a11y lines per step. ActionEngine compiles repeated GUI patterns
  into programs (input 62.3k -> 8.1k tokens, $0.71 -> $0.06). OSWorld-Human: reflection is 76-96% of latency.
- Open problem it names: the cost of verifiers is rarely reported, so self-check gains need to be priced.

### Token Efficient Task Execution via Application Behavior Modeling ([arXiv 2609.13491](https://arxiv.org/abs/2609.13491))
- OdoBot builds a graph of an app's behavior from recorded demonstrations and replays paths, calling an LLM only for choices.
- 45 Canvas LMS tasks, 5 runs each: OdoBot 76.4%, 19.9k tokens/task. Agent-E 85.3%, 35.2k. WebVoyager 72.9% at 1920x1080,
  but 34.7% at 854x480. So OdoBot is cheaper but less accurate than Agent-E.
- Failure counts: WebVoyager had 8-9 UI-widget failures per run (checkboxes, radio groups), Agent-E had 1-2.

### AgentOccam ([arXiv 2410.13825](https://arxiv.org/abs/2410.13825))
- WebArena dev subset (190 tasks, GPT-4-Turbo), cumulative ablation: vanilla 14.2, then removing rarely useful actions 25.8,
  loading the full page instead of scrolling 30.0, simplifying observations 34.7, keeping only "pivotal" history elements 36.8,
  planning with branch/prune 44.2. Full test set: 43.1 vs a 16.5 replication baseline.
- Observation fixes: merge label text into the same-label control, render tables and lists as Markdown, pick a dropdown option
  with one click.

### BrowserGym, WebArena-Verified, WorkArena
- BrowserGym ([arXiv 2412.05467](https://arxiv.org/abs/2412.05467)) gives each element a bid, bbox, and visibility ratio, and
  returns `last_action_error` so the agent can self-correct. Its GenericAgent with Claude 3.5 Sonnet scored MiniWoB 69.8,
  WorkArena L1 56.4, L2 39.1, L3 0.4, and WebArena 36.2.
- WebArena-Verified ([repo](https://github.com/ServiceNow/webarena-verified)): all 812 tasks audited, the LLM judge and substring
  matching replaced by deterministic, type-aware comparison, and backend state checked. The Hard subset is 258 tasks in the
  docs but 137 in the NeurIPS 2025 abstract, which also reports about 11% fewer false negatives.
- WorkArena ([repo](https://github.com/ServiceNow/WorkArena)): L1 has 33 task types and L2 has 682 tasks. Each task has a
  programmatic `validate()`. ServiceNow instances come through a gated HF dataset.

### Online-Mind2Web, "An Illusion of Progress?" ([arXiv 2504.01382](https://arxiv.org/abs/2504.01382))
- 300 tasks on 136 live sites (83 easy, 143 medium, 74 hard). Human-judged success: Operator 61.3, Claude CU 3.7 56.3,
  SeeAct 30.7, Browser Use 30.0, Claude CU 3.5 29.0, Agent-E 28.0. Agents reported at about 90% on WebVoyager drop sharply here.
- Operator's errors are 57.7% filter/sort mistakes (numeric and temporal constraints) and 19.6% navigation. Other agents skip
  requirements, hallucinate that constraints are met, stop early, or repeat actions.
- WebJudge first lists the task's key points, then keeps screenshots scored 3 or higher (out of 5), then judges. It agrees with
  humans 85.7% of the time with o4-mini and 87.0% with WebJudge-7B. The repo cites an Ai2 check on Fara-7B runs with 49-77%.

### WebVoyager ([repo](https://github.com/MinorJerry/WebVoyager)) and Agent-E ([arXiv 2407.13032](https://arxiv.org/abs/2407.13032))
- WebVoyager: 643 tasks on 15 live sites, judged by GPT-4V from the last k screenshots. Booking and Flights tasks need their
  dates updated by hand.
- Agent-E: 73.2% on WebVoyager, text only, but 27.3 on Booking and 35.7 on Google Flights (date and filter widgets). It uses
  task-dependent DOM views (text_only, input_fields, all_fields) and "change observation": a MutationObserver plus
  aria-expanded reports what an action did, in words. The paper has no ablation, so the effect is not measured.

### browser-use 1.0 and Stagehand (design notes, no success numbers)
- browser-use 1.0 ([MIGRATING.md](https://github.com/browser-use/browser-use/blob/main/MIGRATING.md), `browser_use/ax.py`)
  replaced the per-step DOM dump with a Python REPL. Every action prints one line: `navigated to <url>`, `page changed`, or
  `no change`. JS dialogs are auto-accepted and their text printed. A covered target fails with "Target covered by [id]
  dialog ...; nothing was clicked". Same-origin iframes count as part of the page, but cross-origin frames are not watched.
- browser-use 1.0 judges each run by default, with one low-effort call over a 120k-char trace. The verdict includes up to 5
  "gotchas" (lessons) for the next run.
- Stagehand ([iframe post](https://browserbase.com/blog/taming-iframes-a-stagehand-update)) walks every frame, including
  out-of-process iframes, and merges them into one tree. Refs combine the frame ordinal and the backend node id. Actions go
  through frame-scoped CDP sessions. v3 also pierces shadow DOM automatically.

## Ideas we can measure

Ranked by expected success gain on hard tasks. A/B each one on the same task set with everything else fixed. Log success,
steps, tokens, and the failure category.

1. **Fuller-detail region view, on demand** (`html <ref|section>`: cleaned outerHTML or markdown of one subtree, with
   non-interactive text, table cells, layout hints, and attributes such as aria-invalid, required, min/max, pattern,
   placeholder, and validationMessage). Sources: Read More Think More (+14.6 to +17.5 pp for strong models, but full-page
   HTML costs 8x tokens and hurts weak models and Form tasks), Agent-E (DOM views by task). Keep it scoped and opt-in, never
   the default. Measure: success with and without the command, per task category, and how often agents call it.
2. **Post-action outcome line and verification.** After each action, report whether the value stuck (read back input value,
   checked, or selected), JS dialogs, toasts and alerts that appeared and vanished before the snapshot (catch them with a
   MutationObserver during the action window), new tabs, popups, and downloads, plus "covered by X, nothing clicked".
   Sources: Agent-E change observation, browser-use 1.0, BrowserGym last_action_error, RMTM intercepted errors.
   Measure: count of "claimed done but state wrong" in judge failures, and the rate of repeated actions.
3. **Constraint check before `stop`.** Print the applied filters, sort order, chips, date range, and URL query parameters so
   the agent can compare them with the task's key points. Sources: Online-Mind2Web (57.7% of Operator's errors are
   filter/sort, and agents hallucinate constraints), WebJudge key points. Measure: Online-Mind2Web subset with WebJudge, or
   our own suite with filters.
4. **Form widgets.** Show required and invalid state and error messages in snapshot lines, list them after a submit fails,
   type into native date/time inputs directly, set sliders by value, and handle contenteditable editors. Sources: OdoBot
   failure counts (checkbox and radio failures dominate WebVoyager's), Agent-E's low Booking and Flights scores.
   Measure: MiniWoB++ form, date, and slider tasks, and the WorkArena L1 form category.
5. **Tables and lists as Markdown in `text`**, with labels merged into their controls. Source: AgentOccam's observation
   simplification step (+4.7 pp, 30.0 -> 34.7). Measure: Knowledge, Catalog, and Dashboard tasks (WorkArena L1), and
   WebArena-Verified shopping_admin.
6. **Diff-based step history.** Keep a running compact log of earlier diffs (or of the pivotal elements) so the agent can see
   what it already tried. Sources: RMTM (diff history at about 35% of full-history tokens, 2-6 pp gains, fewer repeats),
   AgentOccam (selective history +2.1 pp). Measure: repeated-action rate and success on tasks over 10 steps.
7. **Whole-page snapshot instead of scrolling for static pages**, keeping `scroll --until` for virtualized and infinite lists.
   Source: AgentOccam (+4.2 pp from full-page loading). Measure: steps per task and success on long-page tasks.
8. **Cross-origin iframes and shadow DOM in snapshot and diff**, with frame-scoped refs. Sources: Stagehand, browser-use
   (it does not watch cross-origin frames). Measure: a fixture suite of payment iframes, embedded datepickers, and web
   components, recording ref coverage and action success.
9. **Precise error and recovery hints.** For example: "ref gone after navigation, re-snapshot", "covered by dialog [e40]",
   "disabled until field X is valid", "no match, try find". Sources: BrowserGym last_action_error, browser-use. Measure:
   steps from an error to recovery, and the rate of abandoning after an error.
10. **Optional run-level judge with lessons for the next run.** Sources: browser-use 1.0 judge, WebJudge, survey (count the
    verifier's cost). Measure: success on a second attempt with the lessons vs without, and the judge's added tokens.

Note: a smaller action surface was AgentOccam's single largest step (14.2 -> 25.8). Our command list is wider, so it is worth
an ablation that limits the skill text to core commands.
