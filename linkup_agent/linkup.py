"""Linkup /search and /fetch, the agent's only web tools.

Errors never raise: they come back in `error`, with cost 0, so the loop can carry on.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

import httpx

from .config import FETCH_PRICE, FETCH_SCHEMA_SURCHARGE, SEARCH_PRICE

BASE_URL = "https://api.linkup.so/v1"


@dataclass
class SearchHit:
    name: str
    url: str
    content: str
    published: str | None = None


@dataclass
class SearchResponse:
    hits: list[SearchHit]
    cost: float
    seconds: float
    raw: dict | None
    error: str | None = None


@dataclass
class FetchResponse:
    url: str
    markdown: str
    data: dict | None
    cost: float
    seconds: float
    raw: dict | None
    error: str | None = None


class _Limiter:
    """At most `per_second` requests per second across the client."""

    def __init__(self, per_second: float) -> None:
        self.gap = 1.0 / per_second
        self.next = 0.0
        self.lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self.lock:
            now = time.monotonic()
            start = max(now, self.next)
            self.next = start + self.gap
        if start > now:
            await asyncio.sleep(start - now)


@dataclass
class LinkupClient:
    api_key: str = field(repr=False)
    transport: httpx.AsyncBaseTransport | None = None
    timeout: float = 60.0
    per_second: float = 10.0
    _limiter: _Limiter = field(init=False)

    def __post_init__(self) -> None:
        self._limiter = _Limiter(self.per_second)

    async def _post(self, path: str, body: dict) -> tuple[dict | None, str | None, float]:
        await self._limiter.wait()
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=self.timeout) as http:
                response = await http.post(
                    f"{BASE_URL}/{path}", json=body, headers={"Authorization": f"Bearer {self.api_key}"}
                )
        except httpx.HTTPError as exc:
            return None, f"{type(exc).__name__}: {exc}", time.monotonic() - start
        seconds = time.monotonic() - start
        if response.status_code >= 300:
            return None, f"HTTP {response.status_code}: {response.text[:300]}", seconds
        try:
            return response.json(), None, seconds
        except ValueError:
            return None, "invalid JSON from Linkup", seconds

    async def search(
        self,
        q: str,
        *,
        depth: str,
        max_results: int = 10,
        include_domains: list[str] | None = None,
        from_date: str | None = None,
    ) -> SearchResponse:
        body: dict = {"q": q, "depth": depth, "outputType": "searchResults", "maxResults": max_results}
        if include_domains:
            body["includeDomains"] = include_domains
        if from_date:
            body["fromDate"] = from_date
        raw, error, seconds = await self._post("search", body)
        if error:
            return SearchResponse([], 0.0, seconds, None, error)
        results = raw.get("results") if isinstance(raw, dict) else None
        hits = [
            SearchHit(
                name=str(item.get("name") or ""),
                url=str(item.get("url")),
                content=str(item.get("content") or ""),
                published=item.get("publishedAt") if isinstance(item.get("publishedAt"), str) else None,
            )
            for item in (results if isinstance(results, list) else [])
            if isinstance(item, dict) and item.get("type", "text") == "text" and item.get("url")
        ]
        return SearchResponse(hits, SEARCH_PRICE[depth], seconds, raw)

    async def fetch(self, url: str, *, schema: dict | None = None, render_js: bool = False, pro: bool = False) -> FetchResponse:
        body: dict = {"url": url, "renderJs": render_js}
        if pro:
            body["mode"] = "pro"
        if schema:
            body["schema"] = schema
        raw, error, seconds = await self._post("fetch", body)
        if error:
            return FetchResponse(url, "", None, 0.0, seconds, None, error)
        cost = FETCH_PRICE[(pro, render_js)] + (FETCH_SCHEMA_SURCHARGE if schema else 0.0)
        markdown = raw.get("markdown") if isinstance(raw, dict) else None
        data = raw.get("data") if isinstance(raw, dict) else None
        return FetchResponse(url, markdown if isinstance(markdown, str) else "", data if isinstance(data, dict) else None, round(cost, 6), seconds, raw)
