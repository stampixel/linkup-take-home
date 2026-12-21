"""Test doubles: a scripted model and a Linkup client that replays recorded responses."""

from __future__ import annotations

import json
import pathlib

from linkup_agent.linkup import FetchResponse, SearchHit, SearchResponse
from linkup_agent.llm import ModelReply, price

PROBES = pathlib.Path(__file__).resolve().parents[1] / "research" / "probes" / "data"


def recorded(file: str, case_id: str) -> dict:
    for line in (PROBES / file).read_text().splitlines():
        row = json.loads(line)
        if row["id"] == case_id:
            return row["response"]
    raise KeyError(case_id)


class FakeModel:
    """Returns scripted replies, per step name, in order. Fails loudly when a step runs out of replies."""

    def __init__(self, script: dict[str, list[dict]]) -> None:
        self.script = {k: list(v) for k, v in script.items()}
        self.calls: list[dict] = []

    async def ask(self, *, step, model, system, user, schema, max_tokens, effort) -> ModelReply:
        self.calls.append({"step": step, "model": model, "user": user})
        if step == "pick_page" and not self.script.get(step):
            self.script[step] = [{"urls": []}]  # most tests are not about the official list page
        replies = self.script.get(step)
        assert replies, f"FakeModel has no scripted reply left for step {step!r}"
        data = replies.pop(0)
        data = data(user) if callable(data) else data
        input_tokens = (len(system) + len(user)) // 4
        output_tokens = min(len(json.dumps(data)) // 4, max_tokens)  # the real API never returns more than max_tokens
        cost = price(model, input_tokens=input_tokens, output_tokens=output_tokens)
        return ModelReply(data, input_tokens, output_tokens, 0, cost, 0.01, model)


class FakeLinkup:
    """Replays recorded /search bodies by query and /fetch bodies by URL. Unknown requests return an empty result."""

    def __init__(self, searches: dict[str, dict] | None = None, fetches: dict[str, dict] | None = None, fail: set[str] | None = None) -> None:
        self.searches = searches or {}
        self.fetches = fetches or {}
        self.fail = fail or set()
        self.calls: list[tuple[str, str]] = []

    async def search(self, q, *, depth, max_results=10, include_domains=None, from_date=None) -> SearchResponse:
        self.calls.append(("search", q))
        if q in self.fail:
            return SearchResponse([], 0.0, 0.01, None, "HTTP 500: recorded failure")
        raw = self.searches.get(q, {"results": []})
        hits = [
            SearchHit(r.get("name") or "", r["url"], r.get("content") or "", r.get("publishedAt"))
            for r in raw.get("results", [])
            if r.get("type", "text") == "text"
        ][:max_results]
        return SearchResponse(hits, 0.05 if depth == "deep" else 0.005, 0.01, raw)

    async def fetch(self, url, *, schema=None, render_js=False, pro=False) -> FetchResponse:
        self.calls.append(("fetch", url))
        raw = self.fetches.get(url, {"markdown": ""})
        return FetchResponse(url, raw.get("markdown") or "", raw.get("data"), 0.002 if schema else 0.001, 0.01, raw)
