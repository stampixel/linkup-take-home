"""Our agent with Exa's search in place of Linkup's (page reads stay on Linkup). A system check, stored as "swap"."""

from __future__ import annotations

import os

import httpx

from linkup_agent.config import load_env
from linkup_agent.linkup import LinkupClient

from .exa_search import ExaSearch, SwapClient
from .records import RunRecord
from .run_linkup import run_linkup
from .spend import ExaSpend
from .store import Store
from .tasks import Task


async def run_swap(task: Task, effort: str, store: Store, *, force: bool = False, exa_http: httpx.AsyncClient | None = None, exa_key: str | None = None,
                   spend: ExaSpend | None = None, linkup=None, model=None, today=None) -> RunRecord:
    if store.has("swap", effort, task.id) and not force:
        return store.load("swap", effort, task.id)
    if linkup is None or exa_key is None:
        load_env()
    linkup = linkup or LinkupClient(api_key=os.environ["LINKUP_API_KEY"])
    own = exa_http is None
    exa_http = exa_http or httpx.AsyncClient()
    exa = ExaSearch(exa_http, exa_key or os.environ["EXA_API_KEY"], spend or ExaSpend(), label=task.id)
    try:
        return await run_linkup(task, effort, store, linkup=SwapClient(exa, linkup), model=model, force=force, today=today, system="swap",
                                after=lambda: {"exa_search_cost": exa.exa_cost, "exa_searches": exa.calls})
    finally:
        if own:
            await exa_http.aclose()
