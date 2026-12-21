"""Bugs found by the final outside audit, each reproduced here before it was fixed."""

import asyncio
import datetime as dt
import json

import pytest

from linkup_agent import cli
from linkup_agent.ledger import Ledger, Slot
from linkup_agent.linkup import FetchResponse, SearchHit, SearchResponse
from linkup_agent.llm import ModelError
from linkup_agent.loop import _coerce, _State, _ask, run
from linkup_agent.steps import schema_slots, to_evidence
from linkup_agent.config import EFFORTS
from linkup_agent.trace import Trace

from .fakes import FakeLinkup, FakeModel

TODAY = dt.date(2026, 12, 20)
OPT = {"type": "object", "properties": {"note": {"type": "string"}}}


def go(tmp_path, schema=None, model=None, linkup=None, **kw):
    return asyncio.run(run("q", effort="low", output_schema=schema, linkup=linkup or FakeLinkup(), model=model, trace_dir=tmp_path, today=TODAY, **kw))


def planner(slots=(), searches=("s",)):
    return [{"slots": list(slots), "searches": [{"query": q, "depth": "standard", "slot_ids": []} for q in searches]}]


NOTHING = {"follow_up": [{"searches": [], "fetches": []}], "text": [{"text": "none"}]}


def role(value, quote, question="Who is the chief executive officer of Acme?", effective="", stance="supports", **hit):
    slot = Slot("name", question, "role", "Acme")
    page = SearchHit("Acme news", "https://news.example/a", quote, "2026-12-01")
    kept, _ = to_evidence([{"slot_id": "name", "result_index": 0, "value": value, "stance": stance, "quote": quote, "effective_date": effective}], [page], [slot], TODAY)
    ledger = Ledger([slot])
    for e in kept:
        ledger.add(e)
    return ledger.judge(slot, TODAY).value


def test_optional_field_with_no_answer_is_left_out_so_the_output_stays_valid(tmp_path):
    r = go(tmp_path, OPT, FakeModel({"plan": planner(), **NOTHING}))
    assert (r.structured, r.schema_valid, r.status) == ({}, True, "completed")
    assert r.unfilled == ["note"]  # still reported


def test_required_field_with_no_answer_is_null_and_partial(tmp_path):
    r = go(tmp_path, {**OPT, "required": ["note"]}, FakeModel({"plan": planner(), **NOTHING}))
    assert (r.structured, r.schema_valid, r.status) == ({"note": None}, False, "partial")


def test_choices_reach_the_planner_and_the_answer_uses_the_schemas_spelling():
    leaf = {"type": "string", "enum": ["active", "inactive"]}
    assert _coerce("Active", leaf) == ("active", True)
    assert _coerce("dissolved", leaf) == (None, False)
    assert _coerce(None, leaf) == (None, True)
    entry = schema_slots({"type": "object", "properties": {"status": leaf}}, None)[0]
    assert "active" in entry["description"] and "inactive" in entry["description"]


def test_list_values_split_on_semicolons_keep_names_with_and():
    leaf = {"type": "array", "items": {"type": "string"}}
    assert _coerce("Trinidad and Tobago; Japan", leaf) == (["Trinidad and Tobago", "Japan"], True)
    assert _coerce("Paris, Rome and Berlin", leaf) == (["Paris", "Rome", "Berlin"], True)


def test_date_first_announcement_does_not_install_the_new_holder():
    assert role("Jane Doe", "On January 10, 2027, Jane Doe will become chief executive of Acme.") is None
    assert role("Jane Doe", "Effective January 10, 2027, Acme's Jane Doe will take over as chief executive.") is None


def test_current_holder_is_not_marked_as_not_started_by_a_successors_date():
    assert role("Jeff Harmening", "She will succeed Jeff Harmening, who has served as CEO since June 2017, effective Jan. 1, 2027.", effective="2027-01-01") == "Jeff Harmening"


def test_current_holder_moving_to_another_job_still_holds_this_one():
    q = "Jeff Harmening will become executive chair as McNabb takes on the challenge of restoring profitable growth."
    assert role("Jeff Harmening", q) == "Jeff Harmening"
    assert role("Jane Doe", "Jane Doe will become chief executive of Acme.") is None  # the job asked about: not started
    assert role("Jane Doe", "Jane Doe will become chair and chief executive officer of Acme.") is None


@pytest.mark.parametrize("name,quote", [
    ("Theresa E. Wagler", "The board unanimously approved that effective January 1, 2027, Theresa E. Wagler will become the company's President and Chief Executive Officer upon Mark D. Millett's concurrent retirement."),
    ('Jerry W. "JJ" Fleeman, Jr.', 'Jerry W. "JJ" Fleeman, Jr. appointed as director effective December 2, 2026, and as CEO effective January 1, 2027.'),
])
def test_real_announcements_of_a_later_start_do_not_install_the_person(name, quote):
    assert role(name, quote, effective="2027-01-01") is None
    assert "Wagler" not in name or role(name, quote) is None  # even when the model leaves the date out


@pytest.mark.parametrize("quote", [
    "Once appointed, Pablo Hernández de Cos will start his term as President on 8 February 2027, immediately after the current President, Christine Lagarde, steps down.",
    "Once confirmed, Mr Hernández de Cos is expected to replace Christine Lagarde, when she leaves office on 7 February 2027.",
])
def test_the_person_being_replaced_later_still_holds_the_job(quote):
    assert role("Christine Lagarde", quote, question="Who is the president of Acme?", effective="2027-02-07") == "Christine Lagarde"


def test_supplied_fields_in_a_nested_list_are_kept(tmp_path):
    item = {"type": "object", "properties": {"name": {"type": "string"}, "site": {"type": ["string", "null"]}}, "required": ["name"]}
    schema = {"type": "object", "properties": {"nested": {"type": "object", "properties": {"items": {"type": "array", "items": item}}, "required": ["items"]}}, "required": ["nested"]}
    r = go(tmp_path, schema, FakeModel({"plan": planner(), **NOTHING}), input={"data": [{"name": "Acme"}]})
    assert r.structured["nested"]["items"][0]["name"] == "Acme" and r.schema_valid


def test_a_run_whose_every_search_failed_says_so(tmp_path):
    slot = {"id": "a", "question": "q?", "kind": "other", "subject": "", "official_domains": []}
    r = go(tmp_path, None, FakeModel({"plan": planner([slot]), **NOTHING}), FakeLinkup(fail={"s"}))
    assert r.status == "failed" and "HTTP 500" in r.error


def test_model_error_event_keeps_its_tokens(tmp_path):
    state = _State(EFFORTS["low"], 1e12, Trace(tmp_path / "t"))

    async def bad():
        raise ModelError("extract: invalid JSON", 0.001, 42, 13)

    asyncio.run(_ask(state, "extract", bad, EFFORTS["low"].worker, 100, 100))
    event = json.loads((tmp_path / "t/trace.jsonl").read_text().splitlines()[-1])
    assert (event["input_tokens"], event["output_tokens"], event["model"]) == (42, 13, EFFORTS["low"].worker)
    assert "seconds" in event


def test_a_search_cut_off_by_the_deadline_is_named_in_the_log(tmp_path, monkeypatch):
    class Slow(FakeLinkup):
        async def search(self, q, **kw):
            await asyncio.sleep(5)

    import dataclasses
    monkeypatch.setitem(EFFORTS, "low", dataclasses.replace(EFFORTS["low"], time_cap=0.8))
    slot = {"id": "a", "question": "q?", "kind": "other", "subject": "", "official_domains": []}
    r = go(tmp_path, None, FakeModel({"plan": planner([slot]), **NOTHING}), Slow())
    events = [json.loads(line) for line in open(f"{r.trace}/trace.jsonl")]
    assert any(e["type"] == "search" and e["query"] == "s" and "cut off" in e["error"] for e in events)
    assert events[-1]["usage"]["searches"] == 1


def test_a_prompt_longer_than_estimated_cannot_break_the_cost_cap(tmp_path):
    slot = {"id": "a", "question": "x" * 240_000, "kind": "other", "subject": "", "official_domains": []}
    model = FakeModel({"plan": planner([slot], searches=[]), "extract": [{"evidence": []}] * 4, **NOTHING})
    r = go(tmp_path, None, model)
    reserved_ok = r.cost_linkup + r.cost_model <= EFFORTS["low"].cost_cap
    assert reserved_ok and "text" not in [c["step"] for c in model.calls]  # too dear: the plain fallback text is used
    assert r.text


@pytest.mark.parametrize("args,words", [(["--schema", "nope.json"], "nope.json"), (["--data", "bad.json"], "bad.json"), (["--schema", "bogus.json"], "bogus.json"), (["--data", "obj.json"], "list")])
def test_bad_input_files_give_a_plain_error(tmp_path, monkeypatch, capsys, args, words):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bad.json").write_text("{oops")
    (tmp_path / "bogus.json").write_text('{"type": "bogus"}')
    (tmp_path / "obj.json").write_text('{"a": 1}')
    assert cli.main(["run", "q", *args], linkup=FakeLinkup(), model=FakeModel({})) == 2
    assert words in capsys.readouterr().err
