import asyncio
import json

from bench.cli import main
from bench.index_test import found, index_task
from bench.records import FieldOut, RunRecord
from bench.report import report
from bench.score import score_task
from bench.store import Store
from bench.tasks import Task, load_tasks
from tests.fakes import FakeLinkup, recorded


class NoJudge:
    def same(self, *a):
        return False


def test_found_handles_dates_numbers_and_alternatives():
    assert found("2026-12-01", "effective December 1, 2026")
    assert found(5660000000, "for approximately $5.66 billion in enterprise value")
    assert found({"any": ["ESO Solutions", "ESO"]}, "ESO names new leaders")
    assert not found("Christine Lagarde", "Pablo Hernandez de Cos")


def test_index_task_finds_answer_and_skips_null(tmp_path):
    import httpx
    task = Task("t", "dev", "g", "Who is the CTO of Stripe", {"type": "object", "properties": {"name": {"type": "string"}, "x": {"type": "string"}}},
                {"name": "Rahul Patil", "x": None})
    exa_body = {"requestId": "r", "results": [{"title": "Stripe promotes Rahul Patil", "url": "https://a", "highlights": ["Rahul Patil is CTO"]}], "costDollars": {"total": 0.004}}
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=exa_body)))
    from bench.spend import ExaSpend
    spend = ExaSpend(tmp_path / "spend.jsonl")
    spend.initialise(0.0)
    out = asyncio.run(index_task(task, Store(tmp_path), linkup=FakeLinkup({"Who is the CTO of Stripe": recorded("misses_linkup.jsonl", "stripe_cto_std")}),
                                 exa_http=http, exa_key="k", spend=spend))
    assert out["engines"]["linkup"]["found"] == {"name": True} and out["engines"]["exa"]["found"] == {"name": True}


def test_report_rows_and_paired_line():
    tasks = load_tasks("tasks/dev.jsonl")[:2]
    recs, scores = [], {}
    for system, value in (("linkup", "Submittable"), ("exa", "Hat Creek Consulting")):
        r = RunRecord(system, "low", "dev-humke", "completed", {"employer": value, "title": "Chief Revenue Officer"}, "", {"employer": FieldOut(value, "high", ["https://x"], "field"),
                      "title": FieldOut("Chief Revenue Officer", "high", [], "field")}, 0.02, 9.0, None, None)
        recs.append(r)
        scores[(system, "low")] = [score_task(tasks[0], r, NoJudge())]
    text = report(tasks, recs, scores, [], {"linkup|low|dev-humke|employer": "supported", "exa|low|dev-humke|employer": "unsupported"})
    assert "| exa | low | 1 | 0.50 |" in text and "| linkup | low | 1 | 1.00 |" in text
    assert "- low: +0.50" in text


def test_dry_run_calls_nothing(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("EXA_SPEND_FILE", str(tmp_path / "spend.jsonl"))
    assert main(["run", "--system", "exa", "--effort", "low,medium", "--results", str(tmp_path), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "would run 16 exa tasks" in out and "$1.000" in out
    assert not (tmp_path / "exa").exists()


def test_check_citations_statuses():
    from bench.citations import check_citations

    class PageFetcher:
        async def get(self, url):
            return {"https://ok": "Submittable today named Joey Humke as Chief Revenue Officer", "https://other": "Employ news"}.get(url)

    tasks = load_tasks("tasks/dev.jsonl")[:1]
    rec = RunRecord("linkup", "low", "dev-humke", "completed", {}, "", {
        "employer": FieldOut("Submittable", "high", ["https://ok"], "field"),
        "title": FieldOut("Chief Revenue Officer", "high", ["https://gone"], "field")}, 0.02, 9, None, None)
    out = asyncio.run(check_citations(tasks, [rec], PageFetcher()))
    assert {k.rsplit("|", 1)[0]: v for k, v in out.items()} == {"linkup|low|dev-humke|employer": "supported", "linkup|low|dev-humke|title": "unreachable"}
    rec.fields["employer"] = FieldOut("Submittable", "high", ["https://other"], "field")
    again = asyncio.run(check_citations(tasks, [rec], PageFetcher()))
    assert {k.rsplit("|", 1)[0]: v for k, v in again.items()}["linkup|low|dev-humke|employer"] == "unsupported"
    assert set(again) != set(out)  # a changed answer gets a new key, so old verdicts are never reused
