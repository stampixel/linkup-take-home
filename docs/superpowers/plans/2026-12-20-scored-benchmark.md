# Scored Benchmark Implementation Plan (milestone 4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce the headline comparison of Linkup Agent and Exa Agent on 48 fresh tasks, explain every disagreement, and hand in a repo someone can run in five minutes.

**Architecture:** The rules are frozen in `bench/PROTOCOL.md` and committed before any task exists. Tasks and sourced answers live in `tasks/headline.jsonl` and `tasks/samples.jsonl` and are committed before the first scored run. New systems (search swap, feature-off, repeats) are thin runners in `bench/` that reuse the stored-record format, so `bench score` and `bench report` cover them unchanged.

**Tech Stack:** Python 3.12, uv, httpx, pytest. Claude Haiku 5.5 and Sonnet 5.5 through the Anthropic SDK. Linkup and Exa direct APIs.

**Spec:** `docs/superpowers/specs/2026-12-20-linkup-agent-design.md` (section 4 for the benchmark, section 7 for the cut list)

## Global Constraints

- Exa spend stops at $19 in `exa_spend.jsonl`; planned spend for this milestone is $14.95 (spec budget table). Dry-run every paid batch first.
- No reruns to improve a score. One retry only when no run was created. A failed run scores zero.
- Answers come from primary sources found without Linkup or Exa. Each stores its URL, quote and date checked.
- Tasks and answers are committed before the first scored run. Later corrections are logged in the README.
- Keys stay in `.env`. Nothing is pushed without the user's say-so; the Linkup key must be rotated before any push.
- Cut order if time runs short: feature-off versions, the checker, then high effort down to six tasks. Never cut traces, repeats, three effort levels, the Exa comparison, the same-query index test, the interpretation.

## Review Focus

- A task whose answer changed between collection and run day: rechecked by `bench gold` on run day; a changed answer is corrected and logged, not silently edited.
- A source page that blocks plain HTTP: reported as unreachable by `bench gold`, then checked by hand in a browser, never assumed correct.
- A swap run that passes the Exa cap: every Exa search reserves through `ExaSpend` like agent runs.
- A feature flag that changes behaviour when left on: flags default to the current behaviour and a test runs the same fakes with and without the flag object.
- A subset (high, feature-off, repeats) chosen after seeing results: subsets are drawn with seed 7 and committed with the tasks.

---

### Task 1: Freeze the rules

**Files:** Create `bench/PROTOCOL.md`. Create `LICENSE`. Run `git init`, scan tracked files for key patterns, commit.

- [ ] Write the protocol: groups, selection rules, exclusions, the "recent" window (21 Oct to 19 Dec 2026), row matching, tolerances, null rules, run rules, subsets, predictions.
- [ ] `git init`; confirm `.env` is ignored and no tracked file contains a key; commit "Freeze benchmark protocol".

### Task 2: Collect tasks and answers

**Files:** Create `tasks/headline.jsonl` (48), `tasks/samples.jsonl` (30), `tasks/subsets.json`. Create `bench/gold.py`, test `tests/bench/test_gold.py`. Modify `bench/cli.py` (`bench gold`).

**Interfaces:**
- Each task line adds `"sources": {gold_path: {"url": str, "quote": str, "checked": "YYYY-MM-DD"}}`; list golds use `"sources": {path: {"url", "quote", "checked"}}` for the page that holds the list.
- `bench.gold.check_task(task: dict, fetch) -> list[dict]` returns one `{"path", "status": "ok" | "quote missing" | "value not in quote" | "unreachable", "url"}` per sourced value.
- `bench.gold.draw_subsets(tasks, seed=7) -> {"high": [12 ids], "feature_off": [24 ids], "repeats": [10 ids]}`: two and four per group, in file order within the draw.

- [ ] Tests: a quote on the page with the value passes; a quote not on the page fails; a value missing from its quote fails; an unreachable page is reported, not passed; subsets have the right sizes, two/four per group, and are stable for seed 7.
- [ ] One collector per group, briefed with the protocol, returns JSONL with sources. Collectors may not use Linkup or Exa.
- [ ] Run `bench gold` on both files; fix or drop every failing value; every known answer run through the scorer scores as correct.
- [ ] Commit tasks, sources and subsets.

### Task 3: Systems beyond the two agents

**Files:** Create `bench/exa_search.py`, `bench/run_swap.py`. Modify `linkup_agent/config.py`, `loop.py`, `steps.py` (feature flags), `bench/run_linkup.py`, `bench/cli.py`. Tests `tests/bench/test_systems.py`, `tests/test_features.py`.

**Interfaces:**
- `linkup_agent.run(..., features: Features | None = None)`; `Features(checks=True, official=True, packing=True)`. `checks=False`: no departure searches, and evidence against a value is ignored. `official=False`: no source counts as official and no domain-restricted searches. `packing=False`: a many-part search is sent as one search per part.
- `bench.exa_search.ExaSearch(http, key, spend)` with `async search(query, depth, max_results, include_domains, from_date) -> SearchResponse`, splitting "Run separate web searches for: a; b" into one Exa `lite` search per part; cost is the sum.
- Systems on disk: `linkup`, `exa`, `baseline`, `swap` (low), `linkup-no-checks`, `linkup-no-official`, `linkup-no-packing` (medium), and repeats as `linkup-r2`, `linkup-r3`, `exa-r2`, `exa-r3` (low).

- [ ] Tests first for each flag, the swap splitting and its spend reservations, and repeat system names in the CLI.
- [ ] Implement; full suite green.

### Task 4: Scored runs, once

- [ ] Recheck answers (`bench gold`), dry-run the Exa total, then run in this order, alternating systems: samples low; headline low; headline medium; 12 at high; index test; swap; baseline; feature-off; repeats.
- [ ] Record spend and any run that did not start.

### Task 5: Score and explain

**Files:** Create `bench/causes.py`, test `tests/bench/test_causes.py`. Modify `bench/report.py`.

**Interfaces:** `bench.causes.cause(task, path, record, raw_trace, index_found) -> {"cause": "retrieval" | "reading" | "reasoning" | "harness" | "task", "basis": "observed" | "inferred", "note": str}`.

- [ ] Tests: answer never in any result is retrieval; in a result but not in the ledger is reading; in the ledger but not chosen is reasoning; stop for budget or time with the slot open is harness; Exa causes are labelled inferred.
- [ ] Report adds: results by group against the written predictions, the high table, repeats spread, swap, feature-off, causes.

### Task 6: Write up and hand in

- [ ] README: five-minute quick start, results, interpretation, limits, choices that could favour us, corrections log.
- [ ] Copy the coding-agent sessions into `sessions/`. Final commit. Tell the user what is left for them: rotate the Linkup key, create and share the GitHub repo, the 30 spot-checks.
