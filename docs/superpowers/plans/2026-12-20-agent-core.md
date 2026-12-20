# Linkup Agent core: implementation plan (milestone 1 of 4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a working agent at low and medium effort: evidence table, search loop, budget caps, trace, command line.

**Architecture:** code owns the loop, the evidence table and every rule. The model is called for four narrow jobs (plan, extract, choose follow-ups, write text), each with a fixed JSON reply shape.
Linkup and the model sit behind small interfaces, so tests run on recorded Linkup responses and a scripted model, with no keys.

**Tech Stack:** Python 3.11+, uv, `anthropic`, `httpx`, `jsonschema`, `pytest`.

**Spec:** `docs/superpowers/specs/2026-12-20-linkup-agent-design.md`

Later milestones, each with its own plan: 2 benchmark runner and scoring; 3 high effort (workers, checker, `deep`); 4 task set, runs, README.

## Global Constraints

- Web access only through Linkup `/v1/search` and `/v1/fetch`.
- Hard caps at list price, model cost included: low $0.025, 45 s, 2 rounds, 3 searches, 2 fetches; medium $0.10, 120 s, 4 rounds, 10 searches, 8 fetches.
- Low keeps one search for follow-up. Follow-up order: missing, then conflicting, then stale roles.
- Models: low uses `claude-haiku-5-5` everywhere. Medium uses `claude-sonnet-5-5` to plan and choose follow-ups, `claude-haiku-5-5` to extract and write.
- Prices: Linkup search $0.005 (`deep` $0.05), +$0.001 for `structured`/`sourcedAnswer`; fetch $0.001, +$0.001 with `schema`, $0.005 with `renderJs`.
  Haiku 5.5 $0.10 in / $0.50 out / $0.01 cache read per million tokens (prompts over 100k: $0.50 / $2.50 / $0.05). Sonnet 5.5 $2 / $10 / $0.10.
- Model calls use structured outputs (`output_config.format`). The Anthropic client is built with an explicit `base_url` (default `https://api.anthropic.com`), so a stray `ANTHROPIC_BASE_URL` cannot redirect it.
- Keys come from the project `.env` or the environment and are never written to traces or logs.
- Confidence labels, copy detection, dates and "ruled out" logic live in code, never in prompts.

## Review Focus

1. A Linkup result with no `publishedAt` and no date in its URL or text: age is unknown, so the evidence can reach "medium" at most for a role.
2. The model returns a quote that is not word for word in the page text (whitespace and HTML entities aside): the evidence is dropped, and the trace says why.
3. The model asks for more searches than remain: extras are dropped, never run.
4. Linkup errors or times out: logged, counted as spent if billed, and the loop continues or stops cleanly. It never crashes the run.
5. Ten copies of one press release: counted as one source.

---

### Task 1: Project, config and Linkup client

**Files:**
- Create: `pyproject.toml`, `linkup_agent/__init__.py`, `linkup_agent/config.py`, `linkup_agent/linkup.py`
- Test: `tests/test_linkup.py`, `tests/fakes.py`

**Interfaces:**
- Produces: `Effort` dataclass and `EFFORTS: dict[str, Effort]`. `load_env(path=".env") -> None` sets missing variables only.
  `SearchHit(name, url, content, published: str | None)`. `LinkupClient.search(q, *, depth, max_results=10, include_domains=None, from_date=None) -> SearchResponse(hits, cost, seconds, raw, error)`.
  `LinkupClient.fetch(url, *, schema=None, render_js=False) -> FetchResponse(markdown, data, cost, seconds, raw, error)`.
  `FakeLinkup(recorded: dict[str, dict])` with the same methods, returning recorded raw bodies by query or URL.

- [ ] Write `test_search_cost_and_parse`: a recorded `standard` body parses into 10 hits, cost 0.005. `test_fetch_schema_cost`: cost 0.002, `data` passed through.
  `test_http_error_returns_error_not_raise`: an HTTP 500 gives an `error` string and cost 0.
- [ ] Run `uv run pytest tests/test_linkup.py -v`. Expect import failure.
- [ ] Implement with `httpx.AsyncClient`, a 10-per-second limiter and a 60 s timeout. Billed only on 2xx.
- [ ] Run the tests. Expect pass.

### Task 2: Text helpers

**Files:**
- Create: `linkup_agent/text.py`
- Test: `tests/test_text.py`

**Interfaces:**
- Produces: `normalize(s) -> str` (unescape HTML, collapse whitespace, lowercase). `quote_in(quote, content) -> bool`.
  `find_date(url, title, content) -> date | None` (ISO date, `/2026/12/14/`, "Dec. 14, 2026", "14 December 2026").
  `copy_key(title, content) -> str` (same normalised title, or 5-word shingle Jaccard ≥ 0.6, maps to one key). `host(url) -> str`.

- [ ] Tests: `quote_in` accepts `&#x27;` against `'` and line breaks, and rejects a changed digit.
  `find_date` reads the four formats and returns `None` for "2026 revenue".
  Two of the recorded Submittable releases (businessinsider, newsnetmedia) share a copy key, and the Snowflake release does not.
- [ ] Implement, then run `uv run pytest tests/test_text.py -v`. Expect pass.

### Task 3: Evidence table and judging rules

**Files:**
- Create: `linkup_agent/ledger.py`
- Test: `tests/test_ledger.py`

**Interfaces:**
- Consumes: `text.normalize`, `text.copy_key`.
- Produces: `Slot(id, question, kind, row: int | None, path: str, official_domains: list[str])`, where kind is one of `role`, `number`, `date`, `registry`, `list`, `other`.
  `Evidence(slot_id, value: str | None, stance: "supports" | "rules_out", quote, url, title, published: date | None, effective: date | None, official: bool, copy_key)`.
  `Verdict(value, confidence: "high" | "medium" | "low" | None, status: "settled" | "missing" | "conflict" | "stale" | "single", citations: list[Evidence], ruled_out: list[str], alternatives: list[str], reason: str)`.
  `Ledger.add(ev) -> bool` (False if duplicate). `Ledger.judge(slot, today: date) -> Verdict`. `Ledger.open_slots(today) -> list[Slot]`, ordered missing, conflict, stale.
  `is_official(url, slot) -> bool`: host matches the slot's `official_domains`, a fixed registry and regulator list, or a wire service whose page names the subject.

- [ ] Write one test per rule, using values from the recorded probes:
  - `test_stripe_ruled_out`: three old or undated "Patil is CTO" items plus one 2025-10-02 "former Stripe CTO" gives value `None`, `ruled_out == ["Rahul Patil"]`, status `missing`.
  - `test_humke_official_recent_wins`: undated "Employ" (theorg), LinkedIn "Hat Creek" (start 2025-12-01) and a 2026-12-14 Submittable release give "Submittable", confidence `high`.
  - `test_copies_count_once`: two unofficial copies of one article give `medium`.
  - `test_role_needs_recent_date`: an official but undated role page gives `medium`.
  - `test_future_start_not_current`: effective 2027-02-08 for a successor while Lagarde is supported gives Lagarde.
  - `test_equal_conflict_is_low`: two undated unofficial values give `low`, with the other value in `alternatives`.
  - `test_number_two_sources_high`: two independent sources agreeing on "478.8 billion" and "$478,834 million" give `high`.
- [ ] Run and watch them fail, implement `ledger.py` to the confidence table in spec §3, then run them again and watch them pass.

### Task 4: Model client

**Files:**
- Create: `linkup_agent/llm.py`
- Test: `tests/test_llm.py`

**Interfaces:**
- Produces: `ModelReply(data: dict, input_tokens, output_tokens, cache_read_tokens, cost, seconds, model)`.
  `ModelClient.ask(*, model, system, user, schema, max_tokens, effort) -> ModelReply`. `price(model, usage) -> float`.
  `AnthropicModel(api_key, base_url)` implements it. Haiku runs with thinking off. Sonnet runs adaptive at `low` effort.
  `FakeModel(script: dict[str, list[dict]])` returns scripted replies by step name, with token counts sized from the input.

- [ ] Tests: `price` for Haiku at 4,000 in / 500 out is $0.00065. The prompt crossing 100k tokens uses the higher Haiku rate.
  `FakeModel` replays steps in order and raises when a step's script runs out.
- [ ] Implement, then run the tests. `AnthropicModel` gets no live test in this task.

### Task 5: The four model steps

**Files:**
- Create: `linkup_agent/steps.py`
- Test: `tests/test_steps.py`

**Interfaces:**
- Consumes: `ModelClient`, `Slot`, `Evidence`, `SearchHit`.
- Produces:
  - `plan(model, query, output_schema, rows, today) -> Plan(slots, searches: list[SearchSpec])`. `SearchSpec(query, depth, slot_ids, include_domains, from_date)`. Each leaf of `output_schema` per row becomes a slot, and the model supplies its question, kind and official domains.
  - `extract(model, slots, hits) -> list[dict]`: raw candidate evidence, not yet checked.
  - `follow_up(model, open_slots, verdicts, remaining) -> list[SearchSpec | FetchSpec]`.
  - `write_text(model, query, verdicts) -> str`.
- [ ] Tests with `FakeModel`: the plan for a two-row schema gives four slots with paths `rows[0].ceo` etc. Extract output that cites an unknown `slot_id` is dropped.
  `follow_up` keeps `include_domains` only when it is a plain hostname.
- [ ] Implement prompts and schemas. Prompts say what to do, never how to judge confidence. Then run the tests.

### Task 6: Loop, budget, trace, result and command line

**Files:**
- Create: `linkup_agent/loop.py`, `linkup_agent/trace.py`, `linkup_agent/cli.py`
- Modify: `linkup_agent/__init__.py` to export `run` and `RunResult`
- Test: `tests/test_loop.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: all of the above.
- Produces: `async run(query, *, effort="medium", output_schema=None, input=None, linkup=None, model=None, trace_dir="runs", today=None) -> RunResult`.
  `RunResult` serialises as `{id, status, output: {text, structured, grounding, unfilled}, stopReason, costDollars: {total, linkup, model}, usage, seconds, trace}`.
  Grounding entries are `{field, citations: [{url, title, published, quote}], confidence, note}`.
  Stop reasons: `complete`, `budget`, `rounds`, `time`, `error`. Command: `linkup-agent run QUERY [--effort] [--schema FILE] [--data FILE] [--out FILE]`.
- [ ] Tests with fakes and recorded probes:
  - `test_stripe_low_returns_null_with_reason`: structured `{"name": null}`, `unfilled == ["name"]`, at most 3 searches, cost ≤ 0.025.
  - `test_humke_low_picks_submittable_high`.
  - `test_budget_drops_extra_searches`: the scripted model asks for 6 searches, 3 run, and the trace has a `skipped` event.
  - `test_trace_has_no_key`: the trace file does not contain the Linkup key string.
  - `test_linkup_error_does_not_crash`: status `completed`, and the slot is `missing` with a reason.
  - `test_cli_writes_result_json`.
- [ ] Implement the loop: round 1 runs the plan's searches, clipped to the effort cap and the low-effort reserve. Then extract, check quotes, add to the ledger, judge.
  While slots are open and round, search, time and cost limits allow: follow up, extract, judge. Then build the structured output from verdicts, write the text, and save the result plus `trace.jsonl` and `raw/` in `runs/<id>/`.
  Before each paid call, check the cost (Linkup price, or model input ≈ characters / 4 plus `max_tokens` at output price) against remaining budget minus a $0.002 reserve for the final text.
- [ ] Run the full suite, `uv run pytest -q`. Expect every test to pass.
- [ ] With a Claude key: run three live questions at low (Stripe, Humke, Mistral SIREN) and one 6-row enrichment at medium. Check the cost and trace of each.
