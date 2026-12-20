import asyncio
import datetime as dt

from linkup_agent.config import HAIKU
from linkup_agent.ledger import Slot
from linkup_agent.linkup import SearchHit
from linkup_agent.steps import FetchSpec, SearchSpec, follow_up, plan, schema_slots, to_evidence
from tests.fakes import FakeModel

TODAY = dt.date(2026, 12, 20)
ROWS_SCHEMA = {
    "type": "object",
    "properties": {
        "rows": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"company": {"type": "string"}, "ceo": {"type": ["string", "null"]}, "hq_city": {"type": ["string", "null"]}},
            },
        }
    },
}


def test_schema_slots_per_row_skip_known_fields():
    slots = schema_slots(ROWS_SCHEMA, [{"company": "Datadog"}, {"company": "Cohere"}])
    assert [s["path"] for s in slots] == ["rows[0].ceo", "rows[0].hq_city", "rows[1].ceo", "rows[1].hq_city"]
    assert slots[0]["row"] == 0 and slots[0]["context"] == {"company": "Datadog"}


def test_schema_slots_flat_and_nested():
    schema = {"type": "object", "properties": {"name": {"type": "string"}, "hq": {"type": "object", "properties": {"city": {"type": "string"}}}}}
    assert [s["path"] for s in schema_slots(schema, None)] == ["name", "hq.city"]


def test_schema_slots_list_without_rows_becomes_a_list():
    slots = schema_slots(ROWS_SCHEMA, None)
    assert slots[0]["list"].name_field == "company" and set(slots[0]["list"].fields) == {"ceo", "hq_city"}


def test_plan_fills_slots_and_forces_standard_for_multi_slot_search():
    reply = {
        "slots": [
            {"id": "rows[0].ceo", "question": "Who is Datadog's CEO?", "kind": "role", "subject": "Datadog", "official_domains": ["https://www.datadoghq.com"]},
            {"id": "made-up", "question": "?", "kind": "other", "subject": "", "official_domains": []},
        ],
        "searches": [{"query": "Datadog CEO; Datadog headquarters", "depth": "fast", "slot_ids": ["rows[0].ceo", "rows[0].hq_city"]}],
    }
    model = FakeModel({"plan": [reply]})
    result = asyncio.run(plan(model, HAIKU, "Enrich these companies", ROWS_SCHEMA, [{"company": "Datadog"}], TODAY))
    ids = [s.id for s in result.slots]
    assert ids == ["rows[0].ceo", "rows[0].hq_city"]  # the made-up slot is dropped, the missing one gets a default
    assert result.slots[0].official_domains == ["datadoghq.com"]
    assert result.slots[1].question  # default question from the path
    assert result.searches == [SearchSpec("Datadog CEO; Datadog headquarters", "standard", ["rows[0].ceo", "rows[0].hq_city"])]


def test_plan_without_schema_uses_model_slots():
    reply = {
        "slots": [{"id": "answer", "question": "Who is the CTO of Stripe?", "kind": "role", "subject": "Stripe", "official_domains": ["stripe.com"]}],
        "searches": [{"query": "Stripe CTO", "depth": "fast", "slot_ids": ["answer"]}],
    }
    result = asyncio.run(plan(FakeModel({"plan": [reply]}), HAIKU, "Who is the CTO of Stripe?", None, None, TODAY))
    assert [s.id for s in result.slots] == ["answer"]
    assert result.searches[0].depth == "fast"


HITS = [
    SearchHit("Stripe promotes Rahul Patil", "https://www.financemagnates.com/x", "Stripe has promoted Rahul Patil to the new Chief Technology Officer", "2024-08-27"),
    SearchHit("Anthropic taps former Stripe CTO", "https://www.techbuzz.ai/y/2025/10/02/z", "Former Stripe CTO Rahul Patil started this week as the AI company&#x27;s new chief technical officer", None),
]
SLOT = Slot(id="answer", question="Who is the CTO of Stripe?", kind="role", subject="Stripe", official_domains=["stripe.com"])


def test_to_evidence_checks_quotes_slots_and_indexes():
    candidates = [
        {"slot_id": "answer", "result_index": 0, "value": "Rahul Patil", "stance": "supports", "quote": "Stripe has promoted Rahul Patil to the new Chief Technology Officer", "effective_date": ""},
        {"slot_id": "answer", "result_index": 1, "value": "Rahul Patil", "stance": "rules_out", "quote": "Former Stripe CTO Rahul Patil started this week as the AI company's new chief technical officer", "effective_date": "2025-10-01"},
        {"slot_id": "answer", "result_index": 0, "value": "David Singleton", "stance": "supports", "quote": "Stripe has promoted David Singleton", "effective_date": ""},
        {"slot_id": "nope", "result_index": 0, "value": "x", "stance": "supports", "quote": "Stripe has promoted Rahul Patil", "effective_date": ""},
        {"slot_id": "answer", "result_index": 7, "value": "x", "stance": "supports", "quote": "Stripe has promoted Rahul Patil", "effective_date": ""},
    ]
    kept, dropped = to_evidence(candidates, HITS, [SLOT], TODAY)
    assert len(kept) == 2
    assert kept[0].published == dt.date(2024, 8, 27)
    assert kept[1].published == dt.date(2025, 10, 2)  # read from the URL
    assert kept[1].effective is None  # the quote does not state 2025-10-01, so the start date is not kept
    assert kept[1].stance == "rules_out"
    assert [d["why"] for d in dropped] == ["quote not found in page", "unknown slot", "unknown result"]


def test_follow_up_cleans_domains_and_only_fetches_seen_urls():
    reply = {
        "searches": [{"query": "Stripe new CTO 2026", "depth": "standard", "slot_ids": ["answer"], "include_domains": ["stripe.com", "not a domain"], "from_date": "2025-10-01"}],
        "fetches": [{"url": "https://www.financemagnates.com/x", "slot_ids": ["answer"]}, {"url": "https://unseen.example/z", "slot_ids": ["answer"]}],
    }
    actions, *_ = asyncio.run(
        follow_up(FakeModel({"follow_up": [reply]}), HAIKU, [SLOT], {}, seen_urls={h.url for h in HITS}, searches_left=2, fetches_left=2, today=TODAY)
    )
    assert actions == [
        SearchSpec("Stripe new CTO 2026", "standard", ["answer"], ["stripe.com"], "2025-10-01"),
        FetchSpec("https://www.financemagnates.com/x", ["answer"]),
    ]


def test_follow_up_respects_limits():
    reply = {"searches": [{"query": f"q{i}", "depth": "fast", "slot_ids": ["answer"], "include_domains": [], "from_date": ""} for i in range(5)], "fetches": []}
    actions, *_ = asyncio.run(follow_up(FakeModel({"follow_up": [reply]}), HAIKU, [SLOT], {}, seen_urls=set(), searches_left=1, fetches_left=0, today=TODAY))
    assert [a.query for a in actions] == ["q0"]


def test_plan_maps_single_mismatched_slot_id():
    schema = {"type": "object", "properties": {"name": {"type": ["string", "null"]}}}
    reply = {
        "slots": [{"id": "cto_name", "question": "Who is Stripe's current CTO?", "kind": "role", "subject": "Stripe", "official_domains": ["stripe.com"]}],
        "searches": [{"query": "Stripe CTO", "depth": "fast", "slot_ids": ["cto_name"]}],
    }
    result = asyncio.run(plan(FakeModel({"plan": [reply]}), HAIKU, "Who is the CTO of Stripe?", schema, None, TODAY))
    slot = result.slots[0]
    assert (slot.id, slot.question, slot.kind, slot.subject) == ("name", "Who is Stripe's current CTO?", "role", "Stripe")
    assert result.searches[0].slot_ids == ["name"]


def test_plan_default_question_keeps_the_task():
    schema = {"type": "object", "properties": {"name": {"type": ["string", "null"]}}}
    result = asyncio.run(plan(FakeModel({"plan": [{"slots": [], "searches": []}]}), HAIKU, "Who is the CTO of Stripe?", schema, None, TODAY))
    assert "Who is the CTO of Stripe?" in result.slots[0].question


def test_extract_prompt_includes_task():
    from linkup_agent.steps import extract

    model = FakeModel({"extract": [{"evidence": []}]})
    asyncio.run(extract(model, HAIKU, "Who is the CTO of Stripe?", [SLOT], HITS, TODAY))
    assert "Who is the CTO of Stripe?" in model.calls[-1]["user"].split("Slots:")[0]


DATE_SLOT = Slot(id="start", question="On what date did the current Submittable CRO start?", kind="date", subject="Submittable")
DATE_HITS = [
    SearchHit("Submittable Names Joey Humke CRO", "https://www.globenewswire.com/news-release/2026/12/14/x",
              "NEW YORK, Dec. 14, 2026 (GLOBE NEWSWIRE) -- Submittable, the platform that powers grants, today named Joey Humke as Chief Revenue Officer.", "2026-12-14"),
    SearchHit("Snowflake Appoints Brad Floering", "https://www.snowflake.com/en/news/press-releases/cfo-floering/",
              "Brad Floering has been appointed as the company’s Chief Financial Officer, effective December 1, 2026.", "2026-12-01"),
]


def test_date_from_dateline_is_dropped():
    candidates = [{"slot_id": "start", "result_index": 0, "value": "2026-12-14", "stance": "supports",
                   "quote": "NEW YORK, Dec. 14, 2026 (GLOBE NEWSWIRE) -- Submittable, the platform that powers grants, today named Joey Humke", "effective_date": ""}]
    kept, dropped = to_evidence(candidates, DATE_HITS, [DATE_SLOT], TODAY)
    assert kept == [] and dropped[0]["why"] == "date not stated in quote"


def test_date_stated_in_quote_is_kept():
    slot = Slot(id="start", question="On what date did Snowflake's CFO start?", kind="date", subject="Snowflake")
    candidates = [{"slot_id": "start", "result_index": 1, "value": "2026-12-01", "stance": "supports",
                   "quote": "has been appointed as the company’s Chief Financial Officer, effective December 1, 2026", "effective_date": "2026-12-01"}]
    kept, _ = to_evidence(candidates, DATE_HITS, [slot], TODAY)
    assert len(kept) == 1
