# High effort and list building: implementation plan (milestone 3 of 4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `--effort high` works within $0.50 and 5 minutes, and tasks that ask the agent to find a list (an array of objects with no input rows) return verified rows with a source per field.

**Architecture:** both build on the existing loop and evidence table. High effort adds three actions to it: parallel follow-up workers, Linkup `deep` searches, and a checker round.
List building adds a discovery step that turns candidates into rows, and a hidden "qualifies" slot per row.

**Tech Stack:** as milestones 1 and 2.

**Spec:** `docs/superpowers/specs/2026-12-20-linkup-agent-design.md`, section 3 ("Effort levels", "List-building tasks")

## Global Constraints

- High effort: cost cap $0.50, time cap 300 s, 8 rounds, 30 searches (at most 2 `deep`, $0.05 each), 25 page reads. Planner, follow-up and checker on Claude Sonnet 5.5; extraction and text on Claude Haiku 5.5. Answer reserve $0.004.
- Workers (high only): open slots are split into groups of at most 5 rows. Each group gets its own follow-up call, and they run at the same time. They share the search and page limits in proportion, and write to the one evidence table.
- Checker (high only): runs once, when no slots are open or two rounds remain. It covers up to 10 slots: conflicts first, then "high" values resting on one independent source.
  It sees only each question, value and evidence, and may write up to 3 searches, inside the caps. Its evidence goes through the same checks. A slot it unsettles reopens for the remaining rounds.
- Lists: a schema array of objects with no input rows is a list. Its first string property is the row's name. Rows stop at the schema's `maxItems`, or 12 if none is given.
  Discovery searches run until a round adds no new name or the limits run out (low: one discovery round). Each found name becomes a row, with one slot per other item field plus a hidden slot asking whether the row meets the task's conditions.
  A row whose "qualifies" verdict is a settled "no" is dropped. A row with no settled answer is kept, and its unknown fields are `null`.
- A candidate counts only if its quote appears word for word in the page and names it.

## Review Focus

1. A list schema whose items have no string property: the list is reported unsupported, not guessed.
2. Discovery that returns the same company under two spellings ("Acme" and "Acme Inc."): one row.
3. More candidates than `maxItems`: the extras are ignored, in the order found, and the trace says so.
4. The checker finds nothing new: the verdicts and labels are unchanged.
5. A high-effort run whose model calls are slow: it stops at 300 s with a partial result, never over.

---

### Task 1: High effort settings, deep searches and workers

**Files:** Modify `linkup_agent/config.py`, `linkup_agent/steps.py` (`follow_up` accepts `deep_left`), `linkup_agent/loop.py`. Test: `tests/test_high.py`

**Interfaces:**
- Produces: `EFFORTS["high"]` with new `Effort` fields `deep: int`, `workers: bool`, `checker: bool` (low and medium: 0, False, False). `follow_up(..., deep_left: int = 0)` allows depth "deep" only while `deep_left > 0`.
  `worker_groups(open_slots, size=5) -> list[list[Slot]]`, grouped by row in order, with slots that have no row grouped last.
- [ ] Tests: high is accepted by the command line. A scripted follow-up asking for 3 deep searches runs 2. Twelve open rows give three follow-up calls in one round. Total cost stays at or under $0.50.

### Task 2: Checker

**Files:** Modify `linkup_agent/steps.py` (`check`), `linkup_agent/loop.py`. Test: `tests/test_high.py`

**Interfaces:**
- Produces: `check(model, model_name, slots, verdicts, today) -> tuple[list[SearchSpec], ModelReply]`. `checker_targets(ledger, today, limit=10) -> list[Slot]`.
- [ ] Tests: the targets are conflicts first, then single-source highs. A check that turns up a newer "rules out" item reopens the slot, and the loop follows it up. A check that finds nothing leaves the verdicts unchanged. Low and medium never run it.

### Task 3: List building

**Files:** Modify `linkup_agent/steps.py` (`schema_slots`, `plan`, new `discover`), `linkup_agent/loop.py` (rows created during the run, output assembly). Test: `tests/test_lists.py`

**Interfaces:**
- Produces: `ListSpec(path, name_field, fields, max_items)`. `Plan.lists: list[ListSpec]`. `discover(model, model_name, query, spec, hits, known_names, today) -> tuple[list[dict], ModelReply]`.
  `add_row(ledger, spec, name, evidence) -> int | None` creates slots `path[i].field` and `path[i].__qualifies`. The output drops rows whose qualifies verdict is a settled "no", and renumbers the rest.
- [ ] Tests: two discovery hits naming "Acme" and "Acme Inc." give one row. A candidate whose quote is not in the page is dropped. Rows stop at `maxItems`. A row with a settled "no" is dropped from the output, and an unknown one is kept with `null`s.
  A second discovery round that finds nothing new stops discovery. An item schema with no string property is reported unsupported.
- [ ] Live trial: two new practice list tasks in `tasks/dev.jsonl`, plus `bench run` at high effort for Linkup and Exa on the practice set. Read every disagreement.
