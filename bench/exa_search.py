"""Exa's search behind the Linkup client's interface, for the search-swap system check.

Our agent runs unchanged with this in place of Linkup's search; page reads stay on Linkup. Exa has no many-part
queries, so a packed query ("Run separate web searches for: a; b") becomes one Exa `lite` search per part, ten results
each, with highlights. The agent is charged Linkup's price for the search, so its budget and limits behave the same
and Exa is not handicapped by its extra calls; the real Exa cost goes to the Exa spend ledger and `exa_cost`.
"""

from __future__ import annotations

import asyncio
import time

import httpx

from linkup_agent.config import SEARCH_PRICE as LINKUP_PRICE
from linkup_agent.linkup import SearchHit, SearchResponse

from .spend import SEARCH_PRICE, ExaSpend, SpendError

PACK_PREFIX = "run separate web searches for:"
PER_PART = 10


def parts_of(query: str) -> list[str]:
    q = query.strip()
    if q.lower().startswith(PACK_PREFIX):
        return [p.strip() for p in q[len(PACK_PREFIX):].split(";") if p.strip()] or [q]
    return [q]


class ExaSearch:
    def __init__(self, http: httpx.AsyncClient, key: str, spend: ExaSpend, label: str = "swap") -> None:
        self.http, self.key, self.spend, self.label = http, key, spend, label
        self.exa_cost = 0.0
        self.calls = 0

    async def one(self, query: str, num: int = PER_PART, include_domains: list[str] | None = None, from_date: str | None = None) -> dict:
        """One Exa search. Returns {"results", "cost", "seconds", "error", "raw"}; never raises for HTTP trouble."""
        try:
            rid = await self.spend.reserve(SEARCH_PRICE["lite"], self.label, "search:lite")
        except SpendError as exc:
            return {"results": [], "cost": 0.0, "seconds": 0.0, "error": str(exc), "raw": None}
        body = {"query": query, "type": "lite", "numResults": num, "contents": {"highlights": True}}
        if include_domains:
            body["includeDomains"] = include_domains
        if from_date:
            body["startPublishedDate"] = f"{from_date[:10]}T00:00:00.000Z"
        start = time.monotonic()
        data, error = {}, None
        try:
            r = await self.http.post("https://api.exa.ai/search", headers={"x-api-key": self.key, "content-type": "application/json"}, json=body, timeout=60)
            if r.status_code == 200:
                data = r.json()
            else:
                error = f"HTTP {r.status_code}: {r.text[:200]}"
        except (httpx.HTTPError, ValueError) as exc:
            error = f"{type(exc).__name__}: {exc}"
        except BaseException:
            self.spend.settle(rid, None, SEARCH_PRICE["lite"])
            raise
        cost = float((data.get("costDollars") or {}).get("total", 0.0)) if data else (0.0 if error and error.startswith("HTTP 4") else SEARCH_PRICE["lite"])
        self.spend.settle(rid, data.get("requestId"), cost)
        self.exa_cost = round(self.exa_cost + cost, 6)
        self.calls += 1
        return {"results": data.get("results") or [], "cost": cost, "seconds": time.monotonic() - start, "error": error, "raw": data or None}

    async def search(self, q: str, *, depth: str, max_results: int = 10, include_domains: list[str] | None = None, from_date: str | None = None) -> SearchResponse:
        start = time.monotonic()
        outs = await asyncio.gather(*(self.one(p, PER_PART, include_domains, from_date) for p in parts_of(q)))
        hits, seen = [], set()
        for o in outs:
            for x in o["results"]:
                if x.get("url") and x["url"] not in seen:
                    seen.add(x["url"])
                    hits.append(SearchHit(x.get("title") or "", x["url"], "\n".join(x.get("highlights") or []), (x.get("publishedDate") or "")[:10] or None))
        errors = [o["error"] for o in outs if o["error"]]
        return SearchResponse(hits, LINKUP_PRICE[depth], time.monotonic() - start, {"exa": [o["raw"] for o in outs]},
                              "; ".join(errors) if errors and not hits else None)


class SwapClient:
    """Exa for search, Linkup for page reads."""

    def __init__(self, exa: ExaSearch, linkup) -> None:
        self.exa, self.linkup = exa, linkup

    async def search(self, q, **kw):
        return await self.exa.search(q, **kw)

    async def fetch(self, url, **kw):
        return await self.linkup.fetch(url, **kw)
