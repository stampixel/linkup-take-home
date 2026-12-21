"""Checking the answer key against its own sources, and drawing the run subsets.

Every known answer is stored with the URL and the quote that states it. `check_task` re-opens each page and confirms
two things: the quote is on the page, and the quote states the value. Pages are fetched over plain HTTP only, never
through Linkup or Exa, so the answer key does not depend on either system under test.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import pathlib
import random
import re

import httpx

from .match import close, compact, dates_in, fold, numbers, value_in

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
_SLASH = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b")
GROUPS = ["people", "registry", "filings", "lists", "enrich", "traps"]
DECLARED_CLIENT = "research-benchmark-checker"  # SEC's data API refuses browser names and asks clients to name themselves


def user_agent_for(url: str) -> str:
    return DECLARED_CLIENT if "//data.sec.gov/" in url else UA


def page_text(raw: str, content_type: str = "") -> str:
    if "json" in content_type or raw.lstrip()[:1] in "{[":
        return raw
    raw = re.sub(r"(?s)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw)))


def pdf_text(data: bytes) -> str:
    """The text of a PDF, read in memory (articles of association and annual reports are often only published this way)."""
    import io

    from pypdf import PdfReader
    try:
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return ""


class GoldFetcher:
    """Plain HTTP with a small on-disk cache. `fresh=True` ignores the cache (used on run day)."""

    def __init__(self, cache_dir: str | pathlib.Path = "results/gold_pages", fresh: bool = False, http: httpx.AsyncClient | None = None) -> None:
        self.dir = pathlib.Path(cache_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.fresh = fresh
        self.http = http or httpx.AsyncClient(follow_redirects=True, timeout=30, headers={"user-agent": UA, "accept-language": "en,fr;q=0.8,de;q=0.7"})
        self.memo: dict[str, str | None] = {}

    async def __call__(self, url: str) -> str | None:
        if url in self.memo:
            return self.memo[url]
        f = self.dir / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".txt")
        if f.is_file() and not self.fresh:
            self.memo[url] = f.read_text() or None
            return self.memo[url]
        text = None
        try:
            r = await self.http.get(url, headers={"user-agent": user_agent_for(url)})
            if r.status_code == 200 and ("pdf" in r.headers.get("content-type", "") or r.content[:5] == b"%PDF-"):
                text = pdf_text(r.content) or None
            elif r.status_code == 200:
                text = page_text(r.text, r.headers.get("content-type", ""))
        except httpx.HTTPError:
            text = None
        f.write_text(text or "")
        self.memo[url] = text
        return text


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(text))


def quote_on_page(quote: str, page: str) -> bool:
    """The quote's letters and digits appear on the page in the same order, whatever the spacing, markup or punctuation."""
    q = _squash(quote)
    return len(q) >= 8 and q in _squash(page)


def _slash_dates(text: str) -> list[dt.date]:
    out = []
    for m in _SLASH.finditer(text or ""):
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        for day, month in ((a, b), (b, a)):
            try:
                out.append(dt.date(y, month, day))
            except ValueError:
                pass
    return out


def states(value, text: str) -> bool:
    """The text states the value. Numbers may be written in thousands, millions or billions, as filing tables are."""
    if isinstance(value, dict) and "any" in value:
        return any(states(v, text) for v in value["any"] if v is not None)
    if isinstance(value, list):
        return all(states(v, text) for v in value)
    if isinstance(value, bool) or value is None:
        return True
    if isinstance(value, (int, float)):
        found = numbers(text)
        return any(close(float(value), n * scale, 0.005) for n in found for scale in (1, 1e3, 1e6, 1e9))
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        d = dt.date.fromisoformat(value.strip())
        return d in dates_in(text) or d in _slash_dates(text)
    if value_in(value, text):
        return True
    return bool(compact(value)) and compact(value) in compact(text)


async def check_task(task: dict, fetch) -> list[dict]:
    """One result per answer: ok, no source, unreachable, quote missing, value not in quote, or cell not on page."""
    out = []
    sources = task.get("sources") or {}
    for path, value in (task.get("gold") or {}).items():
        options = value["any"] if isinstance(value, dict) and "any" in value else [value]
        if all(o is None for o in options):
            out.append({"task": task.get("id"), "path": path, "status": "ok", "url": (sources.get(path) or {}).get("url")})
            continue
        source = sources.get(path)
        if not source or not source.get("url") or not source.get("quote"):
            out.append({"task": task.get("id"), "path": path, "status": "no source", "url": None})
            continue
        page = await fetch(source["url"])
        if not page:
            # A page plain HTTP cannot open may still count, but only with a recorded second check, and it is reported apart.
            if source.get("verified_by"):
                status = "ok (verified another way)" if states(value, source["quote"]) else "value not in quote"
            else:
                status = "unreachable"
        elif not quote_on_page(source["quote"], page):
            # Plain HTTP got a script-only shell: a recorded second check counts, if the quote itself states the value.
            if source.get("verified_by"):
                status = "ok (verified another way)" if states(value, source["quote"]) else "value not in quote"
            else:
                status = "quote missing"
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            missing = [str(cell) for row in value for cell in row.values() if cell is not None and not states(cell, page)]
            status = "ok" if not missing else "cell not on page: " + "; ".join(missing[:5])
        else:
            status = "ok" if states(value, source["quote"]) else "value not in quote"
        out.append({"task": task.get("id"), "path": path, "status": status, "url": source["url"]})
    return out


def draw_subsets(tasks: list[dict], seed: int = 7) -> dict[str, list[str]]:
    """The tasks for high effort (2 per group), feature-off runs (4 per group, including the high ones) and repeats (10)."""
    rng = random.Random(seed)
    by_group: dict[str, list[str]] = {}
    for t in tasks:
        by_group.setdefault(t["group"], []).append(t["id"])
    high, feature_off = [], []
    for group in sorted(by_group):
        four = rng.sample(sorted(by_group[group]), 4)
        feature_off += sorted(four)
        high += sorted(four[:2])
    repeats = sorted(rng.sample(sorted(t["id"] for t in tasks), 10))
    return {"high": high, "feature_off": feature_off, "repeats": repeats}
