import json

import pytest

from bench.tasks import TaskError, load_tasks


def test_dev_tasks_load():
    tasks = load_tasks("tasks/dev.jsonl")
    assert [t.id for t in tasks][:2] == ["dev-humke", "dev-mills"] and len(tasks) == 8


def test_graded_paths_skip_input_and_ungraded():
    task = next(t for t in load_tasks("tasks/dev.jsonl") if t.id == "dev-executives")
    paths = task.paths()
    assert "rows[0].current_holder" in paths and "rows[4].start_date" not in paths
    assert not any(p.endswith(".company") or p.endswith(".role") for p in paths)


def write(tmp_path, rows):
    f = tmp_path / "t.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return f


BASE = {"id": "a", "set": "dev", "group": "g", "query": "q", "output_schema": {"type": "object", "properties": {"name": {"type": "string"}}}, "gold": {"name": "x"}}


def test_gold_path_not_in_schema_is_rejected(tmp_path):
    with pytest.raises(TaskError, match="a: gold path 'nmae' is not in the schema"):
        load_tasks(write(tmp_path, [{**BASE, "gold": {"nmae": "x"}}]))


def test_duplicate_id_is_rejected(tmp_path):
    with pytest.raises(TaskError, match="duplicate id a"):
        load_tasks(write(tmp_path, [BASE, BASE]))
