"""The evidence table and the rules that judge it.

The model proposes evidence; this module decides what it means. Rules (design section 3):
- Copies of one article, or pages on one site, count as one source.
- Evidence can rule a value out. Newer "has left" evidence beats older or undated pages naming the value.
  A departure that takes effect in the future does not count yet. An undated departure against undated
  support leaves the question contested.
- A person appointed with a future start date is not the current holder.
- Choosing between values: for roles, dates decide when every value has a dated source and one is strictly newest.
  For historical facts (numbers, dates, registry data) newer pages are not better, so dates never decide.
  Otherwise a single official value wins. Otherwise the slot is contested.
- high: one official source or two independent sources, nothing as recent disagrees, and for roles the
  evidence that makes it strong is dated within 12 months.
- medium: one unofficial source, or a role whose strong evidence is undated or too old.
- low: sources disagree and neither date nor officialness settles it.
- None: no supported value, or every supported value was ruled out.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from .text import copy_key, dates_in, fold, host, normalize, same_text, title_words, url_slug, slash_dates

FRESH_DAYS = 120  # how long "will become" counts as news about the future
ROLE_MAX_AGE_DAYS = 365
NUMBER_TOLERANCE = 0.005  # values within 0.5% are the same number
MAX_CITATIONS = 3
BYLINE_WINDOW = 250  # characters after a wire byline in which the issuer's subject must appear

# Hosts whose pages count as official for any subject: regulators, registries, statistics offices, central banks.
REGISTRY_SUFFIXES = (
    "gov", "gov.uk", "europa.eu", "gouv.fr", "insee.fr", "infogreffe.fr", "inpi.fr", "handelsregister.de",
    "unternehmensregister.de", "bundesanzeiger.de", "bundesbank.de", "banque-france.fr", "destatis.de",
)
# Press-release wires: official when the release is about the subject.
WIRE_HOSTS = ("globenewswire.com", "prnewswire.com", "businesswire.com", "accessnewswire.com", "newsfilecorp.com")
# Bylines that mark a syndicated copy of a wire release on another site.
WIRE_MARKERS = ("(globe newswire)", "/prnewswire/", "(business wire)", "(accesswire)", "(newsfile corp")
# Sites that host pages about many subjects: never anyone's official domain.
NOT_OFFICIAL = (
    "linkedin.com", "wikipedia.org", "crunchbase.com", "theorg.com", "x.com", "twitter.com", "facebook.com", "instagram.com",
    "github.com", "youtube.com", "medium.com", "substack.com", "bloomberg.com", "reuters.com", "pitchbook.com", "zoominfo.com",
    "rocketreach.co", "glassdoor.com", "google.com",
)

_STATUS_ORDER = {"missing": 0, "conflict": 1, "stale": 2, "single": 3, "settled": 4}
_GENERIC = {"inc", "incorporated", "ltd", "llc", "corp", "corporation", "co", "company", "sa", "sas", "se", "ag", "gmbh", "plc", "the",
            "group", "holdings", "technologies", "solutions", "systems", "labs", "ai", "of", "and", "de", "la", "le", "et"}
_SCALE = {"thousand": 1e3, "thousands": 1e3, "k": 1e3, "million": 1e6, "millions": 1e6, "m": 1e6, "mn": 1e6, "mio": 1e6, "millionen": 1e6,
          "billion": 1e9, "billions": 1e9, "bn": 1e9, "b": 1e9, "milliard": 1e9, "milliards": 1e9, "md": 1e9, "mds": 1e9, "mrd": 1e9, "mrds": 1e9,
          "milliarden": 1e9, "trillion": 1e12, "trillions": 1e12, "t": 1e12}
# A number as pages write it: "132 117" (French and German thousands), "1,234,567", "2,5", "47.50", then an optional scale word.
NUMBER = re.compile(r"(?<![\d.,])(-?\d{1,3}(?: \d{3})+(?:[.,]\d+)?(?!\d)|-?\d[\d,]*(?:\.\d+)?)\s*([a-z]+)?")


def to_float(token: str) -> float | None:
    t = token.replace(" ", "")
    if "," in t:
        if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
            t = t.replace(",", "")  # 1,234,567
        elif re.fullmatch(r"-?\d+,\d+", t):
            t = t.replace(",", ".")  # 2,5 and 47,50: a decimal comma
        else:
            t = t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def subject_tokens(subject: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", fold(subject)) if len(t) >= 3 and t not in _GENERIC}


def _related(domain: str, subject: str) -> bool:
    """The domain plausibly belongs to the subject: a subject word in it, or the subject's initials as its first label."""
    if not subject:
        return True
    if any(t in domain for t in subject_tokens(subject)):
        return True
    words = [w for w in re.findall(r"[a-z0-9]+", fold(subject)) if w not in {"the", "of", "and"}]
    return len(words) >= 2 and domain.split(".")[0] == "".join(w[0] for w in words)


def clean_domains(domains: list[str], subject: str = "") -> list[str]:
    """Keep plain hostnames that relate to the subject. Entries with a path, and many-subject sites, are dropped."""
    out = []
    for d in domains or []:
        d = d.strip().lower().removeprefix("https://").removeprefix("http://")
        if "/" in d.rstrip("/"):
            continue  # a page, not a site: linkedin.com/in/someone must not make all of LinkedIn official
        d = d.rstrip("/").removeprefix("www.")
        if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", d) or d in out:
            continue
        if any(d == bad or d.endswith("." + bad) for bad in NOT_OFFICIAL):
            continue
        if _related(d, subject):
            out.append(d)
    return out


@dataclass
class Slot:
    id: str
    question: str
    kind: str  # role, number, date, registry, list, other
    subject: str = ""
    row: int | None = None
    path: str = ""
    official_domains: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.path = self.path or self.id
        self.official_domains = clean_domains(self.official_domains, self.subject)


@dataclass
class Evidence:
    slot_id: str
    value: str | None
    stance: str  # "supports" or "rules_out"
    quote: str
    url: str
    title: str
    published: dt.date | None = None
    effective: dt.date | None = None  # when the fact took or takes effect, such as a start date
    official: bool = False
    source_text: str = ""  # the passage the quote came from, used to spot copies

    def when(self, today: dt.date) -> dt.date | None:
        """The best known date for this evidence: publication, else a start date already in the past."""
        if self.published and self.published <= today:
            return self.published
        if self.effective and self.effective <= today:
            return self.effective
        return None


@dataclass
class Verdict:
    value: str | None
    confidence: str | None  # high, medium, low or None
    status: str  # settled, single, stale, conflict, missing
    citations: list[Evidence]
    ruled_out: list[str] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)
    reason: str = ""


def _host_matches(h: str, suffix: str) -> bool:
    return h == suffix or h.endswith("." + suffix)


def is_official(url: str, slot: Slot, page_text: str, title: str = "") -> bool:
    h = host(url)
    if any(_host_matches(h, d) for d in slot.official_domains):
        return True
    if any(_host_matches(h, d) for d in REGISTRY_SUFFIXES):
        return True
    tokens = subject_tokens(slot.subject)
    if not tokens:
        return False
    text = fold(page_text)
    on_wire = any(_host_matches(h, d) for d in WIRE_HOSTS)
    marker = min((text.find(m) for m in WIRE_MARKERS if m in text), default=-1)
    if not on_wire and marker < 0:
        return False
    # The release must be about the subject: named in the headline, or right after the byline where the issuer is named.
    window = text[marker : marker + BYLINE_WINDOW] if marker >= 0 else text[:BYLINE_WINDOW]
    head = fold(title)
    return any(t in head for t in tokens) or all(t in window for t in tokens)


def parse_number(value: str) -> float | None:
    """A number with its scale word or abbreviation: "€3B" -> 3e9, "$478,834 million" -> 4.78834e11, "12k" -> 12000."""
    match = NUMBER.search(normalize(value))
    raw = to_float(match[1]) if match else None
    if raw is None:
        return None
    return raw * _SCALE.get(match[2] or "", 1.0)


def numbers_in(text: str) -> list[float]:
    """Every number in the text, both as written and with its scale applied."""
    out: list[float] = []
    for m in NUMBER.finditer(normalize(text)):
        raw = to_float(m[1])
        if raw is None:
            continue
        out.append(raw)
        if m[2] in _SCALE:
            out.append(raw * _SCALE[m[2]])
        if " " in m[1]:  # "132 117" may also be two table cells: keep the pieces findable too
            for piece in m[1].split(" "):
                p = to_float(piece)
                if p is not None:
                    out.append(p)
    return out


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", fold(value))) - _GENERIC


def as_date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(value.strip()[:10])
    except ValueError:
        found = dates_in(normalize(value))
        return found[0] if len(found) == 1 else None


def _close(x: float, y: float) -> bool:
    return x == y or abs(x - y) <= NUMBER_TOLERANCE * max(abs(x), abs(y))


def _word_in(t: str, words: set[str], own: set[str]) -> bool:
    """t appears in words, or stands for one of them: an initial ("S." for "Susan") or a short form of 3+ letters ("Will")."""
    if t in words:
        return True
    return any(w.startswith(t) and w not in own and (len(t) == 1 or len(t) >= 3) for w in words)


def _words_match(short: set[str], long: set[str]) -> bool:
    """Every word of the shorter value is in the longer one, allowing initials and short forms."""
    return all(_word_in(t, long, short) for t in short)


def same_value(a: str, b: str, kind: str) -> bool:
    da, db = as_date(a), as_date(b)
    if da and db:
        return da == db
    if kind == "number":
        x, y = parse_number(a), parse_number(b)
        if x is not None and y is not None:
            return _close(x, y)
    ca, cb = re.sub(r"[^a-z0-9]", "", fold(a)), re.sub(r"[^a-z0-9]", "", fold(b))
    if ca and ca == cb:  # the same identifier written with or without spaces or punctuation
        return True
    ga, gb = re.findall(r"\d+", fold(a)), re.findall(r"\d+", fold(b))
    if ga and gb and ga != gb:
        return False  # "3.15.3" and "3.15.2", "iPhone 15" and "iPhone 16" are different things
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return normalize(a) == normalize(b)
    if len(ta) == len(tb):
        return _words_match(ta, tb) or _words_match(tb, ta)
    short, long = (ta, tb) if len(ta) < len(tb) else (tb, ta)
    return _words_match(short, long)


def same_row(a: str, b: str) -> bool:
    """Two discovered names are the same item: identical words (initials may stand for a word), or, for names with
    numbers, the same numbers and no conflicting words ("Python 3.15.0" = "3.15.0", "Cohere" != "Coherent")."""
    ca, cb = re.sub(r"[^a-z0-9]", "", fold(a)), re.sub(r"[^a-z0-9]", "", fold(b))
    if ca and ca == cb:
        return True
    wa, wb = [w for w in re.findall(r"[a-z0-9]+", fold(a)) if w not in _GENERIC], [w for w in re.findall(r"[a-z0-9]+", fold(b)) if w not in _GENERIC]
    da, db = [w for w in wa if w.isdigit()], [w for w in wb if w.isdigit()]
    if da or db:
        if da != db:
            return False
        la, lb = {w for w in wa if not w.isdigit()}, {w for w in wb if not w.isdigit()}
        return la <= lb or lb <= la
    full_a, full_b = {w for w in wa if len(w) > 1}, {w for w in wb if len(w) > 1}
    if full_a != full_b or not full_a:
        return False
    initials_a, initials_b = {w for w in wa if len(w) == 1}, {w for w in wb if len(w) == 1}
    return all(any(x.startswith(i) for x in full_b) for i in initials_a - initials_b) and all(any(x.startswith(i) for x in full_a) for i in initials_b - initials_a)


def value_in(value: str, text: str, kind: str) -> bool:
    """True when the text states the value: its words, its identifier, or its number."""
    versions = re.findall(r"\d+(?:\.\d+){2,}", value or "")
    if versions:  # a version: only that exact version counts, alone or inside a name ("Python 3.15.3")
        if not all(re.search(rf"(?<![\d.]){re.escape(v)}(?![\d]|\.\d)", normalize(text)) for v in versions):
            return False
        if re.fullmatch(r"\s*v?\d+(?:\.\d+){2,}\s*", value):
            return True
    iso = re.fullmatch(r"\s*(\d{4})-(\d{2})(?:-(\d{2}))?\s*", value or "")
    if iso:  # a date: the text must state that date, not merely its year
        if iso[3]:
            d = as_date(value)
            return d is not None and (d in dates_in(normalize(text)) or d in slash_dates(text))
        y, m = int(iso[1]), int(iso[2])
        return any((d.year, d.month) == (y, m) for d in dates_in(normalize(text)) + slash_dates(text))
    digits = re.search(r"-?\d[\d,]*(?:\.\d+)?", normalize(value))
    if digits and (kind == "number" or not re.search(r"[a-z]{4,}", normalize(value))):
        number = parse_number(value)
        plain = float(digits[0].replace(",", ""))
        if any(_close(x, n) for n in numbers_in(text) for x in (number, plain) if x is not None):
            return True
    compact_value = re.sub(r"[^a-z0-9]", "", fold(value))
    if len(compact_value) >= 6 and compact_value in re.sub(r"[^a-z0-9]", "", fold(text)):
        return True
    tv = _tokens(value)
    return bool(tv) and _words_match(tv, set(re.findall(r"[a-z0-9]+", fold(text))))


class _Group:
    def __init__(self, label: str) -> None:
        self.label = label
        self.items: list[Evidence] = []
        self.undated_challenge: Evidence | None = None

    def newest(self, today: dt.date, official_only: bool = False) -> dt.date | None:
        dates = [e.when(today) for e in self.items if e.when(today) and (e.official or not official_only)]
        return max(dates) if dates else None

    def official(self) -> bool:
        return any(e.official for e in self.items)


def _same_source(a: Evidence, b: Evidence) -> bool:
    if host(a.url) == host(b.url):
        return True
    key = copy_key(a.title, a.source_text)
    if key and key == copy_key(b.title, b.source_text):  # two pages with no text are not copies of each other
        return True
    ta, tb = title_words(a.title), title_words(b.title)
    short, long = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(short) >= 5 and long[: len(short)] == short:
        return True
    slug_a, slug_b = url_slug(a.url), url_slug(b.url)
    if slug_a and (slug_a == slug_b or slug_a.startswith(slug_b) or slug_b.startswith(slug_a)):
        return True
    return same_text(a.source_text, b.source_text)


def independent_sources(items: list[Evidence]) -> list[Evidence]:
    """One representative per independent source, official and newest first."""
    ordered = sorted(items, key=lambda e: (e.official, e.published or e.effective or dt.date.min), reverse=True)
    picked: list[Evidence] = []
    for item in ordered:
        if not any(_same_source(item, p) for p in picked):
            picked.append(item)
    return picked


class Ledger:
    def __init__(self, slots: list[Slot]) -> None:
        self.slots = list(slots)
        self.evidence: dict[str, list[Evidence]] = {s.id: [] for s in self.slots}

    def add_slot(self, slot: Slot) -> None:
        if slot.id not in self.evidence:
            self.slots.append(slot)
            self.evidence[slot.id] = []

    def add(self, item: Evidence) -> bool:
        bucket = self.evidence.setdefault(item.slot_id, [])
        for e in bucket:
            if e.url == item.url and e.stance == item.stance and normalize(e.value or "") == normalize(item.value or ""):
                return False
        bucket.append(item)
        return True

    def _groups(self, items: list[Evidence], kind: str) -> list[_Group]:
        groups: list[_Group] = []
        for item in items:
            for g in groups:
                if same_value(g.label, item.value, kind):
                    g.items.append(item)
                    break
            else:
                g = _Group(item.value)
                g.items.append(item)
                groups.append(g)
        return groups

    def judge(self, slot: Slot, today: dt.date) -> Verdict:
        items = self.evidence.get(slot.id, [])
        supports = [e for e in items if e.stance == "supports" and e.value]
        # A departure that takes effect later does not count yet.
        rulings = [e for e in items if e.stance == "rules_out" and e.value and not (e.effective and e.effective > today)]
        future = [e for e in supports if e.effective and e.effective > today]
        if slot.kind == "role" and future:
            # If anything says a person starts later, and nothing says they have started, none of their evidence counts yet
            # ("today appointed X" plus "X takes office on 8 February").
            started = [e for e in supports if e.effective and e.effective <= today]
            # Only fresh news spreads: a stated future date, or "will become" on a page from the last few months. An old or
            # undated "will become" has most likely happened by now.
            fresh = [f for f in future if f.effective > today + dt.timedelta(days=1) or (f.published and (today - f.published).days <= FRESH_DAYS)]
            for e in supports:
                if e not in future and any(same_value(e.value, f.value, slot.kind) for f in fresh) and not any(
                    same_value(e.value, s.value, slot.kind) for s in started
                ):
                    future.append(e)
        groups = self._groups([e for e in supports if e not in future], slot.kind)
        future_labels = [g.label for g in self._groups(future, slot.kind)]

        ruled_out, used_rulings, live = [], [], []
        for g in groups:
            beaten_by = None
            for r in rulings:
                if not same_value(g.label, r.value, slot.kind):
                    continue
                r_date = r.when(today)
                if r_date and all((e.when(today) is None or e.when(today) < r_date) for e in g.items):
                    beaten_by = r
                    break
                if r_date is None and all(e.when(today) is None for e in g.items):
                    g.undated_challenge = r  # age unknown on both sides: contested, not settled
            if beaten_by:
                ruled_out.append(g.label)
                used_rulings.append(beaten_by)
            else:
                live.append(g)

        if not live:
            reason = "no page supported a value"
            if ruled_out:
                reason = "; ".join(f"{label} ruled out by newer evidence" for label in ruled_out) + "; no other value found"
            return Verdict(None, None, "missing", used_rulings, ruled_out, future_labels, reason)

        winner, contested = self._pick(live, today, slot.kind)
        alternatives = [g.label for g in live if g is not winner] + [x for x in future_labels if x not in ruled_out]
        sources = independent_sources(winner.items)
        official_items = [e for e in winner.items if e.official]
        strong = bool(official_items) or len(sources) >= 2
        strong_dates = [d for d in (e.when(today) for e in (official_items or sources)) if d]
        recent = slot.kind != "role" or (bool(strong_dates) and (today - max(strong_dates)).days <= ROLE_MAX_AGE_DAYS)

        if winner.undated_challenge is not None and not contested:
            reason = f"an undated page says {winner.label} no longer holds this, and the supporting pages are undated too"
            citations = sources[: MAX_CITATIONS - 1] + [winner.undated_challenge]
            return Verdict(winner.label, "low", "conflict", citations, ruled_out, alternatives, reason)
        if contested:
            confidence, status, reason = "low", "conflict", "sources disagree and neither date nor officialness settles it"
        elif strong and recent:
            confidence, status, reason = "high", "settled", "official or independent sources agree"
        elif not recent:
            confidence, status, reason = "medium", "stale", "support is undated or older than 12 months"
        else:
            confidence, status, reason = "medium", "single", "one unofficial source"
        return Verdict(winner.label, confidence, status, sources[:MAX_CITATIONS], ruled_out, alternatives, reason)

    def _pick(self, live: list[_Group], today: dt.date, kind: str = "role") -> tuple[_Group, bool]:
        """Choose the value. Returns (winner, contested)."""
        if len(live) == 1:
            return live[0], False
        newest = [(g.newest(today), g) for g in live]
        if kind == "check" and all(d for d, _ in newest):
            # Qualification: newer evidence decides only when it is strong (official, or two independent sources), so one
            # misread news story cannot overturn an official page; otherwise a single official value wins.
            newest.sort(key=lambda t: t[0], reverse=True)
            lead = newest[0][1]
            if newest[0][0] > newest[1][0] and (lead.official() or len(independent_sources(lead.items)) >= 2):
                return lead, False
            officials = [g for g in live if g.official()]
            if len(officials) == 1:
                return officials[0], False
        elif kind == "role" and all(d for d, _ in newest):
            newest.sort(key=lambda t: t[0], reverse=True)
            if newest[0][0] > newest[1][0]:
                return newest[0][1], False
            tied = [g for d, g in newest if d == newest[0][0]]
            official_tied = [g for g in tied if g.official()]
            if len(official_tied) == 1:
                return official_tied[0], False
        else:
            officials = [g for g in live if g.official()]
            if len(officials) == 1:
                return officials[0], False
        best = max(live, key=lambda g: (len(independent_sources(g.items)), g.official(), g.newest(today) or dt.date.min))
        return best, True

    def best_guess(self, slot: Slot, today: dt.date) -> Verdict:
        """For a slot with no confirmed value: the value the most separate sources support, marked low. Never someone who
        has been ruled out or has not started yet. If nothing qualifies, the original verdict."""
        verdict = self.judge(slot, today)
        if slot.kind in ("check", "list", "listname"):
            return verdict
        later = [e.value for e in self.evidence.get(slot.id, []) if e.stance == "supports" and e.value and e.effective and e.effective > today + dt.timedelta(days=1)]
        waiting = verdict.alternatives if verdict.value is None else []
        barred = verdict.ruled_out + waiting + later  # ruled out, or known to start later
        items = [e for e in self.evidence.get(slot.id, []) if e.stance == "supports" and e.value and not (e.effective and e.effective > today)
                 and not any(same_value(e.value, b, slot.kind) for b in barred)]
        if not items:
            return verdict
        best = max(self._groups(items, slot.kind), key=lambda g: (len(independent_sources(g.items)), g.official(), g.newest(today) or dt.date.min))
        return Verdict(best.label, "low", "unconfirmed", independent_sources(best.items)[:MAX_CITATIONS], verdict.ruled_out, verdict.alternatives,
                       "best-supported value found; not confirmed")

    def judge_all(self, today: dt.date) -> dict[str, Verdict]:
        return {s.id: self.judge(s, today) for s in self.slots}

    def open_slots(self, today: dt.date, include_single: bool = False) -> list[Slot]:
        """Slots that need follow-up: missing, then conflicting, then stale (then single-source, if asked)."""
        wanted = {"missing", "conflict", "stale"} | ({"single"} if include_single else set())
        judged = [(s, self.judge(s, today).status) for s in self.slots if s.kind != "listname"]  # row names are checked by __qualifies
        open_ = [(s, st) for s, st in judged if st in wanted]
        return [s for s, _ in sorted(open_, key=lambda t: _STATUS_ORDER[t[1]])]
