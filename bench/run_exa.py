"""Exa Agent through its direct API, streamed, keeping every event.

Money rules: the list price is reserved before the request. A run that was created is never paid for twice: if the
stream breaks after creation, the run is fetched by id instead. If no run was created (the request was refused or never
sent), nothing is stored and the reservation is released, so the task can be retried. Timing runs from the request to
the final event, with an overall deadline per effort level.
"""

from __future__ import annotations

import asyncio
import json
import os
import time

import httpx

from linkup_agent.config import load_env

from .records import RunRecord, from_exa
from .spend import AGENT_PRICE, ExaSpend
from .store import Store
from .tasks import Task

API = "https://api.exa.ai"
TIMEOUT = {"minimal": 300, "low": 300, "medium": 600, "high": 1800, "xhigh": 3600}
TERMINAL = {"agent_run.completed", "agent_run.failed", "agent_run.cancelled"}


class RunNotStarted(RuntimeError):
    """Exa refused the request or it never arrived: no run exists, nothing was billed, nothing is stored."""


async def _stream(http: httpx.AsyncClient, body: dict, key: str, events: list[dict], start: float) -> None:
    headers = {"x-api-key": key, "content-type": "application/json", "accept": "text/event-stream"}
    async with http.stream("POST", f"{API}/agent/runs", headers=headers, json=body, timeout=120) as response:
        if response.status_code >= 300:
            text = (await response.aread()).decode(errors="replace")[:500]
            raise RunNotStarted(f"HTTP {response.status_code}: {text}")
        current: dict = {}
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                current["event"] = line[6:].strip()
            elif line.startswith("data:"):
                try:
                    current["data"] = json.loads(line[5:])
                except json.JSONDecodeError:
                    current["data"] = line[5:].strip()
            elif not line.strip() and current:
                current["t"] = round(time.monotonic() - start, 3)
                events.append(current)
                current = {}
                if events[-1].get("event") in TERMINAL:
                    return


async def _poll(http: httpx.AsyncClient, run_id: str, key: str, deadline: float) -> dict | None:
    while time.monotonic() < deadline:
        try:
            r = await http.get(f"{API}/agent/runs/{run_id}", headers={"x-api-key": key}, timeout=60)
            if r.status_code == 200 and r.json().get("status") in ("completed", "failed", "cancelled"):
                return r.json()
        except (httpx.HTTPError, ValueError):
            pass
        await asyncio.sleep(4)
    return None


def _run_id(events: list[dict]) -> str | None:
    return next((e["data"].get("id") for e in events if isinstance(e.get("data"), dict) and str(e["data"].get("id", "")).startswith("agent_run")), None)


async def run_exa(task: Task, effort: str, store: Store, *, http: httpx.AsyncClient | None = None, spend: ExaSpend | None = None,
                  api_key: str | None = None, force: bool = False, system: str = "exa") -> RunRecord:
    """`system` is the label the run is stored under (exa, or exa-r2 / exa-r3 for repeat runs)."""
    if store.has(system, effort, task.id) and not force:
        return store.load(system, effort, task.id)
    spend = spend or ExaSpend()
    price = AGENT_PRICE[effort]
    if api_key is None:
        load_env()
        api_key = os.environ["EXA_API_KEY"]
    body = {"query": task.query, "effort": effort}
    if task.output_schema:
        body["outputSchema"] = task.output_schema
    if task.data:
        body["input"] = {"data": task.data}
    rid = await spend.reserve(price, task.id, f"agent:{effort}")
    own = http is None
    http = http or httpx.AsyncClient()
    events: list[dict] = []
    start = time.monotonic()
    deadline = start + TIMEOUT[effort]
    run, error = None, None
    try:
        for attempt in (1, 2):
            try:
                async with asyncio.timeout(TIMEOUT[effort]):
                    await _stream(http, body, api_key, events, start)
                break
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                if attempt == 2 or _run_id(events):
                    error = f"{type(exc).__name__}: {exc}"
                    break  # the request was never sent: safe to try once more, never twice
            except (httpx.HTTPError, TimeoutError, RunNotStarted) as exc:
                error = f"{type(exc).__name__}: {exc}"
                break
        run_id = _run_id(events)
        if run_id is None:
            spend.settle(rid, None, 0.0)
            raise RunNotStarted(error or "no run was created")
        final = next((e for e in reversed(events) if e.get("event") in TERMINAL), None)
        run = final["data"] if final and isinstance(final.get("data"), dict) else None
        if run is None:
            run = await _poll(http, run_id, api_key, deadline)  # the stream broke after the run began: fetch it, never pay again
    except RunNotStarted:
        raise
    except BaseException:
        # Cancelled or crashed after a run may have begun: keep the reservation at list price and re-raise.
        spend.settle(rid, _run_id(events), price)
        raise
    finally:
        if own:
            await http.aclose()
    seconds = time.monotonic() - start
    run_id = _run_id(events)
    status = (run or {}).get("status")
    cost = ((run or {}).get("costDollars") or {}).get("total")
    if status == "completed":
        out = run.get("output") or {}
        record = RunRecord(system, effort, task.id, "completed", out.get("structured"), out.get("text") or "", from_exa(run),
                           float(cost if cost is not None else price), seconds, None, None, run.get("stopReason"), {"run_id": run_id, "usage": run.get("usage")})
    else:
        message = error or json.dumps((run or {}).get("error") or {"status": status or "no final event before the deadline"})
        record = RunRecord(system, effort, task.id, "failed", None, "", {}, float(cost) if cost is not None else price, seconds, None, message,
                           (run or {}).get("stopReason"), {"run_id": run_id})
    spend.settle(rid, run_id, record.cost)
    events_path = store.path(system, effort, task.id).with_suffix(".events.json")
    events_path.parent.mkdir(parents=True, exist_ok=True)
    events_path.write_text(json.dumps(events, indent=1, ensure_ascii=False))
    record.extra["events_path"] = str(events_path)
    return store.save(record, run or {"events_only": True})
