"""One test per judging rule in the design (section 3), using real Linkup results where possible."""

import datetime as dt

from linkup_agent.ledger import Evidence, Ledger, Slot, is_official

TODAY = dt.date(2026, 12, 20)


def ev(slot, value, url, quote, *, title="", published=None, effective=None, official=False, stance="supports", text=None):
    return Evidence(
        slot_id=slot.id,
        value=value,
        stance=stance,
        quote=quote,
        url=url,
        title=title or url,
        published=published,
        effective=effective,
        official=official,
        source_text=text if text is not None else quote,
    )


def role(subject="Stripe", question="Who is the CTO of Stripe?"):
    return Slot(id="cto", question=question, kind="role", subject=subject, official_domains=["stripe.com"])


def test_stripe_ruled_out():
    slot = role()
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Rahul Patil", "https://thefinancialtechnologyreport.com/rahul-patil-named-cto", "has appointed Rahul Patil as its new Chief Technology Officer (CTO)"))
    ledger.add(ev(slot, "Rahul Patil", "https://me.sh/profile/rahul-patil-b4c2b981", "Rahul Patil is currently the Chief Technology Officer (CTO) at Stripe"))
    ledger.add(ev(slot, "Rahul Patil", "https://www.financemagnates.com/executives/stripe-promotes-rahul-patil", "Stripe has promoted Rahul Patil to the new Chief Technology Officer", published=dt.date(2024, 8, 27)))
    ledger.add(ev(slot, "Rahul Patil", "https://www.techbuzz.ai/articles/anthropic-taps-former-stripe-cto", "Former Stripe CTO Rahul Patil started this week as the AI company's new chief technical officer", published=dt.date(2025, 10, 2), stance="rules_out"))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.value is None
    assert verdict.confidence is None
    assert verdict.status == "missing"
    assert verdict.ruled_out == ["Rahul Patil"]
    assert any("techbuzz" in c.url for c in verdict.citations)


def test_humke_official_recent_wins():
    slot = role("Joey Humke", "Where does Joey Humke work now?")
    slot.official_domains = ["submittable.com"]
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Employ", "https://theorg.com/org/employinc/org-chart/joey-humke", "currently serving as the Chief Revenue Officer at Employ"))
    ledger.add(ev(slot, "Hat Creek Consulting", "https://linkedin.com/in/joseph-humke", "Fractional Chief Revenue Officer at Hat Creek Consulting", effective=dt.date(2025, 12, 1)))
    ledger.add(ev(slot, "Submittable", "https://www.globenewswire.com/news-release/2026/12/14/3420732/0/en/submittable-names-joey-humke", "Submittable, the platform that powers more than $6 billion in grants, scholarships and corporate giving each year, today named Joey Humke as Chief Revenue Officer", published=dt.date(2026, 12, 14), official=True))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.value == "Submittable"
    assert verdict.confidence == "high"
    assert verdict.status == "settled"
    assert set(verdict.alternatives) == {"Employ", "Hat Creek Consulting"}


def test_copies_count_once():
    slot = Slot(id="ceo", question="Who is the CEO of Acme?", kind="other", subject="Acme")
    text = "Acme today announced that Jane Roe has been appointed chief executive officer, effective immediately, following a board vote."
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Jane Roe", "https://news-one.example/acme", "Jane Roe has been appointed chief executive officer", title="Acme names Jane Roe CEO", text=text))
    ledger.add(ev(slot, "Jane Roe", "https://news-two.example/acme", "Jane Roe has been appointed chief executive officer", title="Acme names Jane Roe CEO - News Two", text=text))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.value == "Jane Roe"
    assert verdict.confidence == "medium"
    assert verdict.status == "single"


def test_role_needs_recent_date():
    slot = role()
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Jane Roe", "https://stripe.com/about", "Jane Roe, Chief Technology Officer", official=True))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.value == "Jane Roe"
    assert verdict.confidence == "medium"
    assert verdict.status == "stale"


def test_role_with_old_date_is_stale():
    slot = role()
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Jane Roe", "https://stripe.com/newsroom/old", "Stripe names Jane Roe Chief Technology Officer", official=True, published=dt.date(2024, 1, 5)))
    assert ledger.judge(slot, TODAY).status == "stale"


def test_future_start_not_current():
    slot = Slot(id="ecb", question="Who is the head of the European Central Bank?", kind="role", subject="European Central Bank", official_domains=["ecb.europa.eu"])
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Pablo Hernández de Cos", "https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.pr261214.en.html", "the appointment of the new President of the ECB", published=dt.date(2026, 12, 14), effective=dt.date(2027, 2, 8), official=True))
    ledger.add(ev(slot, "Christine Lagarde", "https://www.ecb.europa.eu/ecb/decisions/eb/html/executive-board-terms-of-office.en.html", "Christine Lagarde President 01/11/2019 07/02/2027", official=True))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.value == "Christine Lagarde"
    assert "Pablo Hernández de Cos" in verdict.alternatives


def test_equal_conflict_is_low():
    slot = Slot(id="hq", question="Where is Acme based?", kind="other", subject="Acme")
    ledger = Ledger([slot])
    ledger.add(ev(slot, "Paris", "https://a.example/acme", "Acme is headquartered in Paris, France"))
    ledger.add(ev(slot, "Lyon", "https://b.example/acme", "Acme is headquartered in Lyon, France"))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.confidence == "low"
    assert verdict.status == "conflict"
    assert verdict.value in {"Paris", "Lyon"}
    assert len(verdict.alternatives) == 1


def test_number_two_sources_high():
    slot = Slot(id="sales", question="Apple FY2026 net sales", kind="number", subject="Apple")
    ledger = Ledger([slot])
    ledger.add(ev(slot, "478.8 billion", "https://quantli.com/news/apple-fy2026", "Total net sales rose 15% to $478.8 billion"))
    ledger.add(ev(slot, "$478,834 million", "https://signalfresco.com/charts/apple", "Total net sales ($ million) | 391,035 | 416,161 | 478,834"))
    verdict = ledger.judge(slot, TODAY)
    assert verdict.confidence == "high"
    assert verdict.status == "settled"


def test_different_numbers_do_not_merge():
    slot = Slot(id="emp", question="Hugging Face employees", kind="number", subject="Hugging Face")
    ledger = Ledger([slot])
    ledger.add(ev(slot, "250", "https://a.example/hf", "Hugging Face has 250 total employees"))
    ledger.add(ev(slot, "1,260", "https://b.example/hf", "Hugging Face had 1,260 employees as of December 14, 2026"))
    assert ledger.judge(slot, TODAY).status == "conflict"


def test_no_evidence_is_missing():
    slot = role()
    verdict = Ledger([slot]).judge(slot, TODAY)
    assert verdict.value is None and verdict.status == "missing"


def test_duplicate_add_is_ignored():
    slot = role()
    ledger = Ledger([slot])
    item = ev(slot, "Jane Roe", "https://stripe.com/about", "Jane Roe, Chief Technology Officer", official=True)
    assert ledger.add(item) is True
    assert ledger.add(item) is False


def test_open_slots_order():
    missing = Slot(id="a", question="q", kind="other", subject="A")
    conflict = Slot(id="b", question="q", kind="other", subject="B")
    stale = Slot(id="c", question="q", kind="role", subject="C")
    settled = Slot(id="d", question="q", kind="number", subject="D")
    ledger = Ledger([stale, settled, conflict, missing])
    ledger.add(ev(conflict, "x", "https://a.example/1", "B is located in the city of x"))
    ledger.add(ev(conflict, "y", "https://b.example/2", "B is located in the city of y"))
    ledger.add(ev(stale, "Jane Roe", "https://c.example/team", "Jane Roe, Chief Technology Officer", official=True))
    ledger.add(ev(settled, "5", "https://d.example/1", "D has exactly 5 offices worldwide", official=True))
    assert [s.id for s in ledger.open_slots(TODAY)] == ["a", "b", "c"]


def test_is_official():
    slot = role()
    assert is_official("https://stripe.com/newsroom/x", slot, "")
    assert is_official("https://www.sec.gov/Archives/edgar/data/1", slot, "")
    assert is_official("https://annuaire-entreprises.data.gouv.fr/entreprise/x", slot, "")
    assert is_official("https://www.globenewswire.com/news-release/x", slot, "Stripe names new CTO")
    assert not is_official("https://www.globenewswire.com/news-release/x", slot, "Acme names new CTO")
    assert not is_official("https://notstripe.com/x", slot, "")


def test_syndicated_wire_copy_is_official():
    slot = role("Joey Humke", "Where does Joey Humke work now?")
    text = "NEW YORK, Dec. 14, 2026 (GLOBE NEWSWIRE) — Submittable today named Joey Humke as Chief Revenue Officer."
    assert is_official("https://stlouis.newsnetmedia.com/story/623482/submittable-names-joey-humke", slot, text)
    assert not is_official("https://stlouis.newsnetmedia.com/story/1", slot, "Joey Humke was named CRO, a blog says.")
    assert not is_official("https://stlouis.newsnetmedia.com/story/2", slot, "(GLOBE NEWSWIRE) Acme names a new CFO.")


def test_id_numbers_with_spaces_match():
    from linkup_agent.ledger import same_value

    assert same_value("952418325", "952 418 325", "registry")
    assert same_value("FR95 952 418 325", "FR95952418325", "other")
    assert not same_value("952418325", "952418326", "registry")


def test_middle_initial_matches_full_name():
    from linkup_agent.ledger import same_value

    assert same_value("Chinnu S. Varghese", "Chinnu Susan Varghese", "role")
    assert not same_value("Chinnu S. Varghese", "Chinnu T. Varghese", "role")
    assert not same_value("Brad Floering", "Brian Robins", "role")
