"""Regression tests for findings from the Codex audit and live runs (20 December 2026)."""

import asyncio
import datetime as dt
import json
import time

import httpx
import pytest

from linkup_agent import cli, run
from linkup_agent.config import EFFORTS, HAIKU
from linkup_agent.ledger import Evidence, Ledger, Slot, is_official
from linkup_agent.linkup import LinkupClient, SearchHit
from linkup_agent.llm import ModelReply
from linkup_agent.loop import _ask, _coerce, _State
from linkup_agent.steps import plan, to_evidence
from linkup_agent.trace import Trace
from tests.fakes import FakeLinkup, FakeModel

TODAY = dt.date(2026, 12, 20)


# --- Evidence must be about the subject (Codex critical 1) ---

def test_role_quote_must_name_subject():
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe")
    hits = [
        SearchHit("Anthropic hires a new CTO", "https://a.example/1", "Rahul Patil has joined Anthropic as our Chief Technology Officer.", "2025-10-07"),
        SearchHit("Anthropic taps former Stripe CTO", "https://b.example/2", "Rahul Patil started this week as the AI company's chief technical officer.", "2025-10-02"),
    ]
    candidates = [
        {"slot_id": "cto", "result_index": 0, "value": "Rahul Patil", "stance": "supports", "quote": "Rahul Patil has joined Anthropic as our Chief Technology Officer", "effective_date": ""},
        {"slot_id": "cto", "result_index": 1, "value": "Rahul Patil", "stance": "rules_out", "quote": "Rahul Patil started this week as the AI company's chief technical officer", "effective_date": ""},
    ]
    kept, dropped = to_evidence(candidates, hits, [slot], TODAY)
    assert [d["why"] for d in dropped] == ["subject not mentioned"]
    assert len(kept) == 1  # the subject is in the second page's title


# --- Judging rules (Codex important) ---

def ev(slot, value, url, quote, **kw):
    return Evidence(slot_id=slot.id, value=value, stance=kw.pop("stance", "supports"), quote=quote, url=url, title=url, source_text=quote, **kw)


def test_future_departure_does_not_rule_out_yet():
    slot = Slot(id="cfo", question="Who is Acme's CFO?", kind="role", subject="Acme")
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Jane Roe", "https://acme.example/team", "Jane Roe, Chief Financial Officer of Acme", published=dt.date(2026, 6, 1)))
    ledger.add(ev(slot, "Jane Roe", "https://news.example/x", "Acme said Jane Roe will step down as CFO on January 15, 2027", stance="rules_out",
                  published=dt.date(2026, 12, 10), effective=dt.date(2027, 1, 15)))
    assert ledger.judge(slot, TODAY).value == "Jane Roe"


def test_same_day_official_conflict_is_low():
    slot = Slot(id="hq", question="Where is Acme based?", kind="other", subject="Acme")
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Paris", "https://acme.example/a", "Acme is headquartered in Paris", official=True, published=dt.date(2026, 12, 1)))
    ledger.add(ev(slot, "Lyon", "https://sec.gov/b", "Acme is headquartered in Lyon", official=True, published=dt.date(2026, 12, 1)))
    assert ledger.judge(slot, TODAY).confidence == "low"


def test_official_domain_must_relate_to_subject():
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe", official_domains=["stripe.com", "fakenews.com"])
    assert slot.official_domains == ["stripe.com"]
    assert not is_official("https://fakenews.com/x", slot, "")


def test_planner_remap_only_when_unambiguous():
    schema = {"type": "object", "properties": {"ceo": {"type": "string"}, "cfo": {"type": "string"}}}
    reply = {
        "slots": [
            {"id": "x", "question": "Who is Acme's CFO?", "kind": "role", "subject": "Acme", "official_domains": []},
            {"id": "y", "question": "Who is Acme's CEO?", "kind": "role", "subject": "Acme", "official_domains": []},
        ],
        "searches": [],
    }
    result = asyncio.run(plan(FakeModel({"plan": [reply]}), HAIKU, "Acme leadership", schema, None, TODAY))
    assert [s.question for s in result.slots] == ["Acme leadership (field: ceo)", "Acme leadership (field: cfo)"]


def test_planner_sees_field_descriptions_and_rows_without_schema():
    schema = {"type": "object", "properties": {"start": {"type": "string", "description": "Date the person took the role"}}}
    model = FakeModel({"plan": [{"slots": [], "searches": []}, {"slots": [], "searches": []}]})
    asyncio.run(plan(model, HAIKU, "When did they start?", schema, None, TODAY))
    assert "Date the person took the role" in model.calls[-1]["user"]
    asyncio.run(plan(model, HAIKU, "Enrich", None, [{"company": "Datadog"}], TODAY))
    assert "Datadog" in model.calls[-1]["user"]


def test_coerce_numbers_with_units():
    assert _coerce("€3B", {"type": "number"}) == (3e9, True)
    assert _coerce("$478,834 million", {"type": "number"}) == (478_834e6, True)
    assert _coerce("1,260", {"type": "integer"}) == (1260, True)


# --- Budget and deadline (Codex critical 2) ---

class SlowModel:
    """Each call waits, then reports a cost of exactly the worst case for its max_tokens."""

    def __init__(self):
        self.started = 0

    async def ask(self, *, step, model, system, user, schema, max_tokens, effort):
        self.started += 1
        await asyncio.sleep(0.05)
        from linkup_agent.llm import price
        cost = price(model, input_tokens=(len(system) + len(user)) // 2 + 600, output_tokens=max_tokens)
        return ModelReply({}, 0, max_tokens, 0, cost, 0.05, model)


def test_parallel_model_calls_reserve_budget(tmp_path):
    effort = EFFORTS["low"]
    state = _State(effort, time.monotonic() + 30, Trace(tmp_path))
    state.linkup_cost = effort.cost_cap - effort.answer_reserve - 0.0025  # room for about one worst-case call
    model = SlowModel()

    async def one():
        return await _ask(state, "extract", lambda: model.ask(step="extract", model=HAIKU, system="s", user="u" * 400, schema={}, max_tokens=3000, effort="low"),
                          HAIKU, 400, max_tokens=3000)

    async def both():
        return await asyncio.gather(one(), one())

    asyncio.run(both())
    assert model.started == 1
    assert state.spent <= effort.cost_cap


def test_no_dispatch_after_deadline(tmp_path):
    state = _State(EFFORTS["low"], time.monotonic() - 1, Trace(tmp_path))
    model = SlowModel()
    result = asyncio.run(_ask(state, "extract", lambda: model.ask(step="extract", model=HAIKU, system="s", user="u", schema={}, max_tokens=100, effort="low"), HAIKU, 1, max_tokens=100))
    assert result is None and model.started == 0 and state.stop == "time"


# --- Output, failures and traces ---

NAME_REQUIRED = {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}


def plan_one(query):
    return {"slots": [{"id": "name", "question": "Who is the CTO of Stripe?", "kind": "role", "subject": "Stripe", "official_domains": ["stripe.com"]}],
            "searches": [{"query": query, "depth": "standard", "slot_ids": ["name"]}]}


def test_schema_invalid_result_is_partial(tmp_path):
    model = FakeModel({"plan": [plan_one("q")], "follow_up": [{"searches": [], "fetches": []}], "text": [{"text": "Unknown."}]})
    out = asyncio.run(run("Who is the CTO of Stripe?", effort="low", output_schema=NAME_REQUIRED, linkup=FakeLinkup(), model=model, trace_dir=tmp_path, today=TODAY)).to_dict()
    assert out["status"] == "partial" and out["schemaValid"] is False


def test_cli_exit_code_for_partial(tmp_path):
    schema_file = tmp_path / "s.json"
    schema_file.write_text(json.dumps(NAME_REQUIRED))
    model = FakeModel({"plan": [plan_one("q")], "follow_up": [{"searches": [], "fetches": []}], "text": [{"text": "Unknown."}]})
    code = cli.main(["run", "Who is the CTO of Stripe?", "--effort", "low", "--schema", str(schema_file), "--trace-dir", str(tmp_path)], linkup=FakeLinkup(), model=model)
    assert code == 3


def test_null_lists_pages_checked_and_failed_searches(tmp_path):
    hits = {"results": [{"type": "text", "name": "Stripe newsroom", "url": "https://stripe.com/newsroom", "content": "Stripe news about payments."}]}
    model = FakeModel({"plan": [plan_one("ok")], "extract": [{"evidence": []}], "follow_up": [{"searches": [], "fetches": []}], "text": [{"text": "x"}]})
    out = asyncio.run(run("Who is the CTO of Stripe?", effort="low", output_schema={"type": "object", "properties": {"name": {"type": ["string", "null"]}}},
                          linkup=FakeLinkup({"ok": hits}), model=model, trace_dir=tmp_path, today=TODAY)).to_dict()
    grounding = out["output"]["grounding"][0]
    assert grounding["checked"] == ["https://stripe.com/newsroom"]

    model = FakeModel({"plan": [plan_one("bad")], "follow_up": [{"searches": [], "fetches": []}], "text": [{"text": "x"}]})
    out = asyncio.run(run("Who is the CTO of Stripe?", effort="low", output_schema={"type": "object", "properties": {"name": {"type": ["string", "null"]}}},
                          linkup=FakeLinkup(fail={"bad"}), model=model, trace_dir=tmp_path, today=TODAY)).to_dict()
    assert out["output"]["grounding"][0]["note"].startswith("every search for this field failed")


def test_malformed_linkup_response_does_not_crash():
    def handler(request):
        return httpx.Response(200, json={"results": None})

    result = asyncio.run(LinkupClient(api_key="k", transport=httpx.MockTransport(handler)).search("x", depth="fast"))
    assert result.hits == [] and result.error is None


def test_trace_redacts_secrets(tmp_path):
    trace = Trace(tmp_path, secrets=["lk_secret_value_123"])
    trace.event("search", error="HTTP 401: invalid key lk_secret_value_123")
    trace.raw("search", {"echo": "lk_secret_value_123"})
    blob = "".join(p.read_text() for p in tmp_path.rglob("*") if p.is_file())
    assert "lk_secret_value_123" not in blob and "[redacted]" in blob


def test_exhausted_fake_script_is_not_swallowed(tmp_path):
    with pytest.raises(AssertionError):
        asyncio.run(run("q", effort="low", linkup=FakeLinkup(), model=FakeModel({}), trace_dir=tmp_path, today=TODAY))


def test_same_url_is_not_fetched_twice(tmp_path):
    page = {"results": [{"type": "text", "name": "Stripe", "url": "https://stripe.com/about", "content": "About Stripe and its team."}]}
    again = {"searches": [], "fetches": [{"url": "https://stripe.com/about", "slot_ids": ["name"]}]}
    model = FakeModel({"plan": [plan_one("ok")], "extract": [{"evidence": []}] * 3, "follow_up": [again, again], "text": [{"text": "x"}]})
    linkup = FakeLinkup({"ok": page}, fetches={"https://stripe.com/about": {"markdown": "About Stripe and its team."}})
    asyncio.run(run("Who is the CTO of Stripe?", effort="medium", output_schema={"type": "object", "properties": {"name": {"type": ["string", "null"]}}},
                    linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY))
    assert [c for c in linkup.calls if c[0] == "fetch"] == [("fetch", "https://stripe.com/about")]


# --- Claude reviewer findings ---

def test_value_must_appear_in_quote_or_title():
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe")
    hits = [SearchHit("Stripe leadership", "https://stripe.com/about", "Our leadership team is listed below. Stripe builds payments.", None)]
    c = {"slot_id": "cto", "result_index": 0, "value": "David Singleton", "stance": "supports", "quote": "Our leadership team is listed below", "effective_date": "2026-06-01"}
    kept, dropped = to_evidence([c], hits, [slot], TODAY)
    assert kept == [] and dropped[0]["why"] == "value not in quote"


def test_effective_date_must_be_in_quote():
    slot = Slot(id="cfo", question="Who is Snowflake's CFO?", kind="role", subject="Snowflake")
    hits = [SearchHit("Snowflake Appoints Brad Floering as CFO", "https://www.snowflake.com/x", "Brad Floering has been appointed as the company's CFO.", None)]
    c = {"slot_id": "cfo", "result_index": 0, "value": "Brad Floering", "stance": "supports", "quote": "Brad Floering has been appointed as the company's CFO", "effective_date": "2026-12-01"}
    kept, _ = to_evidence([c], hits, [slot], TODAY)
    assert kept[0].effective is None


def test_former_before_value_flips_to_rules_out():
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe")
    hits = [SearchHit("Anthropic taps former Stripe CTO", "https://a.example/x", "Former Stripe CTO Rahul Patil started this week at Anthropic.", "2025-10-02")]
    c = {"slot_id": "cto", "result_index": 0, "value": "Rahul Patil", "stance": "supports", "quote": "Former Stripe CTO Rahul Patil started this week at Anthropic", "effective_date": ""}
    kept, _ = to_evidence([c], hits, [slot], TODAY)
    assert kept[0].stance == "rules_out"


def test_find_date_skips_future_dates():
    from linkup_agent.text import find_date
    assert find_date("", "", "He will take office on February 8, 2027, the bank said on 14 December 2026.", today=TODAY) == dt.date(2026, 12, 14)


def test_undated_ruling_against_undated_support_is_contested():
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe")
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Rahul Patil", "https://a.example/1", "Rahul Patil is the CTO of Stripe"))
    ledger.add(ev(slot, "Rahul Patil", "https://b.example/2", "Former Stripe CTO Rahul Patil", stance="rules_out"))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.confidence == "low" and verdict.status == "conflict"
    assert "Rahul Patil" in verdict.reason


def test_undated_official_beats_old_dated_blog():
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe", official_domains=["stripe.com"])
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Jane Roe", "https://stripe.com/leadership", "Jane Roe, Chief Technology Officer", official=True))
    ledger.add(ev(slot, "John Doe", "https://blog.example/2019", "John Doe is Stripe's CTO", published=dt.date(2019, 3, 1)))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.value == "Jane Roe" and verdict.confidence == "medium"


def test_syndicated_copy_with_site_suffix_counts_once():
    from linkup_agent.ledger import independent_sources
    slot = Slot(id="cro", question="Who is Submittable's CRO?", kind="role", subject="Submittable")
    a = ev(slot, "Joey Humke", "https://www.financialcontent.com/article/x", "today named Joey Humke as Chief Revenue Officer")
    a.title = "Submittable Names Joey Humke Chief Revenue Officer to Lead Its Next Chapter of Growth"
    b = ev(slot, "Joey Humke", "https://wisevoter.com/2026/12/14/submittable-names-joey-humke-chief-revenue-officer", "Submittable named Joey Humke as Chief Revenue Officer on December 14, 2026")
    b.title = "Submittable Names Joey Humke Chief Revenue Officer | Wisevoter"
    assert len(independent_sources([a, b])) == 1


def test_official_domains_reject_paths_and_social_sites():
    slot = Slot(id="x", question="q", kind="role", subject="Joey Humke", official_domains=["linkedin.com/in/joey-humke", "crunchbase.com"])
    assert slot.official_domains == []


def test_wire_release_must_be_issued_about_subject_near_byline():
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe")
    text = ("ATLANTA, Dec. 1, 2026 /PRNewswire/ -- Acme Corp, the leading maker of industrial widgets for hospitals and schools across "
            "North America and Europe, today announced several board changes effective next quarter, including the appointment of "
            "John Doe, who previously served as an executive at Stripe, to its board.")
    assert not is_official("https://www.prnewswire.com/news-releases/acme-board", slot, text)


def test_dates_in_different_formats_are_the_same_value():
    from linkup_agent.ledger import same_value
    assert same_value("2026-12-01", "December 1, 2026", "date")


def test_arrays_of_strings_are_split():
    assert _coerce("Aravind Srinivas, Denis Yarats and Johnny Ho", {"type": "array", "items": {"type": "string"}}) == (["Aravind Srinivas", "Denis Yarats", "Johnny Ho"], True)


def test_text_step_only_states_settled_facts():
    from linkup_agent.ledger import Verdict
    from linkup_agent.steps import write_text
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe")
    stale = Verdict("John Doe", "medium", "stale", [], reason="support is undated or older than 12 months")
    model = FakeModel({"text": [{"text": "x"}]})
    asyncio.run(write_text(model, HAIKU, "Who is the CTO of Stripe?", [slot], {"cto": stale}, TODAY))
    user = model.calls[-1]["user"]
    assert "Unconfirmed" in user and "support is undated" in user


def test_linkup_client_repr_hides_key():
    assert "secret-key" not in repr(LinkupClient(api_key="secret-key"))


def test_stop_reason_when_model_asks_for_nothing(tmp_path):
    model = FakeModel({"plan": [plan_one("q")], "follow_up": [{"searches": [], "fetches": []}], "text": [{"text": "x"}]})
    out = asyncio.run(run("Who is the CTO of Stripe?", effort="low", output_schema={"type": "object", "properties": {"name": {"type": ["string", "null"]}}},
                          linkup=FakeLinkup(), model=model, trace_dir=tmp_path, today=TODAY)).to_dict()
    assert out["stopReason"] == "nothing_to_try"


def test_name_matching_is_symmetric_and_allows_short_forms():
    from linkup_agent.ledger import same_value
    assert same_value("Chinnu Susan Varghese", "Chinnu S. Varghese", "role")
    assert same_value("Chinnu S. Varghese", "Chinnu Susan Varghese", "role")
    assert same_value("William Gaybrick", "Will Gaybrick", "role")
    assert same_value("Will Gaybrick", "William Gaybrick", "role")
    assert not same_value("William Gaybrick", "Wilma Gaybrick", "role")
    assert not same_value("Jo Smith", "John Smith", "role")


def test_newer_ruling_applies_across_name_forms():
    slot = Slot(id="cto", question="Who is the CTO of Stripe?", kind="role", subject="Stripe")
    ledger = Ledger([slot])
    ledger.add(ev(slot, "William Gaybrick", "https://cryptobriefing.com/x", "signed it alongside CTO William Gaybrick", published=dt.date(2026, 10, 11)))
    ledger.add(ev(slot, "Will Gaybrick", "https://angld.ai/stripe", "Will Gaybrick is President of Technology and Business", stance="rules_out", published=dt.date(2026, 11, 15)))
    assert ledger.judge(slot, TODAY).value is None


def test_stale_role_always_gets_a_departure_search(tmp_path):
    from tests.fakes import recorded
    q = "Who is the CTO of Stripe"
    model = FakeModel({
        "plan": [{"slots": [{"id": "name", "question": "Who is the CTO of Stripe?", "kind": "role", "subject": "Stripe", "official_domains": ["stripe.com"]}],
                  "searches": [{"query": q, "depth": "standard", "slot_ids": ["name"]}]}],
        "extract": [{"evidence": [{"slot_id": "name", "result_index": 3, "value": "Rahul Patil", "stance": "supports",
                                   "quote": "Stripe has promoted Rahul Patil to the new Chief Technology Officer", "effective_date": ""}]},
                    {"evidence": []}],
        "follow_up": [{"searches": [], "fetches": []}],
        "text": [{"text": "x"}],
    })
    linkup = FakeLinkup({q: recorded("misses_linkup.jsonl", "stripe_cto_std")})
    asyncio.run(run("Who is the CTO of Stripe?", effort="low", output_schema={"type": "object", "properties": {"name": {"type": ["string", "null"]}}},
                    linkup=linkup, model=model, trace_dir=tmp_path, today=TODAY))
    searches = [c[1] for c in linkup.calls if c[0] == "search"]
    assert len(searches) == 2
    assert "Rahul Patil" in searches[1] and "left" in searches[1] and "Stripe" in searches[1]
