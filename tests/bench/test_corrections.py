"""Answer-key corrections made after the runs: applied only on request, never silently, and checked against the frozen key."""

import json

import pytest

from bench.tasks import Task, TaskError, apply_corrections


def tasks():
    return [Task("t1", "headline", "registry", "q", {"type": "object", "properties": {"city": {"type": ["string", "null"]}, "x": {"type": ["string", "null"]}}}, {"city": "Leiden", "x": "A"})]


def write(tmp_path, *rows):
    f = tmp_path / "corrections.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return f


def test_a_correction_changes_a_copy_not_the_frozen_task(tmp_path):
    frozen = tasks()
    out = apply_corrections(frozen, write(tmp_path, {"task": "t1", "path": "city", "old": "Leiden", "new": {"any": ["Leiden", "Blagnac"]}, "reason": "r", "source": {"url": "https://x", "quote": "Blagnac"}}))
    assert out[0].gold["city"] == {"any": ["Leiden", "Blagnac"]} and frozen[0].gold["city"] == "Leiden"


def test_a_dropped_field_is_not_scored(tmp_path):
    out = apply_corrections(tasks(), write(tmp_path, {"task": "t1", "path": "x", "old": "A", "drop": True, "reason": "ambiguous question"}))
    assert out[0].paths() == ["city"]


def test_a_correction_must_match_the_frozen_value_and_give_a_reason(tmp_path):
    with pytest.raises(TaskError, match="frozen value"):
        apply_corrections(tasks(), write(tmp_path, {"task": "t1", "path": "city", "old": "Paris", "new": "Rome", "reason": "r"}))
    with pytest.raises(TaskError, match="reason"):
        apply_corrections(tasks(), write(tmp_path, {"task": "t1", "path": "city", "old": "Leiden", "new": "Rome"}))
    with pytest.raises(TaskError, match="unknown"):
        apply_corrections(tasks(), write(tmp_path, {"task": "nope", "path": "city", "old": "Leiden", "new": "Rome", "reason": "r"}))
