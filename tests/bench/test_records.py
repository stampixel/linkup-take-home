import json

from bench.records import FieldOut, RunRecord, flatten, from_exa, from_linkup
from bench.store import Store


def exa_run():
    events = json.load(open("research/probes/data/exa_api/agent_stream.json"))
    return next(e["data"] for e in events if e.get("event") == "agent_run.completed")


def test_flatten_paths():
    assert flatten({"rows": [{"a": 1, "b": None}], "x": {"y": "z"}, "tags": ["p", "q"]}) == {"rows[0].a": 1, "rows[0].b": None, "x.y": "z", "tags": ["p", "q"]}


def test_from_exa_null_has_no_citations():
    fields = from_exa(exa_run())
    assert fields["name"].value is None and fields["name"].citations == []


def test_from_exa_row_level_grounding_fans_out():
    run = {"output": {"structured": {"rows": [{"company": "Snowflake", "current_holder": "Brad Floering", "start_date": "2026-12-01"}]},
                      "grounding": [{"field": "structured.rows[0]", "citations": [{"url": "https://snowflake.com/x"}], "confidence": "high"}]}}
    fields = from_exa(run)
    assert fields["rows[0].current_holder"] == FieldOut("Brad Floering", "high", ["https://snowflake.com/x"], "row")
    assert fields["rows[0].start_date"].granularity == "row"


def test_from_exa_field_level_grounding():
    run = {"output": {"structured": {"siren": "952418325"},
                      "grounding": [{"field": "structured.siren", "citations": [{"url": "https://a.gouv.fr"}], "confidence": "high"}]}}
    assert from_exa(run)["siren"] == FieldOut("952418325", "high", ["https://a.gouv.fr"], "field")


def test_from_linkup():
    result = {"output": {"structured": {"name": None, "rows": [{"company": "S", "cfo": "B"}]},
                         "grounding": [{"field": "name", "citations": [], "confidence": None, "note": "x"},
                                       {"field": "rows[0].company", "citations": [], "confidence": None, "note": "from input"},
                                       {"field": "rows[0].cfo", "citations": [{"url": "https://s.com"}], "confidence": "high", "note": "y"}]}}
    fields = from_linkup(result)
    assert fields["rows[0].cfo"] == FieldOut("B", "high", ["https://s.com"], "field")
    assert fields["name"] == FieldOut(None, None, [], "none")


def test_store_round_trip(tmp_path):
    store = Store(tmp_path)
    record = RunRecord("exa", "low", "t1", "completed", {"name": None}, "text", {"name": FieldOut(None, None, [], "none")}, 0.025, 4.7, None, None)
    store.save(record, {"raw": True})
    assert store.has("exa", "low", "t1")
    loaded = store.load("exa", "low", "t1")
    assert loaded == record.__class__(**{**record.__dict__, "raw_path": loaded.raw_path})
    assert json.loads(open(loaded.raw_path).read()) == {"raw": True}
    assert [r.task_id for r in store.load_all()] == ["t1"]
