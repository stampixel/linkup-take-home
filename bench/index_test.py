"""Same-query index test: one plain query per task to Linkup and to Exa search, same result count, and a check of
whether each known answer appears anywhere in the returned text. It compares the indexes, not the agents."""

from __future__ import annotations

import json
import os
import time

import httpx

from linkup_agent.config import load_env
from linkup_agent.linkup import LinkupClient

from .exa_search import ExaSearch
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


def _found_path(gold, text: str) -> bool:
    """Lists of rows count as found when every row's name (its first field) is in the results."""
    if isinstance(gold, list) and gold and isinstance(gold[0], dict):
        return all(found(next(iter(row.values())), text) for row in gold)
    return found(gold, text)


def list_share(gold, text: str) -> float | None:
    if isinstance(gold, list) and gold and isinstance(gold[0], dict):
        return sum(found(next(iter(row.values())), text) for row in gold) / len(gold)
    return None


def queries_for(task: Task) -> list[tuple[str, list[str]]]:
    """(query, the graded paths it should answer). Row tasks with a template ask once per row."""
    paths = [p for p in task.paths() if task.gold[p] is not None]
    if task.data and task.index_template:
        return [(task.index_template.format(**row), [p for p in paths if p.startswith(f"rows[{i}].")]) for i, row in enumerate(task.data)]
    return [(task.index_query or task.query, paths)]


async def index_task(task: Task, store: Store, *, linkup=None, exa_http: httpx.AsyncClient | None = None, exa_key: str | None = None,
                     spend: ExaSpend | None = None, force: bool = False) -> dict:
    path = store.root / "index" / f"{task.id}.json"
    if path.is_file() and not force:
        return json.loads(path.read_text())
    if linkup is None or exa_key is None:
        load_env()
    linkup = linkup or LinkupClient(api_key=os.environ["LINKUP_API_KEY"])
    own = exa_http is None
    exa_http = exa_http or httpx.AsyncClient()
    exa = ExaSearch(exa_http, exa_key or os.environ["EXA_API_KEY"], spend or ExaSpend(), label=task.id)
    queries = queries_for(task)
    out: dict = {"task_id": task.id, "queries": [q for q, _ in queries], "engines": {}}
    engines = {"linkup": {"found": {}, "share": {}, "seconds": [], "chars": 0, "cost": 0.0, "urls": [], "errors": []},
               "exa": {"found": {}, "share": {}, "seconds": [], "chars": 0, "cost": 0.0, "urls": [], "errors": []}}
    try:
        for query, paths in queries:
            response = await linkup.search(query, depth="standard", max_results=RESULTS)
            texts = {"linkup": "\n".join(f"{h.name}\n{h.content}" for h in response.hits)}
            engines["linkup"]["seconds"].append(response.seconds)
            engines["linkup"]["cost"] += response.cost
            engines["linkup"]["urls"] += [h.url for h in response.hits]
            if response.error:
                engines["linkup"]["errors"].append(response.error)
            got = await exa.one(query, RESULTS)
            texts["exa"] = "\n".join(f"{x.get('title') or ''}\n" + "\n".join(x.get("highlights") or []) for x in got["results"])
            engines["exa"]["seconds"].append(got["seconds"])
            engines["exa"]["cost"] += got["cost"]
            engines["exa"]["urls"] += [x.get("url") for x in got["results"]]
            if got["error"]:
                engines["exa"]["errors"].append(got["error"])
            for name, text in texts.items():
                engines[name]["chars"] += len(text)
                for p in paths:
                    engines[name]["found"][p] = _found_path(task.gold[p], text)
                    share = list_share(task.gold[p], text)
                    if share is not None:
                        engines[name]["share"][p] = round(share, 3)
    finally:
        if own:
            await exa_http.aclose()
    for name, e in engines.items():
        out["engines"][name] = {"found": e["found"], "share": e["share"], "seconds": round(sum(e["seconds"]) / max(len(e["seconds"]), 1), 3),
                                "chars": e["chars"], "cost": round(e["cost"], 6), "urls": e["urls"], "error": "; ".join(e["errors"]) or None}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out
