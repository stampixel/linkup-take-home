"""One agent run: plan, search, extract, judge, follow up, answer.

Code owns the loop and every limit. Each paid call reserves its worst case before it starts (Linkup list price;
for Claude, the prompt estimate plus max_tokens at output price) and swaps in the actual cost when it ends.
A call that fails or is cut off without a known cost keeps its reservation. So the cost cap holds even when
calls run in parallel, and money is always held back for the final text. Nothing new starts after the deadline.
"""

from __future__ import annotations

import asyncio
import contextvars
import datetime as dt
import json
import os
import pathlib
import re
import time
import uuid
from dataclasses import dataclass, field

import jsonschema

from .config import EFFORTS, Effort, Features, SEARCH_PRICE, load_env
from .ledger import NUMBER, _SCALE, Evidence, Ledger, Slot, Verdict, is_official, parse_number, same_row, same_value, to_float
from .linkup import LinkupClient, SearchHit
from .llm import AnthropicModel, ModelClient, ModelError, ModelReply, price
from .steps import (MAX_HIT_CHARS, MAX_LIST_PAGE_CHARS, MAX_PAGE_CHARS, MAX_TOKENS, FetchSpec, ListSpec, SearchSpec, check, discover, extract, follow_up, pick_page, plan, read_list, to_candidates,
                    to_evidence, write_text)
from .text import find_date, normalize
from .trace import Trace

FETCH_PRICE_PLAIN = 0.001
SYSTEM_ALLOWANCE = 2500  # characters of system prompt and schema counted in every model estimate
TYPICAL_HIT_CHARS = 1000  # used only to decide whether a search's extraction will be affordable
MIN_TIME_TO_START = 0.5  # seconds; nothing new starts with less time left
MAX_CHECKED_SHOWN = 20


@dataclass
class RunResult:
    id: str
    query: str
    effort: str
    status: str  # completed, partial (output does not match the schema) or failed
    text: str
    structured: dict | None
    grounding: list[dict]
    unfilled: list[str]
    stop_reason: str  # complete, rounds, limits, budget, time, nothing_to_try, error
    cost_linkup: float
    cost_model: float
    usage: dict
    seconds: float
    trace: str
    schema_valid: bool | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "query": self.query,
            "effort": self.effort,
            "status": self.status,
            "output": {"text": self.text, "structured": self.structured, "grounding": self.grounding, "unfilled": self.unfilled},
            "stopReason": self.stop_reason,
            "schemaValid": self.schema_valid,
            "costDollars": {"total": round(self.cost_linkup + self.cost_model, 6), "linkup": round(self.cost_linkup, 6), "model": round(self.cost_model, 6)},
            "usage": self.usage,
            "seconds": round(self.seconds, 2),
            "trace": self.trace,
            "error": self.error,
        }


@dataclass
class _State:
    effort: Effort
    deadline: float
    trace: Trace
    linkup_cost: float = 0.0
    model_cost: float = 0.0
    searches: int = 0
    fetches: int = 0
    rounds: int = 0
    usage: dict = field(default_factory=lambda: {"searches": 0, "fetches": 0, "rounds": 0, "modelCalls": 0, "inputTokens": 0, "outputTokens": 0})
    seen: dict[str, SearchHit] = field(default_factory=dict)
    fetched: set[str] = field(default_factory=set)
    checked: dict[str, list[str]] = field(default_factory=dict)  # slot id -> URLs read for it
    attempts: dict[str, int] = field(default_factory=dict)
    failures: dict[str, int] = field(default_factory=dict)
    departure_checked: set[str] = field(default_factory=set)  # "slot|value" pairs already searched for a departure
    deep_used: int = 0
    checker_done: bool = False
    lists: dict[str, ListSpec] = field(default_factory=dict)  # marker -> list being built
    features: Features = field(default_factory=Features)
    held: float = 0.0  # extraction cost held for searches bought but not yet read
    round_lists: dict = field(default_factory=dict)  # marker -> {"tried": bool, "added": int} for the current round
    list_locks: dict = field(default_factory=dict)  # marker -> lock, so one list's discovery calls see each other's rows
    stop: str | None = None
    tool_calls: int = 0
    tool_errors: list = field(default_factory=list)  # the error of every search or page read that failed
    model_error: str | None = None  # the last model failure

    @property
    def spent(self) -> float:
        return self.linkup_cost + self.model_cost

    def affordable(self, cost: float, final: bool = False) -> bool:
        reserve = 0.0 if final else self.effort.answer_reserve
        return self.spent + self.held + cost <= self.effort.cost_cap - reserve + 1e-12

    def time_left(self) -> float:
        return self.deadline - time.monotonic()


def _estimate(model_name: str, chars_in: int, max_tokens: int) -> float:
    """Worst-case cost of one model call: a generous prompt estimate plus the full output allowance."""
    return price(model_name, input_tokens=(chars_in + SYSTEM_ALLOWANCE) // 2 + 600, output_tokens=max_tokens)


_CALL: contextvars.ContextVar = contextvars.ContextVar("model_call", default=None)  # the reservation the current model call runs under


class _Metered:
    """The model client, held to the cost cap. A step reserves money from an estimate of its prompt; here the finished
    prompt is known, so a longer one tops the reservation up, or is not sent if that would pass the cap."""

    def __init__(self, inner: ModelClient) -> None:
        self.inner = inner

    async def ask(self, *, step: str, model: str, system: str, user: str, schema: dict, max_tokens: int, effort: str) -> ModelReply:
        call = _CALL.get()
        if call is not None:
            chars = max(0, len(system) + len(user) + len(json.dumps(schema)) - SYSTEM_ALLOWANCE)
            extra = _estimate(model, chars, max_tokens) - call["reserved"]
            if extra > 0:
                state = call["state"]
                if not state.affordable(extra, final=call["final"]):
                    raise ModelError(f"{step}: the prompt was longer than planned and would pass the cost cap, so it was not sent")
                state.model_cost += extra
                call["reserved"] += extra
        return await self.inner.ask(step=step, model=model, system=system, user=user, schema=schema, max_tokens=max_tokens, effort=effort)


def _reply_of(result) -> ModelReply | None:
    if isinstance(result, ModelReply):
        return result
    if isinstance(result, tuple):
        return next((x for x in result if isinstance(x, ModelReply)), None)
    return getattr(result, "reply", None)


async def _ask(state: _State, step: str, call, model_name: str, chars_in: int, max_tokens: int, final: bool = False):
    """Run one model step if the clock and budget allow. Returns its result, or None."""
    if state.time_left() <= MIN_TIME_TO_START:
        state.trace.event("skipped", step=step, why="time")
        state.stop = state.stop or "time"
        return None
    reserved = _estimate(model_name, chars_in, max_tokens)
    if not state.affordable(reserved, final=final):
        state.trace.event("skipped", step=step, why="budget", reserve=round(reserved, 6), spent=round(state.spent, 6))
        state.stop = state.stop or "budget"
        return None
    state.model_cost += reserved
    held = {"state": state, "reserved": reserved, "final": final}
    token, began = _CALL.set(held), time.monotonic()
    try:
        result = await asyncio.wait_for(call(), timeout=state.time_left())
    except AssertionError:
        state.model_cost -= held["reserved"]
        raise  # a test double ran out of script: never hide it
    except ModelError as exc:
        state.model_cost += exc.cost - held["reserved"]
        state.model_error = str(exc)
        state.usage["modelCalls"] += 1
        state.usage["inputTokens"] += exc.input_tokens
        state.usage["outputTokens"] += exc.output_tokens
        state.trace.event("error", step=step, model=model_name, error=str(exc), input_tokens=exc.input_tokens, output_tokens=exc.output_tokens,
                          cost=round(exc.cost, 6), seconds=round(time.monotonic() - began, 2))
        return None
    except (asyncio.TimeoutError, TimeoutError):
        state.model_error = f"{step}: timed out"
        state.trace.event("error", step=step, model=model_name, error="timed out; counted at the reserved cost, tokens unknown", cost=round(held["reserved"], 6),
                          seconds=round(time.monotonic() - began, 2))
        state.stop = state.stop or "time"
        return None
    except Exception as exc:  # the API can fail in many ways; a failed step must not crash the run
        state.model_error = f"{type(exc).__name__}: {exc}"
        state.trace.event("error", step=step, model=model_name, error=f"{type(exc).__name__}: {exc}; counted at the reserved cost, tokens unknown",
                          cost=round(held["reserved"], 6), seconds=round(time.monotonic() - began, 2))
        return None
    finally:
        _CALL.reset(token)
    reply = _reply_of(result)
    if reply is None:
        state.model_cost -= held["reserved"]
        return result
    state.model_cost += reply.cost - held["reserved"]
    state.usage["modelCalls"] += 1
    state.usage["inputTokens"] += reply.input_tokens
    state.usage["outputTokens"] += reply.output_tokens
    state.trace.event("model", step=step, model=reply.model, input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
                      cost=round(reply.cost, 6), seconds=round(reply.seconds, 2))
    return result


def _note_attempt(state: _State, slot_ids: list[str], hits: list[SearchHit], failed: bool) -> None:
    for sid in slot_ids:
        state.attempts[sid] = state.attempts.get(sid, 0) + 1
        if failed:
            state.failures[sid] = state.failures.get(sid, 0) + 1
        bucket = state.checked.setdefault(sid, [])
        for h in hits:
            if h.url not in bucket:
                bucket.append(h.url)


async def _do_search(state: _State, linkup, spec: SearchSpec, reserved: float) -> list[SearchHit]:
    max_results = 20 if len(spec.slot_ids) > 1 else 10
    state.tool_calls += 1
    began = time.monotonic()
    try:
        response = await linkup.search(spec.query, depth=spec.depth, max_results=max_results, include_domains=spec.include_domains, from_date=spec.from_date)
    except asyncio.CancelledError:
        state.tool_errors.append("search cut off by the time limit")
        state.trace.event("search", query=spec.query, depth=spec.depth, slots=spec.slot_ids, include_domains=spec.include_domains, from_date=spec.from_date,
                          hits=0, cost=reserved, seconds=round(time.monotonic() - began, 2), error="cut off by the time limit; counted at list price", raw=None)
        raise
    if response.error:
        state.tool_errors.append(response.error)
    state.linkup_cost += response.cost - reserved
    raw = state.trace.raw("search", response.raw) if response.raw is not None else None
    state.trace.event("search", query=spec.query, depth=spec.depth, slots=spec.slot_ids, include_domains=spec.include_domains, from_date=spec.from_date,
                      hits=len(response.hits), cost=response.cost, seconds=round(response.seconds, 2), error=response.error, raw=raw)
    for h in response.hits:
        state.seen.setdefault(h.url, h)
    _note_attempt(state, spec.slot_ids, response.hits, failed=bool(response.error))
    return response.hits


async def _do_fetch(state: _State, linkup, spec: FetchSpec, reserved: float) -> list[SearchHit]:
    state.tool_calls += 1
    began = time.monotonic()
    try:
        response = await linkup.fetch(spec.url)
    except asyncio.CancelledError:
        state.tool_errors.append("page read cut off by the time limit")
        state.trace.event("fetch", url=spec.url, slots=spec.slot_ids, chars=0, cost=reserved, seconds=round(time.monotonic() - began, 2),
                          error="cut off by the time limit; counted at list price", raw=None)
        raise
    if response.error:
        state.tool_errors.append(response.error)
    state.linkup_cost += response.cost - reserved
    raw = state.trace.raw("fetch", response.raw) if response.raw is not None else None
    state.trace.event("fetch", url=spec.url, slots=spec.slot_ids, chars=len(response.markdown), cost=response.cost,
                      seconds=round(response.seconds, 2), error=response.error, raw=raw)
    if response.error or not response.markdown:
        return []
    seen = state.seen.get(spec.url)
    return [SearchHit(seen.name if seen else spec.url, spec.url, response.markdown, seen.published if seen else None)]


PACK_PREFIX = "run separate web searches for:"


def split_packed(spec: SearchSpec) -> list[SearchSpec]:
    """A many-part search as one search per part (used when the packing feature is off)."""
    q = spec.query.strip()
    if not q.lower().startswith(PACK_PREFIX):
        return [spec]
    parts = [p.strip() for p in q[len(PACK_PREFIX):].split(";") if p.strip()]
    return [SearchSpec(p, spec.depth, list(spec.slot_ids), spec.include_domains, spec.from_date) for p in parts] or [spec]


async def _read_whole_lists(state: _State, linkup, model: ModelClient, worker: str, query: str, ledger: Ledger, today: dt.date) -> None:
    """Find each list's official page and read all of it in one go. If the page is official and complete, it decides the
    list: names picked up elsewhere no longer count. Every row still has to be quoted from the page."""
    for spec in state.lists.values():
        picked = await _ask(state, "pick_page", lambda: pick_page(model, worker, query, list(state.seen.values()), today), worker,
                            130 * min(len(state.seen), 40), MAX_TOKENS["pick_page"])
        site = Slot("_site", "", "list", spec.subject, official_domains=spec.official_domains)
        for url in picked[0] if picked else []:
            # The model may name a page the searches did not return, but such a page can settle the list only on the owner's own site.
            trusted = url in state.seen or is_official(url, site, "")
            cost = FETCH_PRICE_PLAIN + _estimate(worker, MAX_LIST_PAGE_CHARS, MAX_TOKENS["read_list"])
            if state.fetches >= state.effort.fetches or not state.affordable(cost) or state.time_left() <= MIN_TIME_TO_START:
                state.trace.event("skipped", step="read_list", url=url, why="page limit, budget or time")
                break
            state.fetched.add(url)
            state.fetches += 1
            state.usage["fetches"] += 1
            state.linkup_cost += FETCH_PRICE_PLAIN
            try:
                pages = await asyncio.wait_for(_do_fetch(state, linkup, FetchSpec(url, [spec.marker]), FETCH_PRICE_PLAIN), timeout=state.time_left())
            except Exception as exc:
                state.trace.event("error", step="read_list", source=url, error=f"{type(exc).__name__}: {exc}")
                continue
            if not pages:
                continue
            page = pages[0]
            got = await _ask(state, "read_list", lambda: read_list(model, worker, query, spec, page, today), worker,
                             min(len(page.content), MAX_LIST_PAGE_CHARS), MAX_TOKENS["read_list"])
            if got is None:
                continue
            if _take_list(state, ledger, spec, {**got[0], "official": bool(got[0].get("official")) and trusted}, page, query, today):
                break


def _take_list(state: _State, ledger: Ledger, spec: ListSpec, reading: dict, page: SearchHit, query: str, today: dt.date) -> bool:
    """Add the rows a page states. Returns True when the page is official and complete, and so settles the list."""
    items = [i for i in reading.get("items") or [] if isinstance(i, dict)]
    rejected: list[dict] = []
    good = to_candidates([{"name": i.get("name"), "quote": i.get("quote"), "result_index": 0} for i in items], [page], limit=MAX_LIST_PAGE_CHARS, dropped=rejected)
    fields = {(i.get("name") or "").strip(): i.get("fields") or [] for i in items}
    official, on_page, candidates = bool(reading.get("official")), set(), []
    for c in good:
        row = next((k for k, known in enumerate(spec.rows) if same_row(c["name"], known)), None)
        if row is None:
            row = add_row(ledger, spec, c["name"], page, c["quote"], query, today, cap=False)
        base = f"{spec.path}[{row}]"
        on_page.add(row)
        stated = {f.get("field"): f.get("value") for f in fields.get(c["name"], []) if isinstance(f, dict)}
        for name, value in [*((n, stated.get(n)) for n in spec.fields), ("__qualifies", "yes")]:
            if value:
                candidates.append({"slot_id": f"{base}.{name}", "result_index": 0, "value": str(value), "stance": "supports", "quote": c["quote"], "effective_date": ""})
        ledger.add(Evidence(f"{base}.{spec.name_field}", c["name"], "supports", c["quote"], page.url, page.name, published=_published(page, today),
                            official=official, source_text=page.content[:MAX_HIT_CHARS]))
    slots = [s for s in ledger.slots if s.row in on_page and s.id.startswith(f"{spec.path}[")]
    kept, dropped = to_evidence(candidates, [page], slots, today, limit=MAX_LIST_PAGE_CHARS, checks=state.features.checks)
    for e in kept:
        e.official = e.official or official
        ledger.add(e)
    # Most of what the model copied must have checked out before one page may overrule everything else.
    closed = official and bool(reading.get("complete")) and len(good) >= 2 and len(rejected) * 4 <= len(items)
    if closed:
        spec.closed, spec.exhausted = on_page, True
    state.trace.event("read_list", list=spec.path, url=page.url, official=official, complete=bool(reading.get("complete")), closed=closed,
                      rows=[spec.rows[i] for i in sorted(on_page)], dropped=rejected + [{k: d.get(k) for k in ("slot_id", "value", "why")} for d in dropped])
    return closed


async def _run_actions(state: _State, linkup, model: ModelClient, worker: str, query: str, ledger: Ledger, actions: list, today: dt.date) -> None:
    """Buy searches and page reads (only if their reading is affordable too), run them in parallel, then extract evidence."""
    if state.time_left() <= MIN_TIME_TO_START:
        state.trace.event("skipped", step="actions", why="time", count=len(actions))
        state.stop = state.stop or "time"
        return
    if not state.features.packing:
        actions = [part for a in actions for part in (split_packed(a) if isinstance(a, SearchSpec) else [a])]
    if not state.features.official:
        for a in actions:
            if isinstance(a, SearchSpec):
                a.include_domains = None
    jobs = []
    for action in actions:
        if isinstance(action, SearchSpec):
            if action.depth == "deep":
                if state.deep_used >= state.effort.deep:
                    action.depth = "standard"
                else:
                    state.deep_used += 1
            cost = SEARCH_PRICE[action.depth]
            hits_expected = 20 if len(action.slot_ids) > 1 else 10
            hold = _estimate(worker, hits_expected * TYPICAL_HIT_CHARS, MAX_TOKENS["extract"])
            need = cost + hold
            why = "search limit" if state.searches >= state.effort.searches else None if state.affordable(need) else "budget"
            if why:
                state.trace.event("skipped", step="search", query=action.query, why=why)
                continue
            state.searches += 1
            state.usage["searches"] += 1
            state.linkup_cost += cost
            state.held += hold
            jobs.append((action, _do_search(state, linkup, action, cost), hold))
        else:
            hold = _estimate(worker, MAX_PAGE_CHARS, MAX_TOKENS["extract"])
            need = FETCH_PRICE_PLAIN + hold
            if action.url in state.fetched:
                why = "already read"
            elif state.fetches >= state.effort.fetches:
                why = "page limit"
            else:
                why = None if state.affordable(need) else "budget"
            if why:
                state.trace.event("skipped", step="fetch", url=action.url, why=why)
                continue
            state.fetched.add(action.url)
            state.fetches += 1
            state.usage["fetches"] += 1
            state.linkup_cost += FETCH_PRICE_PLAIN
            state.held += hold
            jobs.append((action, _do_fetch(state, linkup, action, FETCH_PRICE_PLAIN), hold))
    if not jobs:
        return
    try:
        results = await asyncio.wait_for(asyncio.gather(*(j[1] for j in jobs), return_exceptions=True), timeout=state.time_left())
    except (asyncio.TimeoutError, TimeoutError):
        state.trace.event("error", step="search", error="timed out; calls counted at list price")
        state.stop = state.stop or "time"
        state.held -= sum(j[2] for j in jobs)
        return
    by_id = {s.id: s for s in ledger.slots}

    async def read(action, hits, hold):
        box = {"hold": hold}  # released just before this read's extraction reserves its own, exact, estimate
        try:
            await _read(action, hits, box)
        finally:
            state.held -= box["hold"]

    async def _read(action, hits, box):
        hold = box["hold"]
        if isinstance(hits, BaseException):
            state.trace.event("error", step="search", source=getattr(action, "query", None) or action.url, error=f"{type(hits).__name__}: {hits}")
            _note_attempt(state, action.slot_ids, [], failed=True)
            return
        for marker in action.slot_ids:
            if marker in state.lists:
                state.round_lists.setdefault(marker, {"tried": False, "added": 0})["tried"] = True
        if not hits:
            return
        new_slots: list[Slot] = []
        for marker in action.slot_ids:
            spec = state.lists.get(marker)
            if spec is None or spec.exhausted:
                continue
            async with state.list_locks.setdefault(marker, asyncio.Lock()):  # each discovery call sees the rows the last one added
                if active_rows(ledger, spec, today) >= spec.max_items:
                    continue
                chars = sum(min(len(h.content), MAX_HIT_CHARS) + len(h.name) + 60 for h in hits)
                if not state.affordable(_estimate(worker, chars, MAX_TOKENS["discover"]) + _estimate(worker, chars + 3000, MAX_TOKENS["extract"]) - hold):
                    state.trace.event("skipped", step="discover", why="budget: new rows could not be checked")
                    continue
                got = await _ask(state, "discover", lambda: discover(model, worker, query, spec, hits, list(spec.rows), today), worker, chars, MAX_TOKENS["discover"])
                if got is None:
                    continue
                added, rejected = [], []
                for c in to_candidates(got[0], hits, dropped=rejected):
                    i = add_row(ledger, spec, c["name"], hits[c["result_index"]], c["quote"], query, today)
                    if i is None:
                        state.trace.event("skipped", step="discover", name=c["name"], why="duplicate or list full")
                    else:
                        if not state.features.official:
                            for e in ledger.evidence.get(f"{spec.path}[{i}].{spec.name_field}", []):
                                e.official = False
                        added.append(c["name"])
                        new_slots += [s for s in ledger.slots if s.row == i and s.id.startswith(f"{spec.path}[{i}].") and not s.id.endswith(f".{spec.name_field}")]
                state.round_lists[marker]["added"] += len(added)
                state.round_lists[marker]["rejected"] = state.round_lists[marker].get("rejected", 0) + len(rejected)
                if active_rows(ledger, spec, today) >= spec.max_items:
                    spec.exhausted = True
                state.trace.event("discover", list=spec.path, added=added, rows=list(spec.rows), dropped=rejected)
        slots = [by_id[i] for i in action.slot_ids if i in by_id] + new_slots
        if not slots:
            return
        page = isinstance(action, FetchSpec)
        limit = MAX_PAGE_CHARS if page else MAX_HIT_CHARS
        chars = sum(min(len(h.content), limit) + len(h.name) + len(h.url) + 40 for h in hits) + 300 * len(slots)
        state.held -= box["hold"]
        box["hold"] = 0.0
        got = await _ask(state, "extract", lambda: extract(model, worker, query, slots, hits, today, page=page), worker, chars, MAX_TOKENS["extract"])
        if got is None:
            return
        candidates, _ = got
        kept, dropped = to_evidence(candidates, hits, slots + _qualifies_of(ledger, slots), today, limit=limit, checks=state.features.checks)
        if not state.features.official:
            for e in kept:
                e.official = False
        added = [e for e in kept if ledger.add(e)]
        state.trace.event("evidence", source=getattr(action, "query", None) or action.url, added=[_ev(e) for e in added],
                          dropped=[{k: d.get(k) for k in ("slot_id", "result_index", "value", "stance", "quote", "why")} for d in dropped])

    await asyncio.gather(*(read(action, hits, hold) for (action, _, hold), hits in zip(jobs, results)))
    # Discovery ends after a round in which searches for the list came back and none of them added a row.
    for marker, seen in state.round_lists.items():
        if seen["tried"] and seen["added"] == 0 and marker in state.lists:
            spec = state.lists[marker]
            if not spec.rows and seen.get("rejected"):
                continue  # nothing found yet and every candidate failed its checks: try again rather than return an empty list
            spec.exhausted = True
    state.round_lists = {}


def _qualifies_of(ledger: Ledger, slots: list[Slot]) -> list[Slot]:
    """The hidden qualifies slots of the rows being read, so a future start date can mark its row as not started."""
    ids = {s.id.rsplit(".", 1)[0] + ".__qualifies" for s in slots if s.row is not None}
    have = {s.id for s in slots}
    return [s for s in ledger.slots if s.id in ids and s.id not in have]


def active_rows(ledger: Ledger, spec: ListSpec, today: dt.date) -> int:
    """Rows found so far that have not been settled as not qualifying."""
    return sum(not _disqualified(ledger, spec, i, today) for i in range(len(spec.rows)))


def _disqualified(ledger: Ledger, spec: ListSpec, i: int, today: dt.date) -> bool:
    if spec.closed is not None and i not in spec.closed:
        return True  # not on the official page that sets out the whole list
    slot = next((s for s in ledger.slots if s.id == f"{spec.path}[{i}].__qualifies"), None)
    if slot is None:
        return False
    v = ledger.judge(slot, today)
    return v.value == "no" and v.confidence in ("high", "medium")


def _off_list(state: _State, slot: Slot) -> bool:
    """The slot belongs to a row that the list's official page has already ruled out."""
    return any(spec.closed is not None and slot.row is not None and slot.id.startswith(f"{spec.path}[") and slot.row not in spec.closed for spec in state.lists.values())


def _ev(e) -> dict:
    return {"slot": e.slot_id, "value": e.value, "stance": e.stance, "url": e.url, "published": e.published, "effective": e.effective, "official": e.official, "quote": e.quote}


_PATH_PART = re.compile(r"([^.\[\]]+)(?:\[(\d+)\])?")


def _parts(path: str) -> list[tuple[str, int | None]]:
    return [(m[1], int(m[2]) if m[2] else None) for m in _PATH_PART.finditer(path)]


def _leaf_schema(schema: dict, path: str) -> dict:
    node = schema
    for name, index in _parts(path):
        node = node.get("properties", {}).get(name, {})
        if index is not None:
            node = node.get("items", {})
    return node


def _set(obj: dict, path: str, value) -> None:
    parts = _parts(path)
    node = obj
    for i, (name, index) in enumerate(parts):
        last = i == len(parts) - 1
        if index is None:
            if last:
                node[name] = value
            else:
                node = node.setdefault(name, {})
        else:
            items = node.setdefault(name, [])
            while len(items) <= index:
                items.append({})
            if last:
                items[index] = value
            else:
                node = items[index]


def _types(node: dict) -> set[str]:
    t = node.get("type", "string")
    return set(t) if isinstance(t, list) else {t}


_UNIT_IN_FIELD = re.compile(r"billion|million|thousand|\bbn\b|\bmn\b|in (?:usd )?(?:m|k|b)\b")


def with_quote_scale(value: str, quote: str) -> float | None:
    """The value as a number, with the scale word the quote puts beside that same number ("3" from "€3 billion" is 3e9).
    A value that already carries its scale, or whose quote gives none, is returned as it is."""
    number = parse_number(value)
    if number is None:
        return None
    for m in NUMBER.finditer(normalize(quote or "")):
        raw = to_float(m[1])
        if raw is not None and abs(raw - number) < 1e-9 and m[2] in _SCALE:
            return raw * _SCALE[m[2]]
    return number


def _coerce(value: str | None, leaf: dict, quotes: list[str] | None = None, name: str = ""):
    """Convert a found value to the schema's type. Returns (value, ok)."""
    if value is None:
        return None, True
    types = _types(leaf)
    if leaf.get("enum"):
        # The answer must be one of the schema's own choices, in its own spelling.
        choice = [o for o in leaf["enum"] if o is not None and normalize(str(o)) == normalize(value)]
        return (choice[0], True) if len(choice) == 1 else (None, False)
    if types == {"null"}:
        return None, True
    if "string" in types:
        return value, True
    if "integer" in types or "number" in types:
        number = parse_number(value)
        if number is not None and not _UNIT_IN_FIELD.search(f"{name} {leaf.get('description', '')}".lower()):
            # The field wants plain units. If the model shortened "€3 billion" to "3", take the scale from its own quote.
            for q in quotes or []:
                scaled = with_quote_scale(value, q)
                if scaled is not None and scaled != number:
                    number = scaled
                    break
        if number is not None:
            return (int(round(number)) if "integer" in types else number), True
    if "boolean" in types:
        low = value.strip().lower()
        if low in ("true", "yes"):
            return True, True
        if low in ("false", "no"):
            return False, True
    if "array" in types:
        # Semicolons are what the model is asked for, and keep "Trinidad and Tobago" whole; anything else is split loosely.
        items = [p.strip() for p in re.split(r";\s*" if ";" in value else r",\s*(?:and\s+)?|\s+(?:and|et|und|y)\s+", value) if p.strip()]
        converted = [_coerce(i, leaf.get("items", {"type": "string"})) for i in items]
        if items and all(ok for _, ok in converted):
            return [v for v, _ in converted], True
    return None, False


def _citation(e) -> dict:
    return {"url": e.url, "title": e.title, "published": e.published.isoformat() if e.published else None, "quote": e.quote}


def _note(state: _State, slot: Slot, v: Verdict) -> str:
    note = v.reason
    attempts = state.attempts.get(slot.id, 0)
    if v.value is None and attempts and state.failures.get(slot.id, 0) == attempts:
        note = "every search for this field failed; " + note
    if v.alternatives:
        note += f"; other values seen: {', '.join(v.alternatives)}"
    if v.ruled_out and v.value is not None:
        note += f"; ruled out: {', '.join(v.ruled_out)}"
    return note


def _grounding(state: _State, slot: Slot, v: Verdict, field_name: str, ok: bool = True) -> dict:
    entry = {"field": field_name, "citations": [_citation(e) for e in v.citations], "confidence": v.confidence if ok else None,
             "note": _note(state, slot, v) if ok else f"found {v.value!r} but it does not fit the schema type"}
    if v.value is None or not ok:
        entry["checked"] = state.checked.get(slot.id, [])[:MAX_CHECKED_SHOWN]
    return entry


def _row_lists(schema: dict, path: str = "") -> list[tuple[str, dict]]:
    """Every list of objects in the schema, with its path and item fields: the places input rows are filled in."""
    out = []
    for name, node in (schema.get("properties") or {}).items():
        here = f"{path}.{name}" if path else name
        if "array" in _types(node) and (node.get("items") or {}).get("properties"):
            out.append((here, node["items"]["properties"]))
        elif "object" in _types(node):
            out += _row_lists(node, here)
    return out


def _may_omit(schema: dict, path: str) -> bool:
    """The schema neither requires this field nor lets it be null, so a missing answer is left out."""
    parent_path, _, name = path.rpartition(".")
    parent = _leaf_schema(schema, parent_path) if parent_path else schema
    leaf = (parent.get("properties") or {}).get(name)
    return leaf is not None and name not in (parent.get("required") or []) and "null" not in _types(leaf)


def _build_output(state: _State, schema, rows, slots, unsupported, verdicts):
    grounding, unfilled = [], []
    if schema is None:
        for s in slots:
            v = verdicts[s.id]
            grounding.append({"question": s.question, "value": v.value, **_grounding(state, s, v, s.id)})
        return None, grounding, unfilled
    structured: dict = {}
    if rows:
        for name, item_props in _row_lists(schema):
            for i, row in enumerate(rows):
                for key, val in row.items():
                    if key in item_props:
                        _set(structured, f"{name}[{i}].{key}", json.loads(json.dumps(val)))
                        grounding.append({"field": f"{name}[{i}].{key}", "citations": [], "confidence": None, "note": "from input"})
    for s in slots:
        v = verdicts[s.id]
        value, ok = _coerce(v.value, _leaf_schema(schema, s.path), [c.quote for c in v.citations], s.path)
        if value is not None or not _may_omit(schema, s.path):
            _set(structured, s.path, value)
        grounding.append(_grounding(state, s, v, s.path, ok))
        if value is None:
            unfilled.append(s.path)
    for u in unsupported:
        _set(structured, u["path"], None)
        unfilled.append(u["path"])
        grounding.append({"field": u["path"], "citations": [], "confidence": None, "note": u["unsupported"]})
    return structured, grounding, unfilled


def _fallback_text(slots: list[Slot], verdicts: dict[str, Verdict]) -> str:
    parts = []
    for s in slots:
        v = verdicts[s.id]
        parts.append(f"{s.question}: {v.value} ({v.confidence} confidence)." if v.value is not None else f"{s.question}: no answer ({v.reason}).")
    return " ".join(parts)


_ROLE_WORDS = re.compile(r"ceo|cto|cfo|coo|cro|chief|founder|president|chair|head|director|lead|employer|owner")
_DATE_WORDS = re.compile(r"date|year|founded|since|announced|released|launch|start|joined|began|appointed|effective|took_office|_on$")
_NUMBER_WORDS = re.compile(r"amount|revenue|funding|raised|count|employees|price|valuation|number|usd|eur|size|total|population")


def _guess_kind(field_name: str, node: dict | None = None) -> str:
    """A field's kind, from its schema first (date formats, numbers, a YYYY-MM-DD description), then its name."""
    node = node or {}
    types = node.get("type") if isinstance(node.get("type"), list) else [node.get("type")]
    if node.get("format") in ("date", "date-time") or "yyyy-mm-dd" in str(node.get("description", "")).lower():
        return "date"
    if set(types) & {"number", "integer"}:
        return "number"
    f = field_name.lower()
    return "date" if _DATE_WORDS.search(f) else "number" if _NUMBER_WORDS.search(f) else "role" if _ROLE_WORDS.search(f) else "other"


def add_row(ledger: Ledger, spec: ListSpec, name: str, hit: SearchHit, quote: str, query: str, today: dt.date | None = None,
            official_domains: list[str] | None = None, cap: bool = True) -> int | None:
    """Turn a discovered item into a row: a name slot with its evidence, one slot per field, and a hidden qualifies slot.
    The cap counts only rows not already settled as not qualifying."""
    today = today or dt.date.today()
    if (cap and active_rows(ledger, spec, today) >= spec.max_items) or any(same_row(name, existing) for existing in spec.rows):
        return None
    i = len(spec.rows)
    spec.rows.append(name)
    base = f"{spec.path}[{i}]"
    name_slot = Slot(id=f"{base}.{spec.name_field}", question=f"{spec.name_field} of {name}", kind="listname", subject=name, row=i)
    ledger.add_slot(name_slot)
    issuer = Slot(id="_issuer", question="", kind="other", subject=spec.subject,
                  official_domains=spec.official_domains if official_domains is None else official_domains)
    published = _published(hit, today)
    ledger.add(Evidence(name_slot.id, name, "supports", quote, hit.url, hit.name, published=published,
                        official=is_official(hit.url, issuer, hit.content[:MAX_HIT_CHARS], hit.name), source_text=hit.content[:MAX_HIT_CHARS]))
    for field_name, node in spec.fields.items():
        hint = f" ({node['description']})" if node.get("description") else ""
        ledger.add_slot(Slot(id=f"{base}.{field_name}", question=f"{field_name.replace('_', ' ')} of {name}{hint}, for this task: {query}",
                             kind=_guess_kind(field_name, node), subject=name, row=i))
    ledger.add_slot(Slot(id=f"{base}.__qualifies", question=f"Does {name} meet every condition of this task: {query}? Answer yes or no.",
                         kind="check", subject=name, row=i))
    return i


def _published(hit: SearchHit, today: dt.date) -> dt.date | None:
    try:
        d = dt.date.fromisoformat(str(hit.published or "")[:10])
        return d if d <= today else None
    except ValueError:
        return find_date(hit.url, hit.name, hit.content[:MAX_HIT_CHARS], today=today)


def list_output(ledger: Ledger, spec: ListSpec, today: dt.date, schema: dict, state: "_State | None" = None):
    """Rows that qualify (or are unknown), renumbered, with grounding per field. Settled "no" rows are dropped."""
    verdicts = ledger.judge_all(today)
    rows, grounding, unfilled = [], [], []
    item_schema = (_leaf_schema(schema, spec.path) or {}).get("items", {})
    for i, name in enumerate(spec.rows):
        q = verdicts.get(f"{spec.path}[{i}].__qualifies")
        if _disqualified(ledger, spec, i, today):
            continue
        unchecked = q is None or q.value != "yes"
        if unchecked:
            if spec.fields and all(verdicts[f"{spec.path}[{i}].{f}"].value is None for f in spec.fields):
                continue  # nothing about this candidate was confirmed: a bare name from discovery is not a row
            if not spec.fields and not any(e.official for e in ledger.evidence.get(f"{spec.path}[{i}].{spec.name_field}", [])):
                continue  # a name-only row needs its qualification checked or an official page naming it
        if len(rows) >= spec.max_items:
            break
        j = len(rows)
        row = {spec.name_field: name}
        name_v = verdicts.get(f"{spec.path}[{i}].{spec.name_field}")
        note = "found by discovery" + (f"; qualifies: {q.value} ({q.confidence})" if q is not None and q.value else "; qualifies: unchecked")
        grounding.append({"field": f"{spec.path}[{j}].{spec.name_field}", "citations": [_citation(e) for e in (name_v.citations if name_v else [])],
                          "confidence": name_v.confidence if name_v else None, "note": note})
        for field_name in spec.fields:
            v = verdicts[f"{spec.path}[{i}].{field_name}"]
            if v.value is None and (state is None or state.features.best_guess):
                v = ledger.best_guess(next(s for s in ledger.slots if s.id == f"{spec.path}[{i}].{field_name}"), today)
            value, ok = _coerce(v.value, (item_schema.get("properties") or {}).get(field_name, {}), [c.quote for c in v.citations], field_name)
            if value is not None or not _may_omit({"properties": {"row": item_schema}}, f"row.{field_name}"):
                row[field_name] = value
            slot = next(s for s in ledger.slots if s.id == f"{spec.path}[{i}].{field_name}")
            entry = _grounding(state, slot, v, f"{spec.path}[{j}].{field_name}", ok) if state else {
                "field": f"{spec.path}[{j}].{field_name}", "citations": [_citation(e) for e in v.citations], "confidence": v.confidence, "note": v.reason}
            grounding.append(entry)
            if value is None:
                unfilled.append(f"{spec.path}[{j}].{field_name}")
        rows.append(row)
    return rows, grounding, unfilled


def worker_groups(slots: list[Slot], size: int = 5) -> list[list[Slot]]:
    """Split open slots into groups of at most `size` rows, in row order; slots with no row form the last group."""
    rows: list[int] = []
    for s in slots:
        if s.row is not None and s.row not in rows:
            rows.append(s.row)
    groups = [[s for s in slots if s.row in rows[i : i + size]] for i in range(0, len(rows), size)]
    loose = [s for s in slots if s.row is None]
    return [g for g in groups if g] + ([loose] if loose else [])


def checker_targets(ledger: Ledger, today: dt.date, limit: int = 10) -> list[Slot]:
    """Conflicts first, then high values resting on a single independent source."""
    verdicts = ledger.judge_all(today)
    conflicts = [s for s in ledger.slots if verdicts[s.id].status == "conflict"]
    thin = [s for s in ledger.slots if verdicts[s.id].confidence == "high" and len(verdicts[s.id].citations) == 1]
    return (conflicts + thin)[:limit]


def departure_searches(state: _State, open_slots: list[Slot], verdicts: dict[str, Verdict], limit: int) -> list[SearchSpec]:
    """For a role whose answer is stale or contested, always check whether that person has left (design section 3)."""
    out: list[SearchSpec] = []
    for slot in open_slots:
        v = verdicts.get(slot.id)
        if len(out) >= limit or slot.kind != "role" or v is None or not v.value or v.status not in ("stale", "conflict"):
            continue
        key = f"{slot.id}|{v.value}"
        if key in state.departure_checked:
            continue
        state.departure_checked.add(key)
        subject = slot.subject or "the organisation"
        query = (f"Has {v.value} left {subject}? Run separate web searches for: {v.value} left {subject}; "
                 f"{v.value} joins new company; {subject} new appointment replaces {v.value}")
        out.append(SearchSpec(query, "standard", [slot.id]))
    return out


def _ordered_urls(state: _State, open_slots: list[Slot]) -> list[str]:
    """URLs read for the open slots first, then everything else seen."""
    first: list[str] = []
    for s in open_slots:
        for url in state.checked.get(s.id, []):
            if url not in first:
                first.append(url)
    return first + [u for u in state.seen if u not in first]


async def run(
    query: str,
    *,
    effort: str = "medium",
    output_schema: dict | None = None,
    input: dict | None = None,
    linkup=None,
    model: ModelClient | None = None,
    trace_dir: str | os.PathLike = "runs",
    today: dt.date | None = None,
    features: Features | None = None,
) -> RunResult:
    if effort not in EFFORTS:
        raise ValueError(f"effort must be one of {sorted(EFFORTS)}")
    config = EFFORTS[effort]
    today = today or dt.date.today()
    if linkup is None or model is None:
        load_env()
    if output_schema is not None:
        jsonschema.validators.validator_for(output_schema).check_schema(output_schema)  # a bad schema fails before anything is spent
    linkup = linkup or LinkupClient(api_key=os.environ["LINKUP_API_KEY"])
    model = _Metered(model or AnthropicModel(api_key=os.environ.get("ANTHROPIC_API_KEY")))
    rows = (input or {}).get("data")

    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    run_dir = pathlib.Path(trace_dir) / run_id
    secrets = [getattr(linkup, "api_key", None), os.environ.get("LINKUP_API_KEY"), os.environ.get("ANTHROPIC_API_KEY")]
    trace = Trace(run_dir, secrets=[s for s in secrets if isinstance(s, str)])
    started = time.monotonic()
    state = _State(config, started + config.time_cap, trace, features=features or Features())
    trace.event("start", query=query, effort=effort, schema=output_schema, rows=rows, today=today)

    def finish(result: RunResult) -> RunResult:
        trace.event("finish", status=result.status, stop=result.stop_reason, cost=result.to_dict()["costDollars"], seconds=round(result.seconds, 2),
                    usage=result.usage, error=result.error)
        (run_dir / "result.json").write_text(json.dumps(result.to_dict(), indent=1, ensure_ascii=False))
        return result

    chars = len(query) + len(json.dumps(output_schema or {})) + len(json.dumps(rows or []))
    planned = await _ask(state, "plan", lambda: plan(model, config.planner, query, output_schema, rows, today, config.first_round_searches),
                         config.planner, chars, MAX_TOKENS["plan"])
    if planned is None:
        return finish(RunResult(run_id, query, effort, "failed", "", None, [], [], "error", state.linkup_cost, state.model_cost, state.usage,
                                time.monotonic() - started, str(run_dir), error=f"planning failed: {state.model_error or state.stop}"))
    if not state.features.official:
        for s in planned.slots:
            s.official_domains = []
        for spec in planned.lists:
            spec.official_domains = []
    ledger = Ledger(planned.slots)
    state.lists = {spec.marker: spec for spec in planned.lists}
    trace.event("plan", slots=[s.__dict__ for s in planned.slots], lists=[{"path": l.path, "subject": l.subject, "official_domains": l.official_domains} for l in planned.lists], searches=[s.__dict__ for s in planned.searches], unsupported=planned.unsupported)

    for extra in planned.searches[config.first_round_searches:]:
        trace.event("skipped", step="search", query=extra.query, why="first-round limit")
    if ledger.slots or state.lists:
        await _run_actions(state, linkup, model, config.worker, query, ledger, planned.searches[: config.first_round_searches], today)
        state.rounds = 1
    if state.lists and state.features.whole_lists:
        await _read_whole_lists(state, linkup, model, config.worker, query, ledger, today)

    include_single = effort != "low"
    while (ledger.slots or state.lists) and state.stop is None:
        open_slots = [s for s in ledger.open_slots(today, include_single=include_single) if not _off_list(state, s)]
        discovery = [spec for spec in state.lists.values() if not spec.exhausted and active_rows(ledger, spec, today) < spec.max_items]
        if config.checker and not state.checker_done and state.rounds < config.rounds and (not open_slots or state.rounds >= config.rounds - 2):
            state.checker_done = True
            targets = checker_targets(ledger, today)
            searches_left = config.searches - state.searches
            if targets and searches_left > 0:
                verdicts = ledger.judge_all(today)
                got = await _ask(state, "check", lambda: check(model, config.planner, targets, verdicts, today), config.planner,
                                 1500 + 700 * len(targets), MAX_TOKENS["check"])
                if got is not None and got[0]:
                    specs = got[0][: min(3, searches_left)]
                    trace.event("check", targets=[s.id for s in targets], searches=[s.__dict__ for s in specs])
                    await _run_actions(state, linkup, model, config.worker, query, ledger, specs, today)
                    state.rounds += 1
                    continue
        if not open_slots and not discovery:
            break
        if state.rounds >= config.rounds:
            state.stop = "rounds"
            break
        searches_left = config.searches - state.searches
        fetches_left = config.fetches - state.fetches
        if searches_left <= 0 and fetches_left <= 0:
            state.stop = "limits"
            break
        verdicts = ledger.judge_all(today)
        more = [SearchSpec(f"{query}. Find more items not in this list: {', '.join(spec.rows)}" if spec.rows else query, "standard", [spec.marker])
                for spec in discovery][: max(0, searches_left)]
        searches_left -= len(more)
        forced = more + (departure_searches(state, open_slots, verdicts, limit=searches_left) if state.features.checks else [])
        searches_left -= len(forced) - len(more)
        if forced:
            trace.event("departure_check", searches=[f.__dict__ for f in forced])
        if (searches_left <= 0 and fetches_left <= 0) or not open_slots:
            if not forced:
                state.stop = "nothing_to_try"
                break
            await _run_actions(state, linkup, model, config.worker, query, ledger, forced, today)
            state.rounds += 1
            continue
        groups = worker_groups(open_slots) if config.workers else [open_slots]
        total = len(open_slots)

        def ask_group(group: list[Slot]):
            share_s = max(1, searches_left * len(group) // total) if searches_left > 0 else 0
            share_f = max(1, fetches_left * len(group) // total) if fetches_left > 0 else 0
            urls = _ordered_urls(state, group)
            return _ask(
                state, "follow_up",
                lambda: follow_up(model, config.planner, group, verdicts, seen_urls=urls, searches_left=share_s, fetches_left=share_f,
                                  today=today, fetched=state.fetched, deep_left=config.deep - state.deep_used),
                config.planner, 3000 + 400 * len(group) + 120 * min(len(urls), 40), MAX_TOKENS["follow_up"],
            )

        replies = await asyncio.gather(*(ask_group(g) for g in groups))
        if all(r is None for r in replies):
            state.stop = state.stop or "error"
            break
        actions, skipped = [], []
        for r in replies:
            if r is not None:
                actions += r[0]
                skipped += r[2]
        searches = [a for a in actions if isinstance(a, SearchSpec)]
        fetches = [a for a in actions if isinstance(a, FetchSpec)]
        actions = searches[:searches_left] + fetches[:fetches_left]  # workers' shares can round up; never exceed the limits
        actions = forced + actions
        trace.event("follow_up", open=[s.id for s in open_slots], actions=[a.__dict__ for a in actions])
        for s in skipped:
            trace.event("skipped", step="follow_up", **s)
        if not actions:
            state.stop = "nothing_to_try"
            break
        await _run_actions(state, linkup, model, config.worker, query, ledger, actions, today)
        state.rounds += 1

    verdicts = ledger.judge_all(today)
    trace.event("verdicts", verdicts={k: {"value": v.value, "confidence": v.confidence, "status": v.status, "ruled_out": v.ruled_out,
                                          "alternatives": v.alternatives, "reason": v.reason} for k, v in verdicts.items()})
    if state.features.best_guess:
        for s in ledger.slots:
            if verdicts[s.id].value is None:
                verdicts[s.id] = ledger.best_guess(s, today)
                if verdicts[s.id].value is not None:
                    trace.event("best_guess", slot=s.id, value=verdicts[s.id].value)
    said = [s for s in ledger.slots if not _off_list(state, s)]
    list_ids = {s.id for s in ledger.slots for spec in state.lists.values() if s.id.startswith(f"{spec.path}[")}
    structured, grounding, unfilled = _build_output(state, output_schema, rows, [s for s in ledger.slots if s.id not in list_ids], planned.unsupported, verdicts)
    for spec in state.lists.values():
        list_rows, list_grounding, list_unfilled = list_output(ledger, spec, today, output_schema or {}, state)
        _set(structured, spec.path, list_rows)
        grounding += list_grounding
        unfilled += list_unfilled

    text = _fallback_text(said, verdicts)
    if said:
        written = await _ask(state, "text", lambda: write_text(model, config.worker, query, said, verdicts, today),
                             config.worker, 600 + 300 * len(said), MAX_TOKENS["text"], final=True)
        if written is not None and written[0]:
            text = written[0]

    schema_valid = None
    if output_schema is not None:
        try:
            jsonschema.validate(structured, output_schema)
            schema_valid = True
        except jsonschema.ValidationError:
            schema_valid = False
    state.usage["rounds"] = state.rounds
    status, error = "partial" if schema_valid is False else "completed", None
    if state.tool_calls and len(state.tool_errors) == state.tool_calls:
        status, error = "failed", f"every search and page read failed; the last error: {state.tool_errors[-1]}"
    return finish(RunResult(run_id, query, effort, status, text, structured, grounding, unfilled, state.stop or "complete",
                            state.linkup_cost, state.model_cost, state.usage, time.monotonic() - started, str(run_dir), schema_valid, error))
