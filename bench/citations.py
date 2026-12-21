"""Citation check: does any cited page actually state the value? Pages are fetched once (plain HTTP, then Linkup /fetch)
and cached, and the same fetcher is used for both agents so neither gets a friendlier reader."""

from __future__ import annotations

import asyncio
import hashlib
import html
import os
import pathlib
import re

import httpx

from linkup_agent.config import load_env
from linkup_agent.linkup import LinkupClient

from .gold import states  # reads tables printed in thousands or millions, as filings are
from .index_test import found
from .records import RunRecord
from .tasks import Task


def _text(raw_html: str) -> str:
    raw_html = re.sub(r"(?s)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw_html)))


class Fetcher:
    def __init__(self, cache_dir: str | pathlib.Path = "results/pages", linkup=None, http: httpx.AsyncClient | None = None) -> None:
        self.dir = pathlib.Path(cache_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.linkup = linkup
        self.http = http
        self.cost = 0.0

    async def get(self, url: str) -> str | None:
        f = self.dir / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".txt")
        if f.exists():
            text = f.read_text()
            return text or None
        text = None
        try:
            client = self.http or httpx.AsyncClient(follow_redirects=True, headers={"user-agent": "Mozilla/5.0 (benchmark citation check)"})
            r = await client.get(url, timeout=20)
            if r.status_code == 200 and "html" in r.headers.get("content-type", "") or r.status_code == 200 and "text" in r.headers.get("content-type", ""):
                text = _text(r.text)
            if self.http is None:
                await client.aclose()
        except httpx.HTTPError:
            text = None
        if not text or len(text) < 200:
            if self.linkup is None:
                load_env()
                self.linkup = LinkupClient(api_key=os.environ["LINKUP_API_KEY"])
            page = await self.linkup.fetch(url)
            self.cost += page.cost
            text = page.markdown or None
        f.write_text(text or "")
        return text


def citation_key(record: RunRecord, path: str) -> str:
    """Includes the value and URLs, so a rerun with a different answer is checked again instead of reusing old verdicts."""
    f = record.fields.get(path)
    sig = hashlib.sha256(repr((f.value, f.citations) if f else None).encode()).hexdigest()[:10]
    return f"{record.system}|{record.effort}|{record.task_id}|{path}|{sig}"


async def check_citations(tasks: list[Task], records: list[RunRecord], fetcher: Fetcher) -> dict[str, str]:
    """Key "system|effort|task|path" -> supported, unsupported or unreachable. Only graded fields with a value and citations."""
    by_id = {t.id: t for t in tasks}
    out: dict[str, str] = {}
    # Fetch every cited page once, eight at a time, then judge support from the fetched text.
    urls = dict.fromkeys(u for r in records if r.task_id in by_id for p in by_id[r.task_id].paths()
                         if (f := r.fields.get(p)) and f.value is not None for u in f.citations[:3])
    gate = asyncio.Semaphore(8)

    async def fetch(url):
        async with gate:
            return url, await fetcher.get(url)

    fetched = dict(await asyncio.gather(*(fetch(u) for u in urls)))
    for r in records:
        task = by_id.get(r.task_id)
        if task is None:
            continue
        for p in task.paths():
            f = r.fields.get(p)
            if not f or f.value is None or not f.citations:
                continue
            pages = [fetched.get(u) for u in f.citations[:3]]
            reachable = [t for t in pages if t]
            status = "unreachable" if not reachable else ("supported" if any(found(f.value, t) or states(f.value, t) for t in reachable) else "unsupported")
            out[citation_key(r, p)] = status
    return out
