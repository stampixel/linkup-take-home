import asyncio
import json

import httpx
import pytest

from bench.judge import Judge
from bench.run_exa import run_exa
from bench.spend import ExaSpend, SpendError


def ready(path, cap=19):
    s = ExaSpend(path, cap=cap)
    s.initialise(0.0)
    return s
from bench.store import Store
from bench.tasks import load_tasks
from tests.fakes import FakeModel

TASK = next(t for t in load_tasks("tasks/dev.jsonl") if t.id == "dev-ecb")


def sse(events):
    return "".join(f"event: {e['event']}\ndata: {json.dumps(e['data'])}\n\n" for e in events).encode()


RECORDED = json.load(open("research/probes/data/exa_api/agent_stream.json"))


def client(body: bytes, status=200, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(status, content=body, headers={"content-type": "text/event-stream"})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_exa_run_completed_with_cost(tmp_path):
    seen = []
    spend = ready(tmp_path / "spend.jsonl")
    record = asyncio.run(run_exa(TASK, "minimal", Store(tmp_path), http=client(sse(RECORDED), seen=seen), spend=spend, api_key="k"))
    assert record.status == "completed" and record.cost == 0.012
    assert seen[0]["effort"] == "minimal" and seen[0]["outputSchema"] == TASK.output_schema
    assert spend.total() == 0.012
    assert json.load(open(tmp_path / "exa" / "minimal" / "dev-ecb.events.json"))[0]["event"] == "agent_run.created"


def test_spend_guard_refuses_over_cap(tmp_path):
    spend = ready(tmp_path / "spend.jsonl", cap=0.02)
    spend.record("r1", "t", "low", 0.012)
    assert not spend.allow(0.025)
    with pytest.raises(SpendError):
        asyncio.run(run_exa(TASK, "low", Store(tmp_path), http=client(sse(RECORDED)), spend=spend, api_key="k"))


def test_spend_guard_refuses_corrupt_file(tmp_path):
    (tmp_path / "spend.jsonl").write_text("not json\n")
    with pytest.raises(SpendError):
        ExaSpend(tmp_path / "spend.jsonl", cap=19).allow(0.01)


def test_failed_stream_is_stored_and_not_retried(tmp_path):
    failed = [RECORDED[0], {"event": "agent_run.failed", "data": {"id": "x", "status": "failed", "error": {"code": "SERVER_ERROR", "message": "boom"}}}]
    calls = []
    record = asyncio.run(run_exa(TASK, "low", Store(tmp_path), http=client(sse(failed), seen=calls), spend=ready(tmp_path / "s.jsonl"), api_key="k"))
    assert record.status == "failed" and "boom" in record.error and len(calls) == 1
    assert Store(tmp_path).has("exa", "low", "dev-ecb")


def test_existing_result_is_skipped(tmp_path):
    store = Store(tmp_path)
    spend = ready(tmp_path / "s.jsonl")
    asyncio.run(run_exa(TASK, "minimal", store, http=client(sse(RECORDED)), spend=spend, api_key="k"))
    calls = []
    asyncio.run(run_exa(TASK, "minimal", store, http=client(sse(RECORDED), seen=calls), spend=spend, api_key="k"))
    assert calls == [] and spend.total() == 0.012


def test_judge_caches(tmp_path):
    model = FakeModel({"judge": [{"same": True, "why": "same role"}]})
    judge = Judge(tmp_path / "j.jsonl", model=model, model_name="claude-sonnet-5-5")
    assert judge.same("q", "Chief Revenue Officer", "CRO") is True
    assert Judge(tmp_path / "j.jsonl", model=FakeModel({})).same("q", "Chief Revenue Officer", "CRO") is True


def test_linkup_runner_stores_result_and_trace(tmp_path):
    from bench.run_linkup import run_linkup
    from bench.tasks import Task
    from tests.test_loop import NAME_SCHEMA, stripe_setup
    import datetime as dt
    linkup, model = stripe_setup()
    task = Task("t-stripe", "dev", "traps", "Who is the CTO of Stripe?", NAME_SCHEMA, {"name": None})
    record = asyncio.run(run_linkup(task, "low", Store(tmp_path), linkup=linkup, model=model, today=dt.date(2026, 12, 20)))
    assert record.status == "completed" and record.fields["name"].value is None
    assert record.cost <= 0.025 and record.extra["trace"].startswith(str(tmp_path))


def test_baseline_answers_from_memory(tmp_path):
    from bench.run_baseline import run_baseline, strict_schema
    model = FakeModel({"baseline": [{"name": "Christine Lagarde", "since": "2019-11-01"}]})
    record = asyncio.run(run_baseline(TASK, Store(tmp_path), model=model))
    assert record.fields["name"].value == "Christine Lagarde" and record.fields["name"].citations == []
    s = strict_schema({"type": "object", "properties": {"rows": {"type": "array", "items": {"type": "object", "properties": {"a": {"type": "string"}}}}}})
    assert s["additionalProperties"] is False and s["required"] == ["rows"]
    assert s["properties"]["rows"]["items"]["additionalProperties"] is False
