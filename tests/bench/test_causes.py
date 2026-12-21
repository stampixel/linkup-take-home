"""One cause per lost field: retrieval, reading, reasoning or harness. Ours is read from the trace; Exa's is inferred."""

import json

from bench.causes import disagreements, exa_cause, linkup_cause
from bench.records import FieldOut, RunRecord
from bench.score import TaskScore
from bench.tasks import Task

TASK = Task("t1", "headline", "traps", "Who is the CEO of Acme?", {"type": "object", "properties": {"name": {"type": ["string", "null"]}}}, {"name": "Jane Doe"})


def trace(tmp_path, hits, added=(), dropped=(), stop="complete"):
    d = tmp_path / "run"
    (d / "raw").mkdir(parents=True)
    (d / "raw" / "001-search.json").write_text(json.dumps({"results": [{"name": h[0], "url": f"https://x.example/{i}", "content": h[1]} for i, h in enumerate(hits)]}))
    events = [{"type": "search", "query": "q", "raw": "raw/001-search.json"},
              {"type": "evidence", "added": [{"slot": "name", "value": v, "stance": "supports"} for v in added],
               "dropped": [{"slot_id": "name", "value": v, "why": w} for v, w in dropped]},
              {"type": "finish", "status": "completed", "stop": stop}]
    (d / "trace.jsonl").write_text("\n".join(json.dumps(e) for e in events))
    return d


def rec(value, system="linkup"):
    return RunRecord(system, "low", "t1", "completed", {"name": value}, "", {"name": FieldOut(value, "high", ["https://x.example/0"], "field")}, 0.01, 1, None, None)


def test_answer_never_retrieved_is_retrieval(tmp_path):
    c = linkup_cause(TASK, "name", rec(None), trace(tmp_path, [("Acme news", "Acme makes anvils.")]))
    assert (c["cause"], c["basis"]) == ("retrieval", "observed")


def test_retrieved_but_not_in_the_ledger_is_reading(tmp_path):
    c = linkup_cause(TASK, "name", rec(None), trace(tmp_path, [("Acme CEO", "Acme chief executive Jane Doe said.")]))
    assert c["cause"] == "reading"
    c = linkup_cause(TASK, "name", rec(None), trace(tmp_path / "b", [("Acme CEO", "Acme chief executive Jane Doe said.")], dropped=[("Jane Doe", "quote not found in page")]))
    assert c["cause"] == "reading" and "quote not found in page" in c["note"]


def test_in_the_ledger_but_not_chosen_is_reasoning(tmp_path):
    c = linkup_cause(TASK, "name", rec("John Roe"), trace(tmp_path, [("Acme CEO", "Acme chief executive Jane Doe said.")], added=["Jane Doe", "John Roe"]))
    assert c["cause"] == "reasoning"


def test_stopping_for_budget_or_time_before_finding_it_is_harness(tmp_path):
    c = linkup_cause(TASK, "name", rec(None), trace(tmp_path, [("Acme news", "Acme makes anvils.")], stop="budget"))
    assert c["cause"] == "harness"
    failed = RunRecord("linkup", "low", "t1", "failed", None, "", {}, 0.0, 1, None, "boom")
    assert linkup_cause(TASK, "name", failed, None)["cause"] == "harness"


def test_a_value_given_where_there_is_no_answer_is_reasoning(tmp_path):
    t = Task("t2", "headline", "traps", "What is Acme's code name?", TASK.output_schema, {"name": None})
    c = linkup_cause(t, "name", rec("Falcon"), trace(tmp_path, [("Acme", "Project Falcon rumours.")], added=["Falcon"]))
    assert c["cause"] == "reasoning"


def test_exa_causes_are_inferred_from_the_index_test_and_its_cited_pages():
    assert exa_cause(TASK, "name", rec(None, "exa"), index_found=False, cited_page_has=False) == {"cause": "retrieval", "basis": "inferred", "note": "not in Exa's top 10 for the plain query, nor on a page it cited"}
    c = exa_cause(TASK, "name", rec("John Roe", "exa"), index_found=True, cited_page_has=False)
    assert (c["cause"], c["basis"]) == ("reasoning", "inferred")
    c = exa_cause(TASK, "name", rec(None, "exa"), index_found=True, cited_page_has=False)
    assert (c["cause"], c["basis"]) == ("reading", "inferred")
    failed = RunRecord("exa", "low", "t1", "failed", None, "", {}, 0.025, 1, None, "timeout")
    assert exa_cause(TASK, "name", failed, index_found=True, cited_page_has=False) == {"cause": "harness", "basis": "observed", "note": "run failed: timeout"}


def test_disagreements_lists_fields_where_the_marks_differ():
    scores = {("linkup", "low"): [TaskScore("t1", {"name": "correct"}, 1.0)], ("exa", "low"): [TaskScore("t1", {"name": "wrong"}, 0.0)],
              ("linkup", "medium"): [TaskScore("t1", {"name": "correct"}, 1.0)], ("exa", "medium"): [TaskScore("t1", {"name": "correct"}, 1.0)]}
    assert disagreements(scores) == [{"effort": "low", "task": "t1", "path": "name", "linkup": "correct", "exa": "wrong"}]


# --- report additions ---

def _rec(system, effort, task_id, cost=0.01, seconds=1.0, status="completed"):
    return RunRecord(system, effort, task_id, status, {}, "", {}, cost, seconds, None, None)


def test_summary_has_the_accepted_measures():
    from bench.score import summarize
    scores = [TaskScore("a", {"x": "correct", "y": "wrong"}, 0.5), TaskScore("b", {"x": "correct", "y": "unanswered"}, 0.5)]
    s = summarize(scores, [_rec("linkup", "low", "a", cost=0.02), _rec("linkup", "low", "b", cost=0.02)])
    assert s["correct"] == 0.5 and s["wrong"] == 0.25 and s["unanswered"] == 0.25
    assert round(s["attempted_accuracy"], 3) == round(2 / 3, 3)            # SimpleQA: correct / (correct + incorrect)
    assert round(s["f_score"], 3) == round(2 * 0.5 * (2 / 3) / (0.5 + 2 / 3), 3)  # harmonic mean of the two
    assert s["net_score"] == 25.0                                           # AA-Omniscience: correct minus incorrect, per 100
    assert s["hallucination_rate"] == 0.5                                   # incorrect / (incorrect + not attempted)
    assert s["cost_per_point"] == 0.04                                      # dollars per task-score point


def test_report_has_group_repeat_swap_feature_and_cause_sections():
    from bench.report import report
    tasks = [Task("h-people-01", "headline", "people", "q", None, {"x": "A"}), Task("h-lists-01", "headline", "lists", "q", None, {"x": "A"})]
    scores, records = {}, []
    def add(system, effort, task_id, score):
        scores.setdefault((system, effort), []).append(TaskScore(task_id, {"x": "correct" if score else "wrong"}, float(score)))
        records.append(_rec(system, effort, task_id))
    for t, (l, e) in zip(tasks, [(1, 0), (0, 1)]):
        add("linkup", "low", t.id, l); add("exa", "low", t.id, e)
    add("linkup-r2", "low", "h-people-01", 0); add("linkup-r3", "low", "h-people-01", 1)
    add("exa-r2", "low", "h-people-01", 0); add("exa-r3", "low", "h-people-01", 0)
    add("swap", "low", "h-people-01", 0)
    add("linkup", "medium", "h-people-01", 1); add("linkup-no-packing", "medium", "h-people-01", 0)
    causes = [{"effort": "low", "task": "h-people-01", "path": "x", "system": "exa", "cause": "retrieval", "basis": "inferred", "note": "n"},
              {"effort": "low", "task": "h-lists-01", "path": "x", "system": "linkup", "cause": "reading", "basis": "observed", "note": "n"}]
    text = report(tasks, records, scores, [], {}, causes=causes, subsets={"high": [], "feature_off": ["h-people-01"], "repeats": ["h-people-01"]})
    assert "**By group**" in text and "| people | Linkup |" in text and "| lists | Exa |" in text
    assert "**Repeat runs**" in text and "linkup: 1 of 1 tasks changed score" in text and "exa: 0 of 1" in text
    assert "**Search swap**" in text and "**One feature off**" in text and "linkup-no-packing" in text
    assert "**Why fields were lost**" in text and "| exa | 1 | 0 | 0 | 0 |" in text and "| linkup | 0 | 1 | 0 | 0 |" in text
    assert "**Accepted measures**" in text


def test_score_command_writes_causes_for_the_losing_side(tmp_path, capsys):
    from bench.cli import main
    from bench.store import Store
    tasks_file = tmp_path / "t.jsonl"
    tasks_file.write_text(json.dumps({"id": "t1", "set": "headline", "group": "traps", "query": "Who is the CEO of Acme?",
                                      "output_schema": {"type": "object", "properties": {"name": {"type": ["string", "null"]}}}, "gold": {"name": "Jane Doe"}}) + "\n")
    store = Store(tmp_path / "results")
    store.save(RunRecord("linkup", "low", "t1", "completed", {"name": "Jane Doe"}, "", {"name": FieldOut("Jane Doe", "high", [], "field")}, 0.01, 1, None, None), {})
    store.save(RunRecord("exa", "low", "t1", "completed", {"name": None}, "", {"name": FieldOut(None, None, [], "none")}, 0.025, 1, None, None), {})
    assert main(["score", "--tasks", str(tasks_file), "--results", str(tmp_path / "results"), "--no-citations"]) == 0
    causes = json.loads((tmp_path / "results" / "causes-t.json").read_text())
    assert [(c["system"], c["cause"], c["basis"]) for c in causes] == [("exa", "retrieval", "inferred")]
    assert "**Why fields were lost**" in capsys.readouterr().out


def test_tasks_with_no_graded_field_do_not_count_as_zero():
    from bench.score import paired, summarize
    scores = [TaskScore("a", {"x": "correct"}, 1.0), TaskScore("b", {}, 0.0)]
    s = summarize(scores, [_rec("linkup", "low", "a"), _rec("linkup", "low", "b")])
    assert s["task_score"] == 1.0 and s["tasks"] == 1 and s["ungraded_tasks"] == 1


def test_citation_pages_are_fetched_in_parallel_once_each():
    import asyncio
    from bench.citations import check_citations

    class Slow:
        def __init__(self):
            self.now = self.peak = 0
            self.urls = []

        async def get(self, url):
            self.urls.append(url)
            self.now += 1
            self.peak = max(self.peak, self.now)
            await asyncio.sleep(0.01)
            self.now -= 1
            return "Jane Doe runs Acme"

    recs = []
    for i in range(12):
        r = rec("Jane Doe")
        r.effort, r.fields = f"e{i}", {"name": FieldOut("Jane Doe", "high", [f"https://x.example/{i}", "https://shared.example"], "field")}
        recs.append(r)
    slow = Slow()
    out = asyncio.run(check_citations([TASK], recs, slow))
    assert len(out) == 12 and set(out.values()) == {"supported"}
    assert 1 < slow.peak <= 8 and slow.urls.count("https://shared.example") == 1


def test_a_citation_is_supported_by_a_table_printed_in_millions():
    import asyncio
    from bench.citations import check_citations

    class Page:
        async def get(self, url):
            return "(in millions) Total revenues 3,325 3,120 Net income 536 421"

    t = Task("t9", "headline", "filings", "q", None, {"rev": 3325000000, "ni": 536000000, "other": 777000000})
    r = RunRecord("exa", "low", "t9", "completed", {}, "", {p: FieldOut(v, "high", ["https://x.example"], "row") for p, v in t.gold.items()}, 0.0, 1, None, None)
    out = {k.split("|")[3]: v for k, v in asyncio.run(check_citations([t], [r], Page())).items()}
    assert out == {"rev": "supported", "ni": "supported", "other": "unsupported"}


def test_median_time_is_the_true_median_for_an_even_number_of_runs():
    from bench.score import summarize
    assert summarize([], [_rec("exa", "high", str(i), seconds=s) for i, s in enumerate((10.0, 13.0, 14.0, 30.0))])["p50_seconds"] == 13.5
