"""Same-query index test: one plain query per task to Linkup and to Exa search, same result count, and a check of
whether each known answer appears anywhere in the returned text. It compares the indexes, not the agents."""

from __future__ import annotations

import json
import os
import time

import httpx

from linkup_agent.config import load_env
from linkup_agent.linkup import LinkupClient

from .match import value_in

from .spend import SEARCH_PRICE, ExaSpend
from .store import Store
from .tasks import Task

RESULTS = 10


def found(gold, text: str) -> bool:
    options = gold["any"] if isinstance(gold, dict) and "any" in gold else [gold]
    for g in options:
        if isinstance(g, list):
            if all(found(x, text) for x in g):
                return True
            continue
        if value_in(g, text):
            return True
    return False


def _check(task: Task, text: str) -> dict[str, bool]:
    return {p: found(task.gold[p], text) for p in task.paths() if task.gold[p] is not None}


async def index_task(task: Task, store: Store, *, linkup=None, exa_http: httpx.AsyncClient | None = None, exa_key: str | None = None,
                     spend: ExaSpend | None = None, force: bool = False) -> dict:
    path = store.root / "index" / f"{task.id}.json"
    if path.is_file() and not force:
        return json.loads(path.read_text())
    if linkup is None or exa_key is None:
        load_env()
    linkup = linkup or LinkupClient(api_key=os.environ["LINKUP_API_KEY"])
    exa_key = exa_key or os.environ["EXA_API_KEY"]
    spend = spend or ExaSpend()
    query = task.index_query or task.query
    out: dict = {"task_id": task.id, "query": query, "engines": {}}

    response = await linkup.search(query, depth="standard", max_results=RESULTS)
    text = "\n".join(f"{h.name}\n{h.content}" for h in response.hits)
    out["engines"]["linkup"] = {"found": _check(task, text), "seconds": round(response.seconds, 3), "chars": len(text), "cost": response.cost,
                                "urls": [h.url for h in response.hits], "error": response.error}

    rid = await spend.reserve(SEARCH_PRICE["lite"], task.id, "search:lite")
    own = exa_http is None
    exa_http = exa_http or httpx.AsyncClient()
    start = time.monotonic()
    try:
        r = await exa_http.post("https://api.exa.ai/search", headers={"x-api-key": exa_key, "content-type": "application/json"}, timeout=60,
                                json={"query": query, "type": "lite", "numResults": RESULTS, "contents": {"highlights": True}})
        seconds = time.monotonic() - start
        body = r.json() if r.status_code == 200 else {}
        error = None if r.status_code == 200 else f"HTTP {r.status_code}: {r.text[:200]}"
    except httpx.HTTPError as exc:
        body, seconds, error = {}, time.monotonic() - start, f"{type(exc).__name__}: {exc}"
    except BaseException:
        spend.settle(rid, None, SEARCH_PRICE["lite"])
        raise
    finally:
        if own:
            await exa_http.aclose()
    results = body.get("results") or []
    text = "\n".join(f"{x.get('title') or ''}\n" + "\n".join(x.get("highlights") or []) for x in results)
    cost = float((body.get("costDollars") or {}).get("total", 0.0))
    spend.settle(rid, body.get("requestId"), cost if body else (0.0 if error and error.startswith("HTTP 4") else SEARCH_PRICE["lite"]))
    out["engines"]["exa"] = {"found": _check(task, text), "seconds": round(seconds, 3), "chars": len(text), "cost": cost,
                             "urls": [x.get("url") for x in results], "error": error}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out
