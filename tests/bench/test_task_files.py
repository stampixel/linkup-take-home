"""Every committed task file must load, and every known answer must score as correct when given back verbatim."""

import pathlib
import re

import pytest

from bench.records import RunRecord
from bench.score import score_task
from bench.tasks import load_tasks

FILES = [p for p in (pathlib.Path("tasks/headline.jsonl"), pathlib.Path("tasks/samples.jsonl"), pathlib.Path("tasks/dev.jsonl")) if p.is_file()]
FILES += sorted(pathlib.Path("tasks/collect").glob("*.jsonl"))


class NoJudge:
    def same(self, question, gold, value):
        raise AssertionError(f"a verbatim answer needed the judge: {gold!r} vs {value!r}")


def first(value):
    return value["any"][0] if isinstance(value, dict) and "any" in value else value


def perfect_output(task) -> dict:
    out: dict = {}
    if task.data:
        out["rows"] = [dict(row) for row in task.data]
    for path, value in task.gold.items():
        value = first(value)
        if isinstance(value, list) and value and isinstance(value[0], dict):
            value = [{k: first(v) for k, v in row.items()} for row in value]
        m = re.fullmatch(r"([^.\[\]]+)\[(\d+)\]\.(.+)", path)
        if m:
            rows = out.setdefault(m[1], [])
            while len(rows) <= int(m[2]):
                rows.append({})
            rows[int(m[2])][m[3]] = value
        else:
            out[path] = value
    return out


@pytest.mark.parametrize("path", FILES, ids=[str(p) for p in FILES])
def test_known_answers_score_as_correct(path):
    for task in load_tasks(path):
        if not task.paths():
            continue
        record = RunRecord("check", "low", task.id, "completed", perfect_output(task), "", {}, 0.0, 1.0, None, None)
        scored = score_task(task, record, NoJudge())
        assert scored.score == 1.0, (task.id, scored.marks)


def test_headline_set_shape():
    f = pathlib.Path("tasks/headline.jsonl")
    if not f.is_file():
        pytest.skip("headline tasks not assembled yet")
    tasks = load_tasks(f)
    groups = {}
    for t in tasks:
        groups.setdefault(t.group, []).append(t.id)
    assert len(tasks) == 48 and {g: len(v) for g, v in groups.items()} == {g: 8 for g in ("people", "registry", "filings", "lists", "enrich", "traps")}
    assert all(t.set == "headline" for t in tasks)
