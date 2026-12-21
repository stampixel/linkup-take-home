"""Whole runs on recorded Linkup responses with a scripted model. No keys, no network."""

import asyncio
import datetime as dt
import json

import httpx

from linkup_agent import run
from linkup_agent.linkup import LinkupClient
from tests.fakes import FakeLinkup, FakeModel, recorded

TODAY = dt.date(2026, 12, 20)
NAME_SCHEMA = {"type": "object", "properties": {"name": {"type": ["string", "null"]}}}
EMPLOYER_SCHEMA = {"type": "object", "properties": {"employer": {"type": ["string", "null"]}}}
STRIPE_Q1 = "Who is the CTO of Stripe"
STRIPE_Q2 = "Stripe new chief technology officer after Rahul Patil left for Anthropic"


def plan_reply(slot_id, kind, subject, domains, *queries):
    return {
        "slots": [{"id": slot_id, "question": "q", "kind": kind, "subject": subject, "official_domains": domains}],
        "searches": [{"query": q, "depth": "standard", "slot_ids": [slot_id]} for q in queries],
    }


def evidence(slot_id, index, value, stance, quote, effective=""):
    return {"slot_id": slot_id, "result_index": index, "value": value, "stance": stance, "quote": quote, "effective_date": effective}


def stripe_setup():
    linkup = FakeLinkup({STRIPE_Q1: recorded("misses_linkup.jsonl", "stripe_cto_std"), STRIPE_Q2: recorded("packing_linkup.jsonl", "stripe_successor")})
    model = FakeModel(
        {
            "plan": [plan_reply("name", "role", "Stripe", ["stripe.com"], STRIPE_Q1)],
            "extract": [
                {
                    "evidence": [
                        evidence("name", 3, "Rahul Patil", "supports", "Stripe has promoted Rahul Patil to the new Chief Technology Officer"),
                        evidence("name", 5, "Rahul Patil", "rules_out", "Former Stripe CTO Rahul Patil started this week as the AI company's new chief technical officer"),
                    ]
                },
                {"evidence": [evidence("name", 0, "Rahul Patil", "rules_out", "Rahul Patil has joined Anthropic as our Chief Technology Officer")]},
            ],
            "follow_up": [{"searches": [{"query": STRIPE_Q2, "depth": "standard", "slot_ids": ["name"], "include_domains": [], "from_date": ""}], "fetches": []}],
            "text": [{"text": "Stripe has no publicly named CTO: Rahul Patil left for Anthropic in October 2025."}],
        }
    )
    return linkup, model


def test_stripe_low_returns_null_with_reason(tmp_path):
    linkup, model = stripe_setup()
    result = asyncio.run(run("Who is the CTO of Stripe?", effort="low", output_schema=NAME_SCHEMA, linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY))
    out = result.to_dict()
    assert out["status"] == "completed"
    assert out["output"]["structured"] == {"name": None}
    assert out["output"]["unfilled"] == ["name"]
    assert out["output"]["text"].startswith("Stripe has no publicly named CTO")
    grounding = out["output"]["grounding"][0]
    assert grounding["field"] == "name" and grounding["confidence"] is None
    assert "Rahul Patil ruled out" in grounding["note"]
    assert any("techbuzz.ai" in c["url"] for c in grounding["citations"])
    assert [c for c in linkup.calls if c[0] == "search"] == [("search", STRIPE_Q1), ("search", STRIPE_Q2)]
    assert out["costDollars"]["total"] <= 0.025
    assert out["costDollars"]["linkup"] == 0.01
    assert out["usage"]["searches"] == 2


def test_humke_low_picks_submittable_high(tmp_path):
    q = "Joey Humke current employer and job title"
    linkup = FakeLinkup({q: recorded("misses_linkup.jsonl", "humke_person_std")})
    model = FakeModel(
        {
            "plan": [plan_reply("employer", "role", "Joey Humke", [], q)],
            "extract": [
                {
                    "evidence": [
                        evidence("employer", 0, "Employ", "supports", "currently serving as the Chief Revenue Officer at Employ"),
                        evidence("employer", 6, "Submittable", "supports", "today named Joey Humke as Chief Revenue Officer"),
                        evidence("employer", 9, "Submittable", "supports", "today named Joey Humke as Chief Revenue Officer"),
                    ]
                }
            ],
            "text": [{"text": "Joey Humke is Chief Revenue Officer at Submittable."}],
        }
    )
    result = asyncio.run(run("Where does Joey Humke work now?", effort="low", output_schema=EMPLOYER_SCHEMA, linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY))
    out = result.to_dict()
    assert out["output"]["structured"] == {"employer": "Submittable"}
    assert out["output"]["grounding"][0]["confidence"] == "high"
    assert out["stopReason"] == "complete"
    assert "follow_up" not in [c["step"] for c in model.calls]  # settled after one round, so no follow-up was paid for


def test_budget_drops_extra_searches(tmp_path):
    many = [f"query {i}" for i in range(6)]
    model = FakeModel(
        {
            "plan": [plan_reply("answer", "other", "Acme", [], *many)],
            "extract": [{"evidence": []}] * 4,
            "follow_up": [{"searches": [{"query": f"more {i}", "depth": "fast", "slot_ids": ["answer"], "include_domains": [], "from_date": ""} for i in range(6)], "fetches": []}],
            "text": [{"text": "Nothing found."}],
        }
    )
    linkup = FakeLinkup()
    result = asyncio.run(run("Where is Acme based?", effort="low", linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY))
    out = result.to_dict()
    assert len([c for c in linkup.calls if c[0] == "search"]) == 3
    events = [json.loads(line) for line in (tmp_path / out["id"] / "trace.jsonl").read_text().splitlines()]
    assert any(e["type"] == "skipped" for e in events)
    assert out["output"]["structured"] is None
    assert out["costDollars"]["total"] <= 0.025


def test_trace_has_no_key(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=recorded("misses_linkup.jsonl", "stripe_cto_std"))

    linkup = LinkupClient(api_key="lk_should_never_be_logged", transport=httpx.MockTransport(handler))
    _, model = stripe_setup()
    result = asyncio.run(run("Who is the CTO of Stripe?", effort="low", output_schema=NAME_SCHEMA, linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY))
    run_dir = tmp_path / result.id
    blob = "".join(p.read_text() for p in run_dir.rglob("*") if p.is_file())
    assert "lk_should_never_be_logged" not in blob
    assert (run_dir / "result.json").is_file()


def test_linkup_error_does_not_crash(tmp_path):
    linkup = FakeLinkup(fail={STRIPE_Q1})
    model = FakeModel(
        {
            "plan": [plan_reply("name", "role", "Stripe", ["stripe.com"], STRIPE_Q1)],
            "follow_up": [{"searches": [], "fetches": []}],
            "text": [{"text": "No answer found."}],
        }
    )
    result = asyncio.run(run("Who is the CTO of Stripe?", effort="low", output_schema=NAME_SCHEMA, linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY))
    out = result.to_dict()
    assert out["status"] == "failed" and "HTTP 500" in out["error"]
    assert out["output"]["structured"] == {"name": None}
    assert out["output"]["grounding"][0]["note"].startswith("every search for this field failed")
    assert out["costDollars"]["linkup"] == 0


def test_enrichment_rows_keep_input_and_fill_fields(tmp_path):
    schema = {
        "type": "object",
        "properties": {"rows": {"type": "array", "items": {"type": "object", "properties": {"company": {"type": "string"}, "cfo": {"type": ["string", "null"]}}}}},
    }
    q = "Run separate web searches for: Snowflake CFO; Corcept Therapeutics CFO"
    linkup = FakeLinkup({q: recorded("misses_linkup.jsonl", "packed_6_std")})
    hits = recorded("misses_linkup.jsonl", "packed_6_std")["results"]
    snow = next(i for i, h in enumerate(hits) if "snowflake.com/en/news" in h["url"])
    corc = next(i for i, h in enumerate(hits) if "ir.corcept.com" in h["url"])
    model = FakeModel(
        {
            "plan": [
                {
                    "slots": [
                        {"id": "rows[0].cfo", "question": "Snowflake CFO", "kind": "role", "subject": "Snowflake", "official_domains": ["snowflake.com"]},
                        {"id": "rows[1].cfo", "question": "Corcept CFO", "kind": "role", "subject": "Corcept Therapeutics", "official_domains": ["corcept.com"]},
                    ],
                    "searches": [{"query": q, "depth": "standard", "slot_ids": ["rows[0].cfo", "rows[1].cfo"]}],
                }
            ],
            "extract": [
                {
                    "evidence": [
                        evidence("rows[0].cfo", snow, "Brad Floering", "supports", "has been appointed as the company’s Chief Financial Officer"),
                        evidence("rows[1].cfo", corc, "Joshua Murray", "supports", "today announced the appointment of · Joshua Murray as Chief Financial Officer (CFO)"),
                    ]
                }
            ],
            "follow_up": [{"searches": [], "fetches": []}],
            "text": [{"text": "Snowflake's CFO is Brad Floering; Corcept's is Joshua Murray."}],
        }
    )
    rows = [{"company": "Snowflake"}, {"company": "Corcept Therapeutics"}]
    result = asyncio.run(run("Find each company's CFO", effort="low", output_schema=schema, input={"data": rows}, linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY))
    out = result.to_dict()
    assert out["output"]["structured"] == {"rows": [{"company": "Snowflake", "cfo": "Brad Floering"}, {"company": "Corcept Therapeutics", "cfo": "Joshua Murray"}]}
    fields = {g["field"]: g for g in out["output"]["grounding"]}
    assert fields["rows[0].company"]["note"] == "from input"
    assert fields["rows[0].cfo"]["citations"][0]["url"].startswith("https://www.snowflake.com/")
    assert out["usage"]["searches"] == 1
