"""High effort: settings, deep-search limit, parallel follow-up workers and the checker."""

import asyncio
import datetime as dt

from linkup_agent import cli, run
from linkup_agent.config import EFFORTS, HAIKU, SONNET
from linkup_agent.ledger import Evidence, Ledger, Slot
from linkup_agent.loop import checker_targets, worker_groups
from linkup_agent.steps import follow_up
from tests.fakes import FakeLinkup, FakeModel

TODAY = dt.date(2026, 12, 20)
NAME = {"type": "object", "properties": {"name": {"type": ["string", "null"]}}}


def test_high_settings():
    high = EFFORTS["high"]
    assert (high.cost_cap, high.time_cap, high.rounds, high.searches, high.fetches, high.deep) == (0.50, 300, 8, 30, 25, 2)
    assert high.workers and high.checker and high.planner == SONNET and high.worker == HAIKU
    assert not EFFORTS["low"].checker and not EFFORTS["medium"].workers and EFFORTS["medium"].deep == 0


def test_cli_accepts_high(tmp_path):
    model = FakeModel({"plan": [{"slots": [], "searches": []}]})
    assert cli.main(["run", "q", "--effort", "high", "--trace-dir", str(tmp_path)], linkup=FakeLinkup(), model=model) in (0, 3)


def test_deep_searches_are_limited():
    slot = Slot(id="a", question="q", kind="other", subject="Acme")
    reply = {"searches": [{"query": f"q{i}", "depth": "deep", "slot_ids": ["a"], "include_domains": [], "from_date": ""} for i in range(3)], "fetches": []}
    actions, *_ = asyncio.run(follow_up(FakeModel({"follow_up": [reply]}), SONNET, [slot], {}, seen_urls=[], searches_left=5, fetches_left=0, today=TODAY, deep_left=2))
    assert [a.depth for a in actions] == ["deep", "deep", "standard"]
    actions, *_ = asyncio.run(follow_up(FakeModel({"follow_up": [reply]}), SONNET, [slot], {}, seen_urls=[], searches_left=5, fetches_left=0, today=TODAY))
    assert {a.depth for a in actions} == {"standard"}


def test_worker_groups_by_row():
    slots = [Slot(id=f"rows[{i}].x", question="q", kind="other", row=i) for i in range(12)] + [Slot(id="other", question="q", kind="other")]
    groups = worker_groups(slots, size=5)
    assert [len(g) for g in groups] == [5, 5, 2, 1] and groups[-1][0].id == "other"


def test_high_run_uses_parallel_workers(tmp_path):
    rows = [{"company": f"Company {i}"} for i in range(12)]
    schema = {"type": "object", "properties": {"rows": {"type": "array", "items": {"type": "object", "properties": {"company": {"type": "string"}, "ceo": {"type": ["string", "null"]}}}}}}
    plan = {"slots": [{"id": f"rows[{i}].ceo", "question": f"CEO of Company {i}", "kind": "role", "subject": f"Company {i}", "official_domains": []} for i in range(12)],
            "searches": [{"query": "Run separate web searches for CEOs", "depth": "standard", "slot_ids": [f"rows[{i}].ceo" for i in range(12)]}]}
    nothing = {"searches": [], "fetches": []}
    model = FakeModel({"plan": [plan], "follow_up": [nothing] * 3, "text": [{"text": "x"}]})
    out = asyncio.run(run("Find each company's CEO", effort="high", output_schema=schema, input={"data": rows}, linkup=FakeLinkup(), model=model, trace_dir=tmp_path, today=TODAY)).to_dict()
    assert [c["step"] for c in model.calls].count("follow_up") == 3
    assert out["costDollars"]["total"] <= 0.50


def ev(slot, value, url, quote, **kw):
    return Evidence(slot_id=slot.id, value=value, stance=kw.pop("stance", "supports"), quote=quote, url=url, title=url, source_text=quote, **kw)


def test_checker_targets_conflicts_then_single_source_highs():
    a = Slot(id="a", question="q", kind="other", subject="A")
    b = Slot(id="b", question="q", kind="other", subject="B")
    c = Slot(id="c", question="q", kind="other", subject="C")
    ledger = Ledger([a, b, c])
    ledger.add(ev(a, "x", "https://one.example/1", "A is in x city", official=True))  # high, one source
    ledger.add(ev(b, "p", "https://two.example/1", "B is in p city"))
    ledger.add(ev(b, "q", "https://three.example/1", "B is in q city"))  # conflict
    ledger.add(ev(c, "m", "https://four.example/1", "C is in m city"))
    ledger.add(ev(c, "m", "https://five.example/1", "C was founded in m city"))  # high, two sources
    assert [s.id for s in checker_targets(ledger, TODAY)] == ["b", "a"]


def checked_run(tmp_path, check_hits):
    plan = {"slots": [{"id": "name", "question": "Who is the CTO of Acme?", "kind": "role", "subject": "Acme", "official_domains": ["acme.com"]}],
            "searches": [{"query": "Acme CTO", "depth": "standard", "slot_ids": ["name"]}]}
    first = {"results": [{"type": "text", "name": "Acme names Jane Roe CTO", "url": "https://acme.com/news/cto", "content": "Acme today named Jane Roe as Chief Technology Officer.", "publishedAt": "2026-11-01"}]}
    model = FakeModel({
        "plan": [plan],
        "extract": [{"evidence": [{"slot_id": "name", "result_index": 0, "value": "Jane Roe", "stance": "supports", "quote": "Acme today named Jane Roe as Chief Technology Officer", "effective_date": ""}]},
                    {"evidence": check_hits[1]}],
        "check": [{"searches": [{"query": "Jane Roe left Acme", "slot_ids": ["name"]}]}],
        "follow_up": [{"searches": [], "fetches": []}],
        "text": [{"text": "x"}],
    })
    linkup = FakeLinkup({"Acme CTO": first, "Jane Roe left Acme": check_hits[0]})
    out = asyncio.run(run("Who is the CTO of Acme?", effort="high", output_schema=NAME, linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY)).to_dict()
    return out, model


def test_checker_can_reopen_a_slot(tmp_path):
    left = {"results": [{"type": "text", "name": "Acme CTO Jane Roe leaves", "url": "https://news.example/acme", "content": "Acme said former CTO Jane Roe left the company last week.", "publishedAt": "2026-12-15"}]}
    out, model = checked_run(tmp_path, (left, [{"slot_id": "name", "result_index": 0, "value": "Jane Roe", "stance": "rules_out", "quote": "Acme said former CTO Jane Roe left the company last week", "effective_date": ""}]))
    steps = [c["step"] for c in model.calls]
    assert "check" in steps and steps.index("check") < steps.index("follow_up")
    assert out["output"]["structured"] == {"name": None}


def test_checker_finding_nothing_changes_nothing(tmp_path):
    out, model = checked_run(tmp_path, ({"results": []}, []))
    assert out["output"]["structured"] == {"name": "Jane Roe"} and out["output"]["grounding"][0]["confidence"] == "high"
