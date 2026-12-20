from bench.records import FieldOut, RunRecord
from bench.score import mark, paired, score_task, summarize
from bench.tasks import load_tasks


class FakeJudge:
    def __init__(self, answers=None):
        self.answers = answers or {}
        self.calls = []

    def same(self, question, gold, value):
        self.calls.append((gold, value))
        return self.answers.get((gold, value), False)


def test_dates_numbers_ids_and_names():
    j = FakeJudge()
    assert mark("2026-12-01", "December 1, 2026", "q", j) == "correct"
    assert mark(5660000000, "$5.66 billion", "q", j) == "correct"
    assert mark(47.5, "$47.50", "q", j) == "correct"
    assert mark("952418325", "952 418 325", "q", j) == "correct"
    assert mark("Chinnu Susan Varghese", "Chinnu S. Varghese", "q", j) == "correct"
    assert mark(5660000000, 5.1e9, "q", j) == "wrong"
    assert j.calls == []  # rules decided all of these


def test_null_rules():
    j = FakeJudge()
    assert mark(None, None, "q", j) == "correct"
    assert mark(None, "Rahul Patil", "q", j) == "wrong"
    assert mark("Christine Lagarde", None, "q", j) == "unanswered"


def test_any_of_and_judge_fallback():
    j = FakeJudge({("Chief Revenue Officer", "CRO"): True})
    assert mark({"any": ["ESO Solutions", "ESO"]}, "ESO", "q", j) == "correct"
    assert mark("Chief Revenue Officer", "CRO", "q", j) == "correct"
    assert mark("Chief Revenue Officer", "Chief Financial Officer", "q", j) == "wrong"
    assert len(j.calls) == 2


def test_score_task_counts_graded_fields_only():
    task = next(t for t in load_tasks("tasks/dev.jsonl") if t.id == "dev-ecb")
    record = RunRecord("exa", "low", "dev-ecb", "completed", {"name": "Christine Lagarde", "since": None}, "", {"name": FieldOut("Christine Lagarde", "high", [], "field"),
                       "since": FieldOut(None, None, [], "none")}, 0.025, 5.0, None, None)
    s = score_task(task, record, FakeJudge())
    assert s.marks == {"name": "correct", "since": "unanswered"} and s.score == 0.5


def test_failed_run_scores_zero():
    task = next(t for t in load_tasks("tasks/dev.jsonl") if t.id == "dev-ecb")
    record = RunRecord("exa", "low", "dev-ecb", "failed", None, "", {}, 0.0, 1.0, None, "boom")
    assert score_task(task, record, FakeJudge()).score == 0.0


def test_summarize_high_confidence_wrong_rate():
    task = next(t for t in load_tasks("tasks/dev.jsonl") if t.id == "dev-ecb")
    record = RunRecord("exa", "low", "dev-ecb", "completed", {"name": "Mario Draghi", "since": "2019-11-01"}, "", {"name": FieldOut("Mario Draghi", "high", [], "field"),
                       "since": FieldOut("2019-11-01", "high", [], "field")}, 0.025, 5.0, None, None)
    s = score_task(task, record, FakeJudge())
    summary = summarize([s], [record])
    assert summary["high_share"] == 1.0 and summary["high_wrong_rate"] == 0.5 and summary["task_score"] == 0.5


def test_paired_bootstrap_is_reproducible_and_zero_on_ties():
    a = {f"t{i}": i % 2 for i in range(20)}
    b = {f"t{i}": 0.5 for i in range(20)}
    assert paired(a, b) == paired(a, b)
    assert paired(a, a) == (0.0, 0.0, 0.0)


def test_list_gold_scored_by_row_f1():
    from bench.score import list_f1
    gold = [{"version": "3.15.0", "release_date": "2026-10-09"}, {"version": "3.15.1", "release_date": "2026-10-21"}]
    pred = [{"version": "3.15.1", "release_date": "2026-10-21"}, {"version": "3.15.0", "release_date": "October 9, 2026"}, {"version": "3.14.9", "release_date": "2026-10-01"}]
    f1 = list_f1(gold, pred, "q", FakeJudge())
    assert round(f1, 3) == round(2 * (4 / 6) * 1.0 / ((4 / 6) + 1.0), 3)
    assert list_f1(gold, [], "q", FakeJudge()) == 0.0
