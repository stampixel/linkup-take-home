"""List building: discover candidates, turn them into rows, verify, stop, and assemble the output."""

import asyncio
import datetime as dt

from linkup_agent import run
from linkup_agent.ledger import Evidence, Ledger
from linkup_agent.linkup import SearchHit
from linkup_agent.loop import add_row, list_output
from linkup_agent.steps import ListSpec, schema_slots, to_candidates
from tests.fakes import FakeLinkup, FakeModel

TODAY = dt.date(2026, 12, 20)
LIST_SCHEMA = {"type": "object", "properties": {"companies": {"type": "array", "maxItems": 2, "items": {"type": "object", "properties": {
    "name": {"type": "string"}, "ceo": {"type": ["string", "null"]}}}}}}


def spec():
    return ListSpec("companies", "name", {"ceo": {"type": ["string", "null"]}}, 2)


def test_schema_slots_finds_lists_and_name_field():
    entries = schema_slots(LIST_SCHEMA, None)
    assert entries[0]["list"].name_field == "name" and entries[0]["list"].max_items == 2
    numbers_only = {"type": "object", "properties": {"xs": {"type": "array", "items": {"type": "object", "properties": {"n": {"type": "number"}}}}}}
    assert schema_slots(numbers_only, None)[0]["unsupported"] == "list items need a text field to name each row"


HITS = [SearchHit("Acme raises Series A", "https://news.example/acme", "Acme Inc. raised a Series A in March 2026 to recycle batteries.", "2026-03-02"),
        SearchHit("Bolt and Acme", "https://news.example/bolt", "Bolt Recycling and Acme both raised rounds this year.", "2026-05-01")]


def test_candidates_need_their_quote_and_name_in_the_page():
    cands = [{"name": "Acme Inc.", "result_index": 0, "quote": "Acme Inc. raised a Series A in March 2026 to recycle batteries"},
             {"name": "Zeta", "result_index": 0, "quote": "Zeta raised a Series A"},
             {"name": "Bolt Recycling", "result_index": 1, "quote": "Bolt Recycling and Acme both raised rounds this year"}]
    kept = to_candidates(cands, HITS)
    assert [c["name"] for c in kept] == ["Acme Inc.", "Bolt Recycling"]


def test_add_row_dedupes_and_respects_max_items():
    s, ledger = spec(), Ledger([])
    hit = HITS[0]
    assert add_row(ledger, s, "Acme Inc.", hit, "Acme Inc. raised a Series A", "Find battery recyclers") == 0
    assert add_row(ledger, s, "Acme", hit, "Acme Inc. raised a Series A", "Find battery recyclers") is None
    assert add_row(ledger, s, "Bolt Recycling", HITS[1], "Bolt Recycling and Acme", "Find battery recyclers") == 1
    assert add_row(ledger, s, "Cell Co", HITS[1], "Bolt Recycling and Acme", "Find battery recyclers") is None
    assert {sl.id for sl in ledger.slots} >= {"companies[0].name", "companies[0].ceo", "companies[0].__qualifies", "companies[1].ceo"}


def test_output_drops_rows_that_do_not_qualify_and_renumbers():
    s, ledger = spec(), Ledger([])
    add_row(ledger, s, "Acme Inc.", HITS[0], "Acme Inc. raised a Series A", "q")
    add_row(ledger, s, "Bolt Recycling", HITS[1], "Bolt Recycling and Acme", "q")
    ledger.add(Evidence("companies[0].__qualifies", "no", "supports", "Acme is a software company", "https://a.example", "a", official=True))
    ledger.add(Evidence("companies[1].ceo", "Jane Roe", "supports", "Bolt CEO Jane Roe", "https://bolt.example", "b", official=True))
    rows, grounding, unfilled = list_output(ledger, s, TODAY, {"type": "object", "properties": {"companies": LIST_SCHEMA["properties"]["companies"]}})
    assert rows == [{"name": "Bolt Recycling", "ceo": "Jane Roe"}]
    assert any(g["field"] == "companies[0].ceo" and g["citations"] for g in grounding)
    assert unfilled == []


def test_discovery_stops_when_a_round_finds_nothing_new(tmp_path):
    q1, more = "battery recyclers Series A 2026", "Find battery recyclers. Find more items not in this list: Acme Inc."
    plan = {"slots": [], "searches": [{"query": q1, "depth": "standard", "slot_ids": ["companies[]"]}]}
    page = {"results": [{"type": "text", "name": "Acme raises Series A", "url": "https://news.example/acme", "content": HITS[0].content}]}
    model = FakeModel({
        "plan": [plan],
        "discover": [{"candidates": [{"name": "Acme Inc.", "result_index": 0, "quote": "Acme Inc. raised a Series A in March 2026 to recycle batteries"}]}, {"candidates": []}],
        "extract": [{"evidence": [{"slot_id": "companies[0].__qualifies", "result_index": 0, "value": "yes", "stance": "supports",
                                   "quote": "Acme Inc. raised a Series A in March 2026 to recycle batteries", "effective_date": ""}]}, {"evidence": []}],
        "follow_up": [{"searches": [], "fetches": []}] * 3,
        "text": [{"text": "x"}],
    })
    linkup = FakeLinkup({q1: page, more: page})
    out = asyncio.run(run("Find battery recyclers", effort="low", output_schema=LIST_SCHEMA, linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY)).to_dict()
    assert [c["step"] for c in model.calls].count("discover") == 2
    assert out["output"]["structured"]["companies"] == [{"name": "Acme Inc.", "ceo": None}]


# --- trial findings, 20 Dec 2026 ---

from linkup_agent.ledger import Slot, same_value, value_in
from linkup_agent.steps import EXTRACT_SYSTEM, to_evidence

TODAY_ECB = dt.date(2026, 12, 20)
LAGARDE_SV = "När Pablo Hernández de Cos har blivit utnämnd påbörjar han sitt uppdrag den 8 februari 2027, precis efter att den nuvarande ordföranden, Christine Lagarde, lämnar sin tjänst."
LAGARDE_EN = "The former Bank of Spain governor will start an eight-year term as ECB president on 8 February 2027, after Christine Lagarde steps down."
BOONE = "Following their appointments, Laurence Boone will join the ECB on 4 January 2027."


def test_versions_are_distinct_rows_and_values():
    assert not same_value("3.15.3", "3.15.2", "other")
    assert not same_value("iPhone 15", "iPhone 16", "other")
    assert same_value("Python 3.15.0", "3.15.0", "other")
    assert not value_in("3.15.3", "Python 3.15.2 is out now", "other")
    assert value_in("3.15.3", "Python 3.15.3 is out now", "other")
    s = ListSpec(path="releases", name_field="version", fields={"release_date": {"type": ["string", "null"]}}, max_items=12)
    ledger = Ledger([])
    hit = SearchHit("Python releases", "https://www.python.org/downloads/", "Python 3.15.2 and Python 3.15.3", None)
    assert add_row(ledger, s, "3.15.2", hit, "Python 3.15.2", "q") == 0
    assert add_row(ledger, s, "3.15.3", hit, "Python 3.15.3", "q") == 1


def _ev(slot, value, stance, quote):
    hit = SearchHit("ECB news", "https://news.example/ecb", quote, "2026-12-17")
    return to_evidence([{"slot_id": slot.id, "result_index": 0, "value": value, "stance": stance, "quote": quote, "effective_date": ""}], [hit], [slot], TODAY_ECB)


def test_future_departure_does_not_rule_out_or_disqualify_now():
    name = Slot(id="members[0].name", question="name of Christine Lagarde", kind="other", subject="Christine Lagarde", row=0)
    kept, dropped = _ev(name, "Christine Lagarde", "rules_out", LAGARDE_EN)
    assert not kept and dropped[0]["why"].startswith("future change")
    check = Slot(id="members[0].__qualifies", question="Does Christine Lagarde meet every condition?", kind="check", subject="Christine Lagarde", row=0)
    kept, dropped = _ev(check, "no", "supports", LAGARDE_SV)
    assert not kept and dropped[0]["why"].startswith("future change")


def test_future_arrival_still_disqualifies_now():
    check = Slot(id="members[7].__qualifies", question="Does Laurence Boone meet every condition?", kind="check", subject="Laurence Boone", row=7)
    kept, _ = _ev(check, "no", "supports", BOONE)
    assert kept and kept[0].value == "no"


def test_extraction_prompt_says_changes_after_today_have_not_happened():
    assert "has not happened yet" in EXTRACT_SYSTEM


def test_unverified_blank_rows_are_dropped():
    s = ListSpec(path="members", name_field="name", fields={"position": {"type": ["string", "null"]}}, max_items=12)
    ledger = Ledger([])
    hit = SearchHit("ECB", "https://www.ecb.europa.eu/x", "Christine Lagarde, President. Laurence Boone will join.", "2026-12-14")
    add_row(ledger, s, "Christine Lagarde", hit, "Christine Lagarde, President", "q")
    add_row(ledger, s, "Laurence Boone", hit, "Laurence Boone will join", "q")
    ledger.add(Evidence("members[0].position", "President", "supports", "Christine Lagarde, President", hit.url, hit.name, source_text=hit.content))
    rows, _, _ = list_output(ledger, s, TODAY_ECB, {"type": "object", "properties": {"members": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "position": {"type": ["string", "null"]}}}}}})
    assert [r["name"] for r in rows] == ["Christine Lagarde"]


ECB_TABLE = "| Name | Position | Start | End |\n| - | - | - | - |\n| [Boris Vujčić](/ecb/decisions/html/cvvujcic.en.html) | Vice-President | 01/06/2026 | 31/05/2034 |"


def test_quotes_from_markdown_tables_and_links_still_match():
    from linkup_agent.text import quote_in
    assert quote_in("Boris Vujčić | Vice-President | 01/06/2026", ECB_TABLE)
    assert quote_in("Boris Vujčić Vice-President 01/06/2026", ECB_TABLE)
    assert not quote_in("Boris Vujčić | Governor | 01/06/2026", ECB_TABLE)


def test_dropped_discovery_candidates_carry_a_reason():
    hits = [SearchHit("ECB", "https://www.ecb.europa.eu/x", ECB_TABLE, "2026-07-07")]
    dropped = []
    kept = to_candidates([{"name": "Boris Vujčić", "result_index": 0, "quote": "Boris Vujčić | Vice-President"},
                          {"name": "Luis de Guindos", "result_index": 0, "quote": "Luis de Guindos | Vice-President"}], hits, dropped=dropped)
    assert [k["name"] for k in kept] == ["Boris Vujčić"]
    assert dropped and dropped[0]["name"] == "Luis de Guindos" and dropped[0]["why"] == "quote not found in page"
