"""Version 2: a best guess instead of a blank, and lists read whole from their official page."""

import asyncio
import datetime as dt
import json
import pathlib

from linkup_agent import run
from linkup_agent.config import Features
from linkup_agent.ledger import Evidence, Ledger, Slot
from tests.fakes import FakeLinkup, FakeModel

T = dt.date(2026, 12, 20)
CEO = Slot(id="ceo", question="Who is the chief executive of Acme?", kind="role", subject="Acme")


def ev(value, host, *, stance="supports", published=None, effective=None):
    return Evidence("ceo", value, stance, f"{value} is chief executive of Acme", f"https://{host}/a", host, published=published, effective=effective, source_text=f"{value} {host}")


def guess(*items):
    ledger = Ledger([CEO])
    for e in items:
        ledger.add(e)
    v = ledger.judge(CEO, T)
    return v if v.value is not None else ledger.best_guess(CEO, T)


def test_someone_who_has_not_started_is_never_the_best_guess():
    later = dt.date(2027, 2, 1)
    assert guess(ev("Jane Doe", "a.example", effective=later)).value is None
    assert guess(ev("Jane Doe", "a.example", effective=later), ev("Jane Doe", "b.example")).value is None


def test_someone_ruled_out_is_never_the_best_guess():
    assert guess(ev("John Roe", "a.example", published=dt.date(2025, 1, 1)), ev("John Roe", "b.example", stance="rules_out", published=dt.date(2026, 11, 1))).value is None


def test_best_guess_is_labelled_low_and_cited():
    ledger = Ledger([CEO])
    ledger.add(ev("Jane Doe", "a.example")); ledger.add(ev("Jane Doe", "b.example")); ledger.add(ev("John Roe", "c.example"))
    v = ledger.best_guess(CEO, T)
    assert (v.value, v.confidence, v.status) == ("Jane Doe", "low", "unconfirmed") and len(v.citations) == 2


SCHEMA = {"type": "object", "properties": {"members": {"type": "array", "maxItems": 5, "items": {"type": "object", "properties": {
    "name": {"type": "string"}, "role": {"type": ["string", "null"]}}}}}}
Q = "Who are the current members of the Acme board? Give their roles."
OFFICIAL = "https://acme.example/board"
PAGE = "# Board\n\nJane Doe\nChair\n\nJohn Roe\nChief Executive\n\nAnn Poe\nFinance Director\n"
NEWS = {"results": [{"type": "text", "name": "Acme news", "url": "https://news.example/1", "content": "Max Old, a member of the Acme board, spoke. Jane Doe, chair of Acme, agreed.", "publishedAt": "2026-10-01"}]}


def item(name, role, quote=None):
    return {"name": name, "quote": quote or f"{name}\n{role}", "fields": [{"field": "role", "value": role}]}


def go(tmp_path, reading, page=PAGE, features=None, url=OFFICIAL):
    plan = {"slots": [{"id": "members[]", "question": "board members", "kind": "list", "subject": "Acme board", "official_domains": ["acme.example"]}],
            "searches": [{"query": "Acme board", "depth": "standard", "slot_ids": ["members[]"]}]}
    found = {"candidates": [{"name": "Max Old", "result_index": 0, "quote": "Max Old, a member of the Acme board, spoke"}, {"name": "Jane Doe", "result_index": 0, "quote": "Jane Doe, chair of Acme, agreed"}]}
    model = FakeModel({"plan": [plan], "discover": [found] + [{"candidates": []}] * 5, "extract": [{"evidence": []}] * 8, "pick_page": [{"urls": [url]}],
                       "read_list": [reading], "follow_up": [{"searches": [], "fetches": []}] * 5, "text": [{"text": "x"}]})
    lk = FakeLinkup({"Acme board": NEWS}, {url: {"markdown": page}})
    out = asyncio.run(run(Q, effort="low", output_schema=SCHEMA, linkup=lk, model=model, trace_dir=tmp_path, today=T, features=features)).to_dict()
    return out, model, lk


FULL = {"official": True, "complete": True, "items": [item("Jane Doe", "Chair"), item("John Roe", "Chief Executive"), item("Ann Poe", "Finance Director")]}


def test_a_complete_official_page_decides_the_list(tmp_path):
    out, model, lk = go(tmp_path, FULL)
    rows = out["output"]["structured"]["members"]
    assert sorted((r["name"], r["role"]) for r in rows) == [("Ann Poe", "Finance Director"), ("Jane Doe", "Chair"), ("John Roe", "Chief Executive")]
    assert "Max Old" not in json.dumps(out["output"]["structured"])
    assert all(g["citations"] and g["citations"][0]["url"] == OFFICIAL for g in out["output"]["grounding"])
    assert ("fetch", OFFICIAL) in lk.calls


def test_rows_the_page_does_not_state_are_refused(tmp_path):
    out, *_ = go(tmp_path, {**FULL, "items": FULL["items"] + [item("Invented Person", "Director")]})
    assert "Invented Person" not in json.dumps(out["output"]["structured"])
    out, *_ = go(tmp_path / "b", {**FULL, "items": [item("Jane Doe", "Chair"), item("John Roe", "Treasurer", "John Roe\nChief Executive"), item("Ann Poe", "Finance Director")]})
    assert {r["name"]: r["role"] for r in out["output"]["structured"]["members"]}["John Roe"] is None


def test_an_incomplete_or_unofficial_page_adds_rows_but_does_not_close_the_list(tmp_path):
    for i, flags in enumerate(({"complete": False}, {"official": False})):
        d = tmp_path / str(i)
        out, *_ = go(d, {**FULL, **flags})
        events = [json.loads(l) for l in next(pathlib.Path(d).rglob("trace.jsonl")).read_text().splitlines()]
        assert next(e for e in events if e["type"] == "read_list")["closed"] is False
        assert "John Roe" in json.dumps(out["output"]["structured"])


def test_a_page_the_searches_did_not_return_settles_a_list_only_on_the_owners_site(tmp_path):
    go(tmp_path, FULL, url="https://unrelated.example/board")
    events = [json.loads(l) for l in next(tmp_path.rglob("trace.jsonl")).read_text().splitlines()]
    assert next(e for e in events if e["type"] == "read_list")["closed"] is False


def test_both_changes_can_be_switched_off(tmp_path):
    _, model, _ = go(tmp_path, FULL, features=Features(whole_lists=False, best_guess=False))
    assert not {"pick_page", "read_list"} & {c["step"] for c in model.calls}


def test_a_blank_field_gets_the_best_guess_in_a_run(tmp_path):
    schema = {"type": "object", "properties": {"ceo": {"type": ["string", "null"]}}}

    def once(features, d):
        plan = {"slots": [{"id": "ceo", "question": CEO.question, "kind": "role", "subject": "Acme", "official_domains": []}], "searches": [{"query": "Acme CEO", "depth": "fast", "slot_ids": ["ceo"]}]}
        hits = {"results": [{"type": "text", "name": "Acme", "url": "https://n.example/1", "content": "Jane Doe is chief executive of Acme.", "publishedAt": "2026-10-01"}]}
        e = {"evidence": [{"slot_id": "ceo", "result_index": 0, "value": "Jane Doe", "stance": "supports", "quote": "Jane Doe is chief executive of Acme", "effective_date": ""}]}
        model = FakeModel({"plan": [plan], "extract": [e] + [{"evidence": []}] * 4, "follow_up": [{"searches": [], "fetches": []}] * 4, "text": [{"text": "x"}]})
        return asyncio.run(run("Who is CEO of Acme?", effort="low", output_schema=schema, linkup=FakeLinkup({"Acme CEO": hits}), model=model, trace_dir=d, today=T, features=features))

    original = Ledger.judge

    def unsettled(self, slot, today):  # the judge finds nothing it can accept
        v = original(self, slot, today)
        v.value, v.confidence, v.status, v.citations = None, None, "missing", []
        return v

    Ledger.judge = unsettled
    try:
        assert once(None, tmp_path / "on").structured["ceo"] == "Jane Doe"
        assert once(Features(best_guess=False), tmp_path / "off").structured["ceo"] is None
    finally:
        Ledger.judge = original


# --- "has not started yet", read correctly ---

import pytest

from linkup_agent.linkup import SearchHit
from linkup_agent.steps import to_evidence

ROLE = Slot(id="r", question="Who is the chief executive of Acme?", kind="role", subject="Acme")


def judged(*items, slot=ROLE):
    """items: (value, quote, published)"""
    ledger = Ledger([slot])
    for i, (value, quote, published) in enumerate(items):
        hit = SearchHit(f"{slot.subject} news {value}", f"https://s{i}.example/{i}", quote, published)
        kept, _ = to_evidence([{"slot_id": slot.id, "result_index": 0, "value": value, "stance": "supports", "quote": quote, "effective_date": ""}], [hit], [slot], T)
        for e in kept:
            ledger.add(e)
    v = ledger.judge(slot, T)
    return (v if v.value else ledger.best_guess(slot, T)).value


NOW = "Acme is led by chief executive {}, who spoke on Monday"


@pytest.mark.parametrize("old,published", [
    ("Vincent Warnery will become chief executive of Acme, starting May 1", None),
    ("Vincent Warnery will become chief executive of Acme, starting May 1", "2021-02-10"),
    ("Effective April 25, 2024, Vincent Warnery will take over as chief executive of Acme", None),
])
def test_old_news_of_an_appointment_does_not_undo_the_present(old, published):
    assert judged(("Vincent Warnery", old, published), ("Vincent Warnery", NOW.format("Vincent Warnery"), None)) == "Vincent Warnery"


@pytest.mark.parametrize("quote", [
    "Acme CEO J. Kevin Akers is set to become chairman if shareholders re-elect him",
    "J. Kevin Akers, Acme's President and Chief Executive Officer, will assume the role of Chairman of the Board",
])
def test_a_current_holder_taking_another_job_still_holds_this_one(quote):
    assert judged(("J. Kevin Akers", quote, "2026-12-01")) == "J. Kevin Akers"


def test_the_successor_is_not_mistaken_for_the_one_leaving():
    ecb = Slot(id="r", question="Who is the President of the ECB?", kind="role", subject="ECB")
    got = judged(("Pablo Hernández de Cos", "Once appointed, Pablo Hernández de Cos will start his term as ECB President on 8 February 2027, immediately after the current President, Christine Lagarde, steps down.", "2026-12-14"),
                 ("Pablo Hernández de Cos", "The European Council formally appointed Pablo Hernández de Cos as President of the ECB on 16 December 2026.", "2026-12-17"),
                 ("Christine Lagarde", "ECB President Christine Lagarde answered questions from journalists", "2026-10-29"), slot=ecb)
    assert got == "Christine Lagarde"


@pytest.mark.parametrize("quote", ["Jane Doe will become chief executive of Acme on 1 February 2027", "Acme has named Jane Doe as its next chief executive", "Incoming Acme CEO Jane Doe will take office next year"])
def test_a_real_future_appointment_still_waits(quote):
    assert judged(("Jane Doe", quote, "2026-12-10"), ("Jane Doe", "Acme today appointed Jane Doe chief executive", "2026-12-10")) is None
