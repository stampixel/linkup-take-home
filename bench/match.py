"""Frozen matching rules for scoring.

Copied from the agent's text and ledger helpers on 20 December 2026 and deliberately never imported from the agent:
tuning the agent must not change how either system is scored. Change this file only before the task set is frozen,
and record the change in the README.
"""

from __future__ import annotations

import datetime as dt
import html
import re
import unicodedata

_DASHES = str.maketrans({"\u2013": "-", "\u2014": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " "})
_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?!\d)"), lambda m: (m[1], m[2], m[3])),
    (re.compile(_MONTH + r" (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})\b"), lambda m: (m[3], _MONTHS[m[1]], m[2])),
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)? " + _MONTH + r",? (\d{4})\b"), lambda m: (m[3], _MONTHS[m[2]], m[1])),
]
_SCALE = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "mn": 1e6, "billion": 1e9, "billions": 1e9, "bn": 1e9, "b": 1e9,
          "trillion": 1e12, "t": 1e12}
_GENERIC = {"inc", "incorporated", "ltd", "llc", "corp", "corporation", "co", "company", "sa", "sas", "se", "ag", "gmbh", "plc", "the"}
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def normalize(text: str) -> str:
    text = html.unescape(html.unescape(text or "")).translate(_DASHES)
    return re.sub(r"\s+", " ", text).strip().lower()


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", normalize(text)) if not unicodedata.combining(c))


def dates_in(text: str) -> list[dt.date]:
    found = []
    for pattern, parts in _PATTERNS:
        for m in pattern.finditer(normalize(text)):
            try:
                found.append((m.start(), dt.date(*(int(x) for x in parts(m)))))
            except ValueError:
                continue
    return [d for _, d in sorted(found, key=lambda t: t[0])]


def as_date(value) -> dt.date | None:
    if not isinstance(value, str):
        return None
    try:
        return dt.date.fromisoformat(value.strip()[:10])
    except ValueError:
        found = dates_in(value)
        return found[0] if len(found) == 1 else None


def numbers(value: str) -> list[float]:
    """Each number in the text with its scale word applied ("$5.66 billion" -> 5.66e9)."""
    out = []
    text = normalize(str(value))
    for m in NUMBER.finditer(text):
        try:
            n = float(m.group(0).replace(",", ""))
        except ValueError:
            continue
        word = re.match(r"\s*([a-z]+)", text[m.end():])
        out.append(n * _SCALE.get(word.group(1), 1.0) if word else n)
    return out


def close(x: float, y: float, tolerance: float) -> bool:
    return x == y or abs(x - y) <= tolerance * max(abs(x), abs(y), 1e-9)


def compact(x) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(str(x)))


def words(x) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", fold(str(x))) if w not in _GENERIC]


def names_equal(a, b) -> bool:
    """Same words in the same number, where a single letter may stand for a word (a middle initial)."""
    wa, wb = words(a), words(b)
    if not wa or len(wa) != len(wb):
        return False
    return all(x == y or (len(x) == 1 and y.startswith(x)) or (len(y) == 1 and x.startswith(y)) for x, y in zip(wa, wb))


def value_in(value, text: str) -> bool:
    """The text states the value: dates only as dates, numbers within 0.5%, otherwise its words or identifier."""
    d = as_date(value) if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value.strip()) else None
    if d is not None:
        return d in dates_in(text)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return any(close(float(value), n, 0.005) for n in numbers(text))
    if compact(value) and len(compact(value)) >= 4 and compact(value) in compact(text):
        return True
    wv, wt = set(words(value)), set(words(text))
    return bool(wv) and wv <= wt
