"""Pure text helpers: quote checks, dates, copy detection."""

from __future__ import annotations

import datetime as dt
import html
import re
import unicodedata
from urllib.parse import urlparse

_DASHES = str.maketrans({"\u2013": "-", "\u2014": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " "})
MIN_QUOTE_CHARS = 12


def normalize(text: str) -> str:
    """Unescape HTML (twice, for double-escaped pages), unify quotes and dashes, collapse whitespace, lowercase."""
    text = html.unescape(html.unescape(text or "")).translate(_DASHES)
    return re.sub(r"\s+", " ", text).strip().lower()


def fold(text: str) -> str:
    """normalize() plus accents removed, for loose word matching."""
    return "".join(c for c in unicodedata.normalize("NFKD", normalize(text)) if not unicodedata.combining(c))


_MD_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_MD_MARKS = re.compile(r"[|*_#>`]+")


def plain(text: str) -> str:
    """normalize() with Markdown links reduced to their text and table pipes and emphasis marks removed."""
    return re.sub(r"\s+", " ", _MD_MARKS.sub(" ", _MD_LINK.sub(r"\1", normalize(text)))).strip()


def quote_in(quote: str, content: str) -> bool:
    """True when the quote appears word for word in the content, ignoring case, spacing, HTML escapes and Markdown
    syntax (a table row quoted without its pipes or links still has to match every word, in order)."""
    q = normalize(quote)
    if len(q) < MIN_QUOTE_CHARS:
        return False
    if q in normalize(content):
        return True
    pq = plain(quote)
    if len(pq) < MIN_QUOTE_CHARS:
        return False
    # Markdown-aware match: a table row must be quoted from one row, never across two; other text as a whole.
    lines = (content or "").split("\n")
    rows = [l for l in lines if l.strip().startswith("|")]
    prose = "\n".join(l for l in lines if not l.strip().startswith("|"))
    return any(pq in plain(r) for r in rows) or pq in plain(prose)


_SLASH = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b")


def slash_dates(text: str) -> list[dt.date]:
    """Dates written 01/06/2026 or 01.06.2026, in every reading the numbers allow (day/month and month/day).
    Used only to check that a quote states a date, never to choose one."""
    found = []
    for m in _SLASH.finditer(text or ""):
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        for day, month in ((a, b), (b, a)):
            try:
                d = dt.date(y, month, day)
            except ValueError:
                continue
            if d not in found:
                found.append(d)
    return found


def host(url: str) -> str:
    name = (urlparse(url).hostname or "").lower()
    return name[4:] if name.startswith("www.") else name


_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_PATTERNS = [
    (re.compile(r"/(20\d{2})/(\d{1,2})/(\d{1,2})(?:/|-|$)"), lambda m: (m[1], m[2], m[3])),
    (re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})(?!\d)"), lambda m: (m[1], m[2], m[3])),
    (re.compile(_MONTH + r" (\d{1,2}),? (20\d{2})\b"), lambda m: (m[3], _MONTHS[m[1]], m[2])),
    (re.compile(r"\b(\d{1,2}) " + _MONTH + r",? (20\d{2})\b"), lambda m: (m[3], _MONTHS[m[2]], m[1])),
]


def dates_in(text: str, today: dt.date | None = None) -> list[dt.date]:
    """Every full date in the text, in reading order, skipping dates after today."""
    found: list[tuple[int, dt.date]] = []
    for pattern, parts in _PATTERNS:
        for match in pattern.finditer(text):
            year, month, day = (int(x) for x in parts(match))
            try:
                date = dt.date(year, month, day)
            except ValueError:
                continue
            if today is None or date <= today:
                found.append((match.start(), date))
    return [d for _, d in sorted(found, key=lambda t: t[0])]


def find_date(url: str, title: str, content: str, today: dt.date | None = None) -> dt.date | None:
    """The first full date in the URL, then the title, then the text. Future dates are skipped when today is given."""
    for text in (url or "", normalize(title), normalize(content)):
        dates = dates_in(text, today)
        if dates:
            return dates[0]
    return None


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalize(text))


_SITE_SUFFIX = re.compile(r"\s+(?:\||-|\u2013|\u2014|&#8211;)\s+[^|\u2013\u2014]{1,40}$")


def strip_site_suffix(title: str) -> str:
    """Drop a trailing " | Site Name" or " - Site Name" when enough of the headline remains."""
    stripped = _SITE_SUFFIX.sub("", html.unescape(title or "").strip())
    return stripped if len(_words(stripped)) >= 4 else (title or "")


def title_words(title: str) -> list[str]:
    return _words(strip_site_suffix(title))


def url_slug(url: str) -> str:
    path = [p for p in (urlparse(url).path or "").split("/") if p]
    slug = re.sub(r"\.(html?|aspx|php)$", "", path[-1].lower()) if path else ""
    return slug if slug.count("-") >= 3 else ""


def copy_key(title: str, content: str) -> str:
    """Key shared by copies of one article: the first eight words of the title, or of the text when the title is short."""
    words = title_words(title)
    if len(words) < 5:
        words = _words(content)
    return " ".join(words[:8])


def shingles(text: str, size: int = 5) -> set[str]:
    words = _words(text)
    return {" ".join(words[i : i + size]) for i in range(max(0, len(words) - size + 1))}


def same_text(a: str, b: str, threshold: float = 0.6) -> bool:
    """True when most five-word runs of the shorter passage also appear in the other (overlap coefficient)."""
    sa, sb = shingles(a), shingles(b)
    if len(sa) < 5 or len(sb) < 5:
        return False
    return len(sa & sb) / min(len(sa), len(sb)) >= threshold


_WIRE = r"(?:\[?\((?:globe newswire|business wire|accesswire|newsfile corp\.?)\)\]?(?:\([^)]*\))?|/prnewswire/)"
_DATELINE = re.compile(
    r"^.{0,90}?\b20\d{2}\b\s*" + _WIRE + r"\s*(?:--|-|\u2014|\u2013)?\s*"  # CITY, Dec. 14, 2026 (GLOBE NEWSWIRE) --
    r"|^[A-Z][A-Za-z .,']{2,60},\s+[A-Z][a-z]{2,8}\.? \d{1,2}, 20\d{2}\s*(?:--|\u2014|\u2013)\s*",  # CITY, Oct. 20, 2026 --
    re.IGNORECASE,
)


def strip_dateline(quote: str) -> str:
    """Remove a press-release dateline, whose date is when the release went out, not when the event happens."""
    return _DATELINE.sub("", html.unescape(quote or "").strip(), count=1)
