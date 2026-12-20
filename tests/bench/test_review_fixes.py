"""Regression tests for the milestone 2 review (money safety and scoring trust)."""

import asyncio
import json

import httpx
import pytest

from bench.index_test import found
from bench.records import FieldOut, RunRecord
from bench.run_exa import RunNotStarted, run_exa
from bench.score import mark, score_task
from bench.spend import ExaSpend, SpendError
from bench.store import Store
from bench.tasks import Task, TaskError, load_tasks

TASK = next(t for t in load_tasks("tasks/dev.jsonl") if t.id == "dev-ecb")
RECORDED = json.load(open("research/probes/data/exa_api/agent_stream.json"))
COMPLETED = next(e["data"] for e in RECORDED if e["event"] == "agent_run.completed")


class Judge:
    def __init__(self, answer=False):
        self.answer, self.calls = answer, []

    def same(self, q, gold, value):
        self.calls.append((gold, value))
        return self.answer


def spend_at(tmp_path, cap=19):
    s = ExaSpend(tmp_path / "spend.jsonl", cap=cap)
    s.initialise(0.0)
    return s


# --- money ---

class DropAfterCreated(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield f"event: agent_run.created\ndata: {json.dumps(RECORDED[0]['data'])}\n\n".encode()
        raise httpx.ReadError("connection dropped")


def test_drop_after_created_polls_instead_of_paying_again(tmp_path):
    posts, gets = [], []

    def handler(request):
        if request.method == "POST":
            posts.append(1)
            return httpx.Response(200, stream=DropAfterCreated(), headers={"content-type": "text/event-stream"})
        gets.append(1)
        return httpx.Response(200, json=COMPLETED)

    spend = spend_at(tmp_path)
    record = asyncio.run(run_exa(TASK, "minimal", Store(tmp_path), http=httpx.AsyncClient(transport=httpx.MockTransport(handler)), spend=spend, api_key="k"))
    assert len(posts) == 1 and gets and record.status == "completed"
    assert spend.total() == 0.012


def test_post_rejected_stores_nothing(tmp_path):
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "bad key"})))
    spend = spend_at(tmp_path)
    with pytest.raises(RunNotStarted):
        asyncio.run(run_exa(TASK, "low", Store(tmp_path), http=http, spend=spend, api_key="k"))
    assert not Store(tmp_path).has("exa", "low", TASK.id) and spend.total() == 0.0


def test_missing_ledger_refuses_until_initialised(tmp_path):
    s = ExaSpend(tmp_path / "nope.jsonl", cap=19)
    with pytest.raises(SpendError):
        s.total()
    s.initialise(1.152, note="earlier spend")
    assert s.total() == 1.152


def test_concurrent_reservations_cannot_pass_the_cap(tmp_path):
    spend = spend_at(tmp_path, cap=0.04)

    async def go():
        return await asyncio.gather(*(spend.reserve(0.025, f"t{i}") for i in range(3)), return_exceptions=True)

    results = asyncio.run(go())
    assert sum(not isinstance(r, Exception) for r in results) == 1
    assert spend.total() <= 0.04


def test_settle_replaces_reservation(tmp_path):
    spend = spend_at(tmp_path)
    rid = asyncio.run(spend.reserve(0.10, "t"))
    assert spend.total() == 0.10
    spend.settle(rid, "agent_run_x", 0.08)
    assert spend.total() == 0.08


# --- scoring ---

def test_word_subsets_go_to_the_judge():
    j = Judge(False)
    assert mark("Chief Revenue Officer", "Fractional Chief Revenue Officer", "q", j) == "wrong"
    assert mark("Rahul Patil", "R.", "q", j) == "wrong"
    assert mark("Christine Lagarde", "Pablo Hernandez de Cos, succeeding Christine Lagarde", "q", j) == "wrong"
    assert len(j.calls) == 3
    assert mark("Chinnu Susan Varghese", "Chinnu S. Varghese", "q", Judge()) == "correct"


def test_unparseable_numbers_and_dates_go_to_the_judge():
    j = Judge(True)
    assert mark(5660000000, "about $5.66 billion", "q", Judge()) == "correct"
    assert mark(2.5, "Q3: 2.5", "q", j) == "correct" and j.calls
    j2 = Judge(True)
    assert mark("2019-11-01", "November 1st, 2019", "q", j2) == "correct"
    assert mark("2019-11-01", "around the start of that November", "q", j2) == "correct" and j2.calls


def test_year_alone_does_not_find_a_date():
    assert not found("2026-12-01", "Copyright 2026 Braze")
    assert found("2026-12-01", "effective December 1, 2026")


def test_absent_field_is_unanswered_but_explicit_null_counts():
    task = Task("t", "dev", "traps", "q", {"type": "object", "properties": {"codename": {"type": ["string", "null"]}}}, {"codename": None})
    absent = RunRecord("x", "low", "t", "completed", {}, "", {}, 0, 1, None, None)
    explicit = RunRecord("x", "low", "t", "completed", {"codename": None}, "", {"codename": FieldOut(None, None, [], "none")}, 0, 1, None, None)
    assert score_task(task, absent, Judge()).marks == {"codename": "unanswered"}
    assert score_task(task, explicit, Judge()).marks == {"codename": "correct"}


def test_enrichment_rows_are_matched_by_input_keys():
    task = next(t for t in load_tasks("tasks/dev.jsonl") if t.id == "dev-executives")
    rows = [{"company": r["company"], "role": r["role"]} for r in task.data]
    rows[0], rows[1] = rows[1], rows[0]
    rows[0]["current_holder"], rows[1]["current_holder"] = "Joshua Murray", "Brad Floering"
    record = RunRecord("x", "low", task.id, "completed", {"rows": rows}, "", {}, 0, 1, None, None)
    marks = score_task(task, record, Judge()).marks
    assert marks["rows[0].current_holder"] == "correct" and marks["rows[1].current_holder"] == "correct"


def test_null_gold_on_non_nullable_field_is_rejected(tmp_path):
    f = tmp_path / "t.jsonl"
    f.write_text(json.dumps({"id": "a", "set": "dev", "group": "g", "query": "q", "output_schema": {"type": "object", "properties": {"x": {"type": "string"}}}, "gold": {"x": None}}) + "\n")
    with pytest.raises(TaskError, match="cannot be null"):
        load_tasks(f)
    f.write_text(json.dumps({"id": "a", "set": "dev", "group": "g", "query": "q", "output_schema": {"type": "object", "properties": {"x": {"type": "string"}}}, "gold": {"x": {"any": []}}}) + "\n")
    with pytest.raises(TaskError):
        load_tasks(f)


def test_scorer_does_not_import_agent_rules():
    import bench.citations, bench.index_test, bench.score
    for module in (bench.score, bench.index_test, bench.citations):
        assert "linkup_agent.ledger" not in open(module.__file__).read()


def test_linkup_harness_crash_is_not_stored(tmp_path, monkeypatch):
    import bench.run_linkup as rl

    async def crash(*a, **k):
        raise KeyError("ANTHROPIC_API_KEY")

    monkeypatch.setattr(rl, "run", crash)
    with pytest.raises(KeyError):
        asyncio.run(rl.run_linkup(TASK, "low", Store(tmp_path)))
    assert not Store(tmp_path).has("linkup", "low", TASK.id)


def test_index_test_reserves_before_searching(tmp_path):
    from bench import exa_search, index_test
    src = open(exa_search.__file__).read()
    assert "spend.reserve(" in src and "spend.settle(" in src and "spend.require(" not in src
    assert "ExaSearch(" in open(index_test.__file__).read() and "spend.require(" not in open(index_test.__file__).read()


def test_report_shows_missing_runs(tmp_path):
    from bench.score import summarize
    rec = RunRecord("exa", "low", "t", "failed", None, "", {}, 0.0, 0.0, None, "missing", None, {"missing": True})
    assert summarize([], [rec])["missing"] == 1
    assert "Missing" in open("bench/report.py").read()


class Recording(Judge):
    def same(self, q, gold, value):
        self.calls.append((q, gold, value))
        return self.answer


def test_identifier_inside_longer_text_goes_to_the_judge():
    j = Recording(True)
    assert mark("3.15.0", "Python 3.15.0", "q", j) == "correct" and j.calls
    j2 = Recording(True)
    assert mark("3.15.0", "3.15.1", "q", j2) == "wrong" and not j2.calls
    assert mark("952418325", "SIREN 952 418 325", "q", Recording(True)) == "correct"
    assert mark("952418325", "SIREN 952 418 326", "q", Recording(True)) == "wrong"


def test_list_cells_tell_the_judge_which_cell_it_checks():
    from bench.score import list_f1
    j = Recording(True)
    gold = [{"name": "Christine Lagarde", "position": "President"}]
    list_f1(gold, [{"name": "Christine Lagarde", "position": "President of the ECB"}], "Who is on the board?", j)
    q = next(q for q, g, v in j.calls if g == "President")
    assert "position" in q and "Christine Lagarde" in q


def test_list_names_are_matched_by_rule_before_the_judge_is_asked():
    from bench.score import list_f1
    j = Recording(False)
    gold = [{"name": "Christine Lagarde"}, {"name": "Philip R. Lane"}]
    list_f1(gold, [{"name": "Philip R. Lane"}, {"name": "Christine Lagarde"}], "q", j)
    assert not j.calls


def test_judge_is_told_it_checks_one_field():
    from bench.judge import SYSTEM
    assert "one field" in SYSTEM
