"""Benchmark tools fixed after the final outside audit."""

import json
import pathlib

from bench import replay
from bench.claim_check import OUT, passages, table
from bench.store import Store
from bench.tasks import load_tasks


def test_the_replay_still_gives_the_published_numbers(monkeypatch, tmp_path, capsys):
    published = json.loads(pathlib.Path("results/replay-harness-changes.json").read_text())
    saved = {}
    monkeypatch.setattr(pathlib.Path, "write_text", lambda self, text, *a, **k: saved.update({self.name: text}))
    replay.main([])
    assert json.loads(saved["replay-harness-changes.json"]) == published


def test_every_saved_record_points_to_a_trace_in_this_repo():
    for r in Store("results").load_all():
        trace = r.extra.get("trace")
        if trace and r.system.startswith("linkup"):
            assert not trace.startswith("/") and pathlib.Path(trace, "trace.jsonl").exists(), (r.system, r.effort, r.task_id)


def test_the_saved_citation_table_matches_its_verdicts():
    saved, tasks = json.loads(OUT.read_text()), load_tasks("tasks/headline.jsonl")
    ids = {t.id for t in tasks}
    records = [r for r in Store("results").load_all() if r.task_id in ids and r.system in ("linkup", "exa")]
    assert table(tasks, records, saved["verdicts"]) == saved["summary"]
    netflix = next(v for k, v in saved["verdicts"].items() if k.startswith("linkup|high|h-filings-07|net_income_usd"))
    assert netflix["status"] == "not backed"  # the page has a "3" on it, and the answer 3.0 is still wrong


def test_passages_show_the_exact_figure_before_loose_matches():
    page = "3 " * 400 + " net income was $3,663,927 thousand for the quarter " + "3 " * 400
    assert "3,663,927 thousand" in passages(3663927000.0, page, limit=1)
