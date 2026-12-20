# Benchmark runner and scoring: implementation plan (milestone 2 of 4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** run any task file through Linkup Agent, Exa Agent and a no-search baseline, run the same-query index test, and score everything into one report. Try it end to end on development tasks.

**Architecture:** each system's output becomes one `RunRecord` with the same shape: fields, citations, confidence, cost, time and a pointer to the raw trace.
Scoring only reads `RunRecord`s and task files, so it can be rerun from stored results with no keys.

**Tech Stack:** Python 3.11+, `httpx`, `anthropic`, the `linkup_agent` package, `pytest`.

**Spec:** `docs/superpowers/specs/2026-12-20-linkup-agent-design.md`, section 4

Out of scope here: the 48 task set and its gold answers (milestone 4), list building and high effort (milestone 3), the Exa search swap and feature-off runs (milestone 4).

## Global Constraints

- Exa Agent runs go through the direct API, streamed, keeping every event (`POST /agent/runs`, `Accept: text/event-stream`).
- Exa spend is guarded. Before every paid Exa call, the recorded spend plus the call's list price must stay at or under `EXA_SPEND_CAP` (default $19). The guard counts spend already recorded in `results/exa_spend.jsonl`.
  Prices: agent minimal $0.012, low $0.025, medium $0.10, high $0.50; search `lite` $0.004.
- No reruns to improve a score. A stored result is never overwritten unless `--force` is given. One retry is allowed on a network error. A failed run is stored and scores zero.
- Scoring uses: dates equal as dates, numbers within 1%, identifiers equal ignoring spaces and punctuation, names matched by `ledger.same_value`.
  Anything else goes to a model judge, Claude Sonnet 5.5, which sees the question, the known answer and the value, never the system name.
- When the gold answer is `null`, a `null` is correct and any value is wrong. Otherwise `null` counts as unanswered. Fields marked `ungraded` and fields copied from input are not scored.
- Task score is the share of a task's graded fields that are correct. Every task counts equally.
- Paired differences use a task-level bootstrap: 2,000 resamples, 95% interval, fixed seed 7.
- Keys are read from `.env` and never written to results.

## Review Focus

1. A task whose gold names a field the schema does not have: rejected when the task file loads, before any spend.
2. An Exa run that fails, times out or never completes: stored with status and cost, scored as zero, never retried for score.
3. The Exa spend file is missing or corrupt: the runner refuses to spend rather than assuming zero.
4. Exa grounding at row level (`structured.rows[0]`): every field in that row gets those citations, marked row-level.
5. A cited page cannot be fetched: counted as unreachable, separately from unsupported.

---

### Task 1: Task format and loading

**Files:** Create `bench/__init__.py`, `bench/tasks.py`, `tasks/dev.jsonl`. Test: `tests/bench/test_tasks.py`

**Interfaces:**
- Produces: `Task(id, set, group, query, output_schema, data, gold: dict[str, Any], ungraded: list[str], index_query, notes)`. `load_tasks(path) -> list[Task]`, which raises `TaskError` naming the task and problem.
  A gold value is a value, `null`, or `{"any": [values]}`. Paths use the agent's form, such as `rows[0].current_holder`.
- `tasks/dev.jsonl`: six development tasks. Humke, Mills (formerly Ivanti), Cates (formerly Mitratech), the six executives, ECB president with start date, and Salesforce–Braze price and date. The Submittable and ESO start dates are ungraded.

- [ ] Tests: the dev file loads with 6 tasks. A gold path missing from the schema raises `TaskError`. A duplicate id raises. `paths(task)` lists the graded paths with input fields left out.

### Task 2: Common result shape and storage

**Files:** Create `bench/records.py`, `bench/store.py`. Test: `tests/bench/test_records.py`

**Interfaces:**
- Produces: `RunRecord(system, effort, task_id, status, structured, text, fields: dict[path, FieldOut], cost, seconds, raw_path, error)` and `FieldOut(value, confidence, citations: list[str], granularity: "field" | "row" | "none")`.
  `from_linkup(result_dict) -> fields`. `from_exa(run_obj) -> fields`: strips `structured.`, and row-level grounding applies to each field under that row. `flatten(structured) -> dict[path, value]`.
  `Store(root="results")`: `path(system, effort, task_id)`, `has`, `save(record, raw)`, `load_all(system=None)`.
- [ ] Tests: the Exa run object recorded in `research/probes/data/exa_api/agent_stream.json` converts, and its null `name` has no citations. A row-level Exa grounding fans out to the row's fields with granularity `row`. Save then load gives back an equal record.

### Task 3: Scoring

**Files:** Create `bench/score.py`, `bench/judge.py`. Test: `tests/bench/test_score.py`

**Interfaces:**
- Produces: `mark(gold, value, question, judge) -> "correct" | "wrong" | "unanswered"`. `score_task(task, record, judge) -> TaskScore(task_id, marks: dict[path, str], score: float)`.
  `summarize(scores, records) -> dict` with task score mean, field shares, high-confidence share and high-confidence wrong rate, cost mean, p50 and p95 seconds.
  `paired(a: dict[task, float], b: dict[task, float]) -> (mean_diff, low, high)`. `Judge` caches verdicts in `results/judge_cache.jsonl`. `FakeJudge` is used in tests.
- [ ] Tests: dates in two formats are correct. "$5.66 billion" against 5.66e9 is correct. 47.5 against "$47.50" is correct. A SIREN with spaces is correct. Gold `null` with `null` is correct, with a value is wrong.
  A `null` against a real gold value is unanswered. `{"any": ["ESO", "ESO Solutions"]}` accepts both. The judge is called only when the rules cannot decide. The bootstrap gives the same interval twice and a zero-width interval when both systems tie.

### Task 4: Runners

**Files:** Create `bench/run_linkup.py`, `bench/run_exa.py`, `bench/run_baseline.py`, `bench/spend.py`. Test: `tests/bench/test_runners.py`

**Interfaces:**
- Produces: `async run_task(system, task, effort, store, force=False) -> RunRecord` for each system. `ExaSpend(path, cap)` with `.allow(price) -> bool` and `.record(run_id, cost)`.
  The Exa runner streams events to `results/exa/<effort>/<task>.events.json` and stores the completed run object. Its timing runs from request to the completed event.
  The baseline asks Claude Haiku 5.5 for the same schema with no tools, and records citations as none.
- [ ] Tests, using `httpx.MockTransport` that replays the recorded stream: the record is completed with the Exa cost. The spend guard refuses when the cap would be passed, and refuses when the spend file is corrupt. A failed stream is stored as `failed` with an error and is not retried for score. An existing result is skipped without `--force`.

### Task 5: Same-query index test

**Files:** Create `bench/index_test.py`. Test: `tests/bench/test_index.py`

**Interfaces:**
- Produces: `async index_task(task, linkup, exa_http, store) -> IndexRecord(task_id, per_engine: {engine: {found: dict[path, bool], seconds, chars, cost, urls}})`.
  It sends `task.index_query or task.query` to Linkup `standard` and to Exa `lite` with highlights, 10 results each. A gold value is found when `ledger.value_in` matches it anywhere in the results text.
- [ ] Tests with recorded bodies: the Stripe recorded results find "Rahul Patil". A gold of `null` is skipped.

### Task 6: Citation check, report and command line

**Files:** Create `bench/citations.py`, `bench/report.py`, `bench/cli.py`. Modify `pyproject.toml` to add a `bench` script. Test: `tests/bench/test_report.py`

**Interfaces:**
- Produces: `async check_citations(records, fetcher) -> dict[(system, effort, task, path), "supported" | "unsupported" | "unreachable"]`. It fetches each cited URL once (plain HTTP, then Linkup `/fetch`, cached in `results/pages/`) and checks `value_in`.
  `report(tasks, records, scores, index, citations) -> str` (Markdown). Commands: `bench run`, `bench index`, `bench score`, `bench report`, with `--tasks`, `--system`, `--effort`, `--limit`, `--force` and `--dry-run`.
  A dry run prints the planned calls and the Exa spend, and calls nothing.
- [ ] Tests: the report has one row per system and effort, low and medium side by side, and a paired-difference line with its interval. A dry run makes no network call.
- [ ] Live trial: `bench run` for Linkup and Exa at low and medium on `tasks/dev.jsonl`, then `bench index`, `bench score` and `bench report`. Expected Exa spend about $0.75. Read every disagreement by hand.
