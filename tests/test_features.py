"""Feature switches for the feature-off benchmark runs. Every switch defaults to on, which is the normal agent."""

import asyncio
import datetime as dt
import tempfile

from linkup_agent import run
from linkup_agent.config import Features
from linkup_agent.ledger import Slot
from linkup_agent.linkup import SearchHit
from linkup_agent.loop import split_packed
from linkup_agent.steps import SearchSpec, to_evidence
from tests.fakes import FakeLinkup, FakeModel

T = dt.date(2026, 12, 20)
PACKED = "Run separate web searches for: Stripe CTO 2026; Stripe chief technology officer left"


def test_all_features_default_on():
    assert Features() == Features(checks=True, official=True, packing=True)


def test_packing_off_sends_one_search_per_part():
    parts = split_packed(SearchSpec(PACKED, "standard", ["answer"]))
    assert [p.query for p in parts] == ["Stripe CTO 2026", "Stripe chief technology officer left"]
    assert all(p.slot_ids == ["answer"] and p.depth == "standard" for p in parts)
    assert [p.query for p in split_packed(SearchSpec("Stripe CTO", "fast", ["answer"]))] == ["Stripe CTO"]


def _run(features):
    plan = {"slots": [{"id": "answer", "question": "Who is the CTO of Stripe?", "kind": "role", "subject": "Stripe", "official_domains": ["stripe.com"]}],
            "searches": [{"query": PACKED, "depth": "standard", "slot_ids": ["answer"]}]}
    more = {"searches": [{"query": "Stripe leadership page", "depth": "standard", "slot_ids": ["answer"], "include_domains": ["stripe.com"]}], "fetches": []}
    model = FakeModel({"plan": [plan], "extract": [{"evidence": []}] * 6, "follow_up": [more] + [{"searches": [], "fetches": []}] * 4, "text": [{"text": "x"}] * 2})
    lk = FakeLinkup({})
    lk.domains = []
    real = lk.search

    async def search(q, **kw):
        lk.domains.append(kw.get("include_domains"))
        return await real(q, **kw)

    lk.search = search
    asyncio.run(run("Who is the CTO of Stripe?", effort="low", linkup=lk, model=model, trace_dir=tempfile.mkdtemp(), today=T, features=features))
    return lk


def test_packing_off_in_a_run():
    assert ("search", PACKED) in _run(None).calls
    off = _run(Features(packing=False)).calls
    assert ("search", PACKED) not in off and ("search", "Stripe CTO 2026") in off


def test_official_off_drops_domain_limits():
    assert ["stripe.com"] in _run(None).domains
    assert all(d is None for d in _run(Features(official=False)).domains)


def test_checks_off_ignores_evidence_against_a_value():
    slot = Slot(id="answer", question="Who is the CTO of Stripe?", kind="role", subject="Stripe")
    q = "Former Stripe CTO Rahul Patil started this week as the AI company's new chief technical officer"
    hit = SearchHit("Stripe CTO moves", "https://news.example/a", q, "2026-10-02")
    c = [{"slot_id": "answer", "result_index": 0, "value": "Rahul Patil", "stance": "rules_out", "quote": q, "effective_date": ""}]
    on, _ = to_evidence(c, [hit], [slot], T)
    off, dropped = to_evidence(c, [hit], [slot], T, checks=False)
    assert on and on[0].stance == "rules_out"
    assert not off and dropped[0]["why"] == "checks off: evidence against a value is ignored"
    c[0]["stance"] = "supports"
    on, _ = to_evidence(c, [hit], [slot], T)
    off, _ = to_evidence(c, [hit], [slot], T, checks=False)
    assert on[0].stance == "rules_out" and off[0].stance == "supports"  # "former" is not read without checks
