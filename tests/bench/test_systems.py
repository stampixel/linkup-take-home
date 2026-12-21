"""Systems beyond the two agents: the search swap, feature-off labels, repeats, the per-row index test."""

import asyncio
import json

import httpx

from bench.exa_search import ExaSearch
from bench.spend import ExaSpend
from bench.store import Store
from bench.tasks import Task


def spend_at(tmp_path, cap=19):
    s = ExaSpend(tmp_path / "spend.jsonl", cap=cap)
    s.initialise(0.0)
    return s


def exa_handler(seen):
    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        return httpx.Response(200, json={"requestId": "r", "costDollars": {"total": 0.004}, "results": [
            {"title": f"About {body['query']}", "url": f"https://x.example/{len(seen)}", "publishedDate": "2026-12-01T00:00:00.000Z",
             "highlights": [f"{body['query']} is described here.", "Second highlight."]}]})
    return handler


def test_swap_splits_a_packed_query_into_one_exa_search_per_part(tmp_path):
    seen = []
    spend = spend_at(tmp_path)
    exa = ExaSearch(httpx.AsyncClient(transport=httpx.MockTransport(exa_handler(seen))), "k", spend)
    r = asyncio.run(exa.search("Run separate web searches for: Stripe CTO 2026; Stripe CTO left", depth="standard", max_results=20, include_domains=["stripe.com"], from_date="2026-11-01"))
    assert [b["query"] for b in seen] == ["Stripe CTO 2026", "Stripe CTO left"]
    assert all(b["type"] == "lite" and b["numResults"] == 10 and b["includeDomains"] == ["stripe.com"] and b["startPublishedDate"].startswith("2026-11-01") for b in seen)
    assert len(r.hits) == 2 and r.hits[0].content.startswith("Stripe CTO 2026 is described here.") and r.hits[0].published == "2026-12-01"
    assert r.cost == 0.005  # charged to the agent at Linkup's price, so its budget behaves the same
    assert spend.total() == 0.008 and exa.exa_cost == 0.008


def test_swap_search_refuses_past_the_cap(tmp_path):
    spend = spend_at(tmp_path, cap=0.003)
    exa = ExaSearch(httpx.AsyncClient(transport=httpx.MockTransport(exa_handler([]))), "k", spend)
    r = asyncio.run(exa.search("Stripe CTO", depth="fast", max_results=10))
    assert not r.hits and "cap" in r.error


def test_run_labels_for_feature_off_and_repeats():
    from bench.cli import system_plan
    assert system_plan("linkup") == ("linkup", "linkup", None)
    assert system_plan("exa-r2") == ("exa", "exa-r2", None)
    base, label, features = system_plan("linkup-no-packing")
    assert (base, label) == ("linkup", "linkup-no-packing") and features.packing is False and features.checks and features.official
    assert system_plan("swap")[:2] == ("swap", "swap")


def test_index_test_asks_once_per_row(tmp_path):
    from bench.index_test import index_task
    from tests.fakes import FakeLinkup
    task = Task("h-people-01", "headline", "people", "For each person, find where they work now.", None,
                {"rows[0].current_employer": "Acme Corp", "rows[1].current_employer": "Globex"},
                data=[{"person": "Jane Doe", "previously_at": "Initech"}, {"person": "John Roe", "previously_at": "Hooli"}],
                index_template="Where does {person}, formerly of {previously_at}, work now?")
    lk = FakeLinkup({"Where does Jane Doe, formerly of Initech, work now?": {"results": [{"type": "text", "name": "Jane Doe joins Acme Corp", "url": "https://a.example", "content": "Jane Doe joins Acme Corp"}]}})
    seen = []
    out = asyncio.run(index_task(task, Store(tmp_path), linkup=lk, exa_http=httpx.AsyncClient(transport=httpx.MockTransport(exa_handler(seen))), exa_key="k", spend=spend_at(tmp_path)))
    assert [q for _, q in lk.calls] == ["Where does Jane Doe, formerly of Initech, work now?", "Where does John Roe, formerly of Hooli, work now?"]
    assert len(seen) == 2
    assert out["engines"]["linkup"]["found"] == {"rows[0].current_employer": True, "rows[1].current_employer": False}


def test_deliberate_subsets_are_not_counted_as_missing():
    from bench.cli import expected_ids
    tasks = [Task(f"t{i}", "headline", "people", "q", None, {}) for i in range(6)]
    subsets = {"high": ["t0", "t1"], "feature_off": ["t0", "t1", "t2"], "repeats": ["t5"]}
    assert expected_ids("linkup", "low", tasks, subsets) == {f"t{i}" for i in range(6)}
    assert expected_ids("exa", "high", tasks, subsets) == {"t0", "t1"}
    assert expected_ids("linkup-no-packing", "medium", tasks, subsets) == {"t0", "t1", "t2"}
    assert expected_ids("exa-r2", "low", tasks, subsets) == {"t5"}
    assert expected_ids("exa", "high", tasks, None) == {f"t{i}" for i in range(6)}


def test_baseline_schema_drops_keywords_the_model_api_refuses():
    from bench.run_baseline import strict_schema
    s = strict_schema({"type": "object", "properties": {"m": {"type": "array", "maxItems": 12, "minItems": 1, "items": {"type": "object", "properties": {"n": {"type": "string", "format": "date"}}}}}})
    text = json.dumps(s)
    assert "maxItems" not in text and "minItems" not in text and s["properties"]["m"]["items"]["additionalProperties"] is False
