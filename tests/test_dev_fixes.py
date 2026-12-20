"""Regression tests from the first benchmark trial on development tasks (20 December 2026)."""

import datetime as dt

from linkup_agent.ledger import Evidence, Ledger, Slot
from linkup_agent.linkup import SearchHit
from linkup_agent.steps import to_evidence

TODAY = dt.date(2026, 12, 20)
ECB = Slot(id="name", question="Who is the President of the European Central Bank?", kind="role", subject="European Central Bank")


def cand(slot_id, i, value, stance, quote):
    return {"slot_id": slot_id, "result_index": i, "value": value, "stance": stance, "quote": quote, "effective_date": ""}


def test_future_wording_marks_appointment_not_started():
    hits = [SearchHit("EU confirms Hernández de Cos as ECB president", "https://www.axios.com/2026/12/16/ecb",
                      "The European Union formally confirmed on Wednesday that Pablo Hernández de Cos will succeed Christine Lagarde as ECB president.", "2026-12-16")]
    kept, _ = to_evidence([cand("name", 0, "Pablo Hernández de Cos", "supports", "The European Union formally confirmed on Wednesday that Pablo Hernández de Cos will succeed Christine Lagarde as ECB president")], hits, [ECB], TODAY)
    assert kept[0].effective and kept[0].effective > TODAY


def test_future_resignation_does_not_rule_out_yet():
    hits = [SearchHit("Lagarde to step down", "https://www.gktoday.in/lagarde", "Christine Lagarde announced on 29 October 2026 that she would resign as President of the European Central Bank on 7 February 2027.", "2026-10-29")]
    kept, _ = to_evidence([cand("name", 0, "Christine Lagarde", "rules_out", "Christine Lagarde announced on 29 October 2026 that she would resign as President of the European Central Bank on 7 February 2027")], hits, [ECB], TODAY)
    assert kept[0].effective == dt.date(2027, 2, 7)
    ledger = Ledger([ECB])
    for e in kept:
        ledger.add(e)
    ledger.add(Evidence("name", "Christine Lagarde", "supports", "Christine Lagarde, President of the ECB", "https://www.ecb.europa.eu/x", "ECB", official=True))
    assert ledger.judge(ECB, TODAY).value == "Christine Lagarde"


def test_subject_check_applies_to_roles_only():
    since = Slot(id="since", question="Since when has Christine Lagarde been ECB President?", kind="date", subject="European Central Bank")
    hits = [SearchHit("Christine Lagarde biography", "https://bio.example/lagarde", "Lagarde took office on November 1, 2019, succeeding Mario Draghi.", None)]
    kept, dropped = to_evidence([cand("since", 0, "2019-11-01", "supports", "Lagarde took office on November 1, 2019, succeeding Mario Draghi")], hits, [since], TODAY)
    assert len(kept) == 1, dropped


def test_subject_acronym_counts_for_roles():
    hits = [SearchHit("Executive Board", "https://www.ecb.europa.eu/ecb/decisions/eb/html/x.en.html", "Christine Lagarde, President, term from 1 November 2019.", None)]
    kept, _ = to_evidence([cand("name", 0, "Christine Lagarde", "supports", "Christine Lagarde, President, term from 1 November 2019")], hits, [ECB], TODAY)
    assert len(kept) == 1


def test_announcement_date_accepts_release_dateline():
    slot = Slot(id="announced", question="When was the Salesforce acquisition of Braze announced?", kind="date", subject="Salesforce")
    text = "SAN FRANCISCO, Oct. 20, 2026 -- Salesforce (NYSE: CRM) today announced it has entered into a definitive agreement to acquire Braze."
    hits = [SearchHit("Salesforce Signs Definitive Agreement to Acquire Braze", "https://www.salesforce.com/news/press-releases/2026/10/20/braze", text, "2026-10-20")]
    kept, dropped = to_evidence([cand("announced", 0, "2026-10-20", "supports", text)], hits, [slot], TODAY)
    assert len(kept) == 1, dropped


def test_newest_date_does_not_decide_historical_facts():
    slot = Slot(id="announced", question="When was the deal announced?", kind="date", subject="Salesforce")
    ledger = Ledger([slot])
    ledger.add(Evidence("announced", "2026-10-20", "supports", "October 20, 2026 Salesforce Signs Definitive Agreement", "https://investor.salesforce.com/n", "IR", published=dt.date(2026, 10, 20), official=True))
    ledger.add(Evidence("announced", "2026-10-19", "supports", "signed an agreement on 19 October 2026", "https://trophy.so/blog/x", "blog", published=dt.date(2026, 12, 10)))
    assert ledger.judge(slot, TODAY).value == "2026-10-20"


def test_appointment_with_any_future_start_is_not_current():
    ledger = Ledger([ECB])
    ledger.add(Evidence("name", "Pablo Hernández de Cos", "supports", "The European Council today appointed Pablo Hernández de Cos as President of the ECB.",
                        "https://www.consilium.europa.eu/x", "Council", published=dt.date(2026, 12, 16), official=True))
    ledger.add(Evidence("name", "Pablo Hernández de Cos", "supports", "He will take office on 8 February 2027.", "https://www.ecb.europa.eu/home", "ECB",
                        effective=dt.date(2027, 2, 8), official=True))
    ledger.add(Evidence("name", "Christine Lagarde", "supports", "Christine Lagarde remains ECB President until her departure", "https://2eu.brussels/x", "2eu",
                        published=dt.date(2026, 10, 29)))
    verdict = ledger.judge(ECB, TODAY)
    assert verdict.value == "Christine Lagarde" and "Pablo Hernández de Cos" in verdict.alternatives


def test_future_date_in_role_quote_marks_future():
    hits = [SearchHit("De Cos to lead ECB", "https://edge.example/ecb", "Pablo Hernández de Cos takes over from Christine Lagarde as European Central Bank President on 8 February 2027.", "2026-12-17")]
    kept, _ = to_evidence([cand("name", 0, "Pablo Hernández de Cos", "supports", "Pablo Hernández de Cos takes over from Christine Lagarde as European Central Bank President on 8 February 2027")], hits, [ECB], TODAY)
    assert kept[0].effective == dt.date(2027, 2, 8)


def test_departure_wording_in_support_keeps_current_holder():
    hits = [SearchHit("Lagarde to step down", "https://www.ecb.europa.eu/press/x", "European Central Bank President Christine Lagarde today informed the Governing Council that she will step down on 7 February 2027.", "2026-10-29")]
    kept, _ = to_evidence([cand("name", 0, "Christine Lagarde", "supports", "European Central Bank President Christine Lagarde today informed the Governing Council that she will step down on 7 February 2027")], hits, [ECB], TODAY)
    assert kept[0].effective is None


def test_future_date_cannot_answer_since_when():
    since = Slot(id="since", question="Since when has the current ECB President been in office?", kind="date", subject="European Central Bank")
    hits = [SearchHit("De Cos term", "https://x.example/ecb", "His term begins on 8 February 2027.", "2026-12-17")]
    kept, dropped = to_evidence([cand("since", 0, "2027-02-08", "supports", "His term begins on 8 February 2027")], hits, [since], TODAY)
    assert kept == [] and dropped[0]["why"] == "future date for a past event"


def test_future_wording_applies_to_the_person_it_is_about():
    q = "Once appointed, Pablo Hernández de Cos will start his term as President on 8 February 2027, immediately after Christine Lagarde's term ends"
    hits = [SearchHit("ECB press release", "https://www.ecb.europa.eu/press/pr/x", q + ".", "2026-12-14")]
    kept, _ = to_evidence([cand("name", 0, "Christine Lagarde", "supports", q), cand("name", 0, "Pablo Hernández de Cos", "supports", q)], hits, [ECB], TODAY)
    assert kept[0].effective is None
    assert kept[1].effective == dt.date(2027, 2, 8)
