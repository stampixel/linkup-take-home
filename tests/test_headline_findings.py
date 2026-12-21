"""Two agent bugs the headline runs exposed. Fixed after the benchmark: the scored runs used the `benchmarked-agent` tag."""

import datetime as dt

import pytest

from linkup_agent.ledger import Ledger, Slot
from linkup_agent.linkup import SearchHit
from linkup_agent.steps import to_evidence

T = dt.date(2026, 12, 20)
CEO = Slot(id="ceo", question="Who is the chief executive of FedEx?", kind="role", subject="FedEx")


def evidence(slot, *items):
    hits = [SearchHit(f"{slot.subject} news {i}", f"https://site{i}.example/a", q, "2026-12-01") for i, (_, q) in enumerate(items)]
    cands = [{"slot_id": slot.id, "result_index": i, "value": v, "stance": "supports", "quote": q, "effective_date": ""} for i, (v, q) in enumerate(items)]
    return to_evidence(cands, hits, [slot], T)


@pytest.mark.parametrize("quote", [
    "FedEx president and CEO Raj Subramaniam will present the results on a call with analysts",
    "Raj Subramaniam, CEO of FedEx, said the company would invest more in its network",
])
def test_will_about_something_else_does_not_mean_not_started(quote):
    kept, _ = evidence(CEO, ("Raj Subramaniam", quote), ("Raj Subramaniam", "FedEx is led by chief executive Raj Subramaniam"))
    ledger = Ledger([CEO])
    for e in kept:
        ledger.add(e)
    assert ledger.judge(CEO, T).value == "Raj Subramaniam"


@pytest.mark.parametrize("quote", [
    "Jane Doe will become chief executive of FedEx next year",
    "Jane Doe will succeed Raj Subramaniam as chief executive of FedEx",
    "Jane Doe has been named to take over as chief executive of FedEx",
])
def test_wording_about_taking_the_job_still_means_not_started(quote):
    kept, _ = evidence(CEO, ("Jane Doe", quote))
    assert kept and kept[0].effective and kept[0].effective > T


def test_a_value_that_says_it_is_not_the_answer_is_dropped():
    slot = Slot(id="ni", question="What was Netflix's net income?", kind="number", subject="Netflix")
    kept, dropped = evidence(slot, ("Q3 2026 free cash flow $2.9B (not net income)", "Netflix free cash flow in Q3 2026 totaled $2.9B vs. $2.7B"))
    assert not kept and dropped[0]["why"] == "the value says it is not the answer"
