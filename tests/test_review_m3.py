"""Regression tests for the milestone 3 review (list building and high effort). Each case asserts the fixed behaviour;
cases 6a, 6b and 9 are deferred minors and are not tested here."""
import asyncio, datetime as dt, json, tempfile
import pytest
from linkup_agent import run
from linkup_agent.ledger import Evidence, Ledger, Slot, same_value, value_in
from linkup_agent.linkup import SearchHit
from linkup_agent.loop import add_row, list_output, _guess_kind
from linkup_agent.steps import ListSpec, to_candidates, to_evidence, _future_change
from linkup_agent.text import quote_in
from tests.fakes import FakeLinkup, FakeModel

T = dt.date(2026, 12, 20)
SCHEMA = {"type": "object", "properties": {"members": {"type": "array", "maxItems": 12, "items": {"type": "object", "properties": {
    "name": {"type": "string"}, "position": {"type": ["string", "null"]}}}}}}
def hits(*names):
    return {"results": [{"type": "text", "name": "ECB board", "url": f"https://news{i}.example/x", "content": f"{n} is a member of the ECB Executive Board.", "publishedAt": "2026-12-01"} for i, n in enumerate(names)]}
def cands(*names):
    return {"candidates": [{"name": n, "result_index": i, "quote": f"{n} is a member of the ECB Executive Board"} for i, n in enumerate(names)]}


class _Bug(AssertionError):
    pass


def show(title, bug):
    if bug:
        raise _Bug(title)


# 1a. Two first-round discovery searches that name the same people: the second marks the list exhausted after round 1.
q1, q2 = "ECB board members", "Run separate web searches for: ECB Executive Board"
more = "Who is on the ECB board?. Find more items not in this list: Christine Lagarde, Philip Lane"
plan = {"slots": [], "searches": [{"query": q1, "depth": "standard", "slot_ids": ["members[]"]}, {"query": q2, "depth": "standard", "slot_ids": ["members[]"]}]}


def test_case_1a():
    model = FakeModel({"plan": [plan], "discover": [cands("Christine Lagarde", "Philip Lane"), cands("Christine Lagarde", "Philip Lane"), cands("Isabel Schnabel")],
                       "extract": [{"evidence": []}] * 6, "follow_up": [{"searches": [], "fetches": []}] * 4, "text": [{"text": "x"}] * 2})
    lk = FakeLinkup({q1: hits("Christine Lagarde", "Philip Lane"), q2: hits("Christine Lagarde", "Philip Lane"), more: hits("Isabel Schnabel")})
    asyncio.run(run("Who is on the ECB board?", effort="medium", output_schema=SCHEMA, linkup=lk, model=model, trace_dir=tempfile.mkdtemp(), today=T))
    show("1a parallel duplicate discovery ends discovery in round 1 (find-more search never sent): " + str([q for _, q in lk.calls]), more not in [q for _, q in lk.calls])


# 1b. First discovery search returns zero hits: the other search's discovery is skipped in the same round.
def test_case_1b():
    model = FakeModel({"plan": [plan], "discover": [cands("Christine Lagarde", "Philip Lane")], "extract": [{"evidence": []}] * 4,
                       "follow_up": [{"searches": [], "fetches": []}] * 4, "text": [{"text": "x"}]})
    lk = FakeLinkup({q2: hits("Christine Lagarde", "Philip Lane")})  # q1 -> no results
    out = asyncio.run(run("Who is on the ECB board?", effort="medium", output_schema=SCHEMA, linkup=lk, model=model, trace_dir=tempfile.mkdtemp(), today=T)).to_dict()
    show(f"1b zero-hit first search kills discovery for the search that had hits: discover calls={[c['step'] for c in model.calls].count('discover')}, rows={out['output']['structured']}",
         [c['step'] for c in model.calls].count('discover') == 0)


# 2. Planner-invented slot for a list-only schema leaks into unfilled/grounding while the list is filled.
def test_case_2():
    plan2 = {"slots": [{"id": "members", "question": "all members", "kind": "list", "subject": "ECB", "official_domains": []}],
             "searches": [{"query": q1, "depth": "standard", "slot_ids": ["members[]"]}]}
    ev_yes = lambda: {"evidence": [{"slot_id": "members[0].__qualifies", "result_index": 0, "value": "yes", "stance": "supports", "quote": "Christine Lagarde is a member of the ECB Executive Board", "effective_date": ""}]}
    model = FakeModel({"plan": [plan2], "discover": [cands("Christine Lagarde"), {"candidates": []}], "extract": [ev_yes(), {"evidence": []}, {"evidence": []}],
                       "follow_up": [{"searches": [], "fetches": []}] * 4, "text": [{"text": "x"}]})
    lk = FakeLinkup({q1: hits("Christine Lagarde")})
    out = asyncio.run(run("Who is on the ECB board?", effort="low", output_schema=SCHEMA, linkup=lk, model=model, trace_dir=tempfile.mkdtemp(), today=T)).to_dict()["output"]
    show(f"2 stray planner slot: structured={out['structured']} unfilled={out['unfilled']} grounding fields={[g['field'] for g in out['grounding']]}", "members" in out["unfilled"])


# 3. __qualifies: an old official "yes" beats a newer "no" (dates never decide for kind 'check').
def test_case_3():
    s = ListSpec("members", "name", {"position": {"type": ["string", "null"]}}, 12); L = Ledger([])
    h = SearchHit("ECB", "https://www.ecb.europa.eu/press/2022", "Vice-President Luis de Guindos said ...", "2022-03-01")
    add_row(L, s, "Luis de Guindos", h, "Vice-President Luis de Guindos said", "current ECB Executive Board members")
    L.add(Evidence("members[0].position", "Vice-President", "supports", "Vice-President Luis de Guindos", h.url, h.name, published=dt.date(2022, 3, 1), official=True))
    L.add(Evidence("members[0].__qualifies", "yes", "supports", "Vice-President Luis de Guindos said", h.url, h.name, published=dt.date(2022, 3, 1), official=True))
    L.add(Evidence("members[0].__qualifies", "no", "supports", "Luis de Guindos left the ECB at the end of May", "https://reuters.example/a", "r", published=dt.date(2026, 6, 2)))
    L.add(Evidence("members[0].__qualifies", "no", "supports", "De Guindos, whose term ended in May, was replaced", "https://ft.example/b", "f", published=dt.date(2026, 6, 3)))
    rows, *_ = list_output(L, s, T, SCHEMA); v = L.judge(next(x for x in L.slots if x.id.endswith("__qualifies")), T)
    show(f"3 former member kept: qualifies={v.value}/{v.confidence}, rows={rows}", bool(rows))


# 4. _future_change over-fires.
def test_case_4():
    G = "Luis de Guindos leaves the ECB on 31 May 2026; his successor Boris Vujčić serves until 31 May 2034."
    show("4a past departure + unrelated future date drops a true 'no' (de Guindos): " + str(_future_change("Luis de Guindos", G, T)), _future_change("Luis de Guindos", G, T))
    B = "Laurence Boone joins on 4 January 2027, when Schnabel leaves."
    show("4b another person's departure within 60 chars drops Boone's true 'no': " + str(_future_change("Laurence Boone", B, T)), _future_change("Laurence Boone", B, T))
    C = "Lagarde told European Council President Antonio Costa that she will step down on 7 February 2027."
    show("4c surname 'Cos' matches inside 'Costa' (no word boundary): " + str(_future_change("Pablo Hernández de Cos", C, T)), _future_change("Pablo Hernández de Cos", C, T))


# 5. Appointed-not-started rows survive: position/term_start are kind 'other', so no future check; a dropped 'no' leaves the row in.
def test_case_5():
    D = "Hernández de Cos becomes President once Lagarde steps down on 7 February 2027."
    hD = SearchHit("ECB", "https://news.example/decos", D, "2026-12-14")
    s5 = ListSpec("members", "name", {"position": {"type": ["string", "null"]}, "term_start": {"type": ["string", "null"]}}, 12); L5 = Ledger([])
    add_row(L5, s5, "Pablo Hernández de Cos", hD, D, "Who are the current members of the ECB Executive Board?")
    sl = {x.id: x for x in L5.slots}
    c = lambda sid, val: {"slot_id": sid, "result_index": 0, "value": val, "stance": "supports", "quote": D, "effective_date": ""}
    kept, dropped = to_evidence([c("members[0].position", "President"), c("members[0].term_start", "2027-02-07"), c("members[0].__qualifies", "no")], [hD], list(sl.values()), T)
    for e in kept: L5.add(e)
    rows5, *_ = list_output(L5, s5, T, {"type": "object", "properties": {"members": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "position": {"type": ["string", "null"]}, "term_start": {"type": ["string", "null"]}}}}}})
    show(f"5 president-designate output as a current member: kinds={_guess_kind('position')},{_guess_kind('term_start')} dropped={[d['why'] for d in dropped]} rows={rows5}", bool(rows5))


# 6. same_value / dedupe edge cases.
def test_case_6():
    s6 = ListSpec("companies", "name", {}, 12); L6 = Ledger([]); h6 = SearchHit("x", "https://x.example", "Cohere and Coherent; Scale AI and Scaleway", None)
    r = [add_row(L6, s6, n, h6, "q", "q") for n in ("Cohere", "Coherent", "Scale AI", "Scaleway")]
    show(f"6c distinct companies merged as duplicates (add_row results {r}): rows={s6.rows}", r[1] is None or r[3] is None)


# 7. value_in loopholes.
def test_case_7():
    show("7a value_in('Python 3.15.3', 'Python 3.15.2 is out') -> " + str(value_in("Python 3.15.3", "Python 3.15.2 is out", "other")), value_in("Python 3.15.3", "Python 3.15.2 is out", "other"))
    k = to_candidates([{"name": "Python 3.15.3", "result_index": 0, "quote": "Python 3.15.2 is out now"}], [SearchHit("Python 3.15.2", "https://python.org/x", "Python 3.15.2 is out now", None)])
    show(f"7b discovery accepts an unnamed version as a row: {k}", bool(k))
    show("7c term_start (kind other) '2026-06-01' 'stated' by a quote that only says 2026: " + str(value_in("2026-06-01", "Vujčić joined the Board in 2026", _guess_kind("term_start"))),
         value_in("2026-06-01", "Vujčić joined the Board in 2026", _guess_kind("term_start")))


# 8. plain(): a quote may span two table rows.
def test_case_8():
    TABLE = "| Name | Position |\n| - | - |\n| [Luis de Guindos](/cv1) | Vice-President |\n| [Boris Vujčić](/cv2) | Executive Board member |"
    show("8 quote across table rows accepted ('Vice-President Boris Vujčić'): " + str(quote_in("Vice-President Boris Vujčić", TABLE)), quote_in("Vice-President Boris Vujčić", TABLE))


# 10. Name-only lists: the blank-row rule needs spec.fields, so unchecked bare names from discovery are always output.
def test_case_10():
    s10 = ListSpec("members", "name", {}, 12); L10 = Ledger([])
    h10 = SearchHit("ECB", "https://news.example/x", "Laurence Boone will join the ECB on 4 January 2027.", "2026-12-14")
    add_row(L10, s10, "Laurence Boone", h10, "Laurence Boone will join the ECB on 4 January 2027", "Who is on the ECB Executive Board now?")
    rows10, *_ = list_output(L10, s10, T, {"type": "object", "properties": {"members": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}}}}}})
    show(f"10 name-only list keeps an unchecked future appointee: {rows10}", bool(rows10))


# 11. Rows that are later disqualified still fill max_items, so discovery stops before the cap of qualifying rows.
def test_case_11():
    h10 = SearchHit("ECB", "https://news.example/x", "ECB board news", "2026-12-14")
    s11 = ListSpec("members", "name", {}, 2); L11 = Ledger([])
    for n in ("Luis de Guindos", "Christine Lagarde"): add_row(L11, s11, n, h10, "q", "q", T)
    L11.add(Evidence("members[0].__qualifies", "no", "supports", "De Guindos left in May", "https://reuters.example/a", "r", published=dt.date(2026, 6, 1)))
    L11.add(Evidence("members[1].__qualifies", "yes", "supports", "Christine Lagarde is President", "https://reuters.example/b", "r", published=dt.date(2026, 6, 1)))
    r11 = add_row(L11, s11, "Philip Lane", h10, "q", "q", T)
    L11.add(Evidence("members[2].__qualifies", "yes", "supports", "Philip Lane is chief economist", "https://reuters.example/c", "r", published=dt.date(2026, 6, 1)))
    rows11, *_ = list_output(L11, s11, T, {"type": "object", "properties": {"members": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}}}}}})
    assert r11 is not None and [r["name"] for r in rows11] == ["Christine Lagarde", "Philip Lane"]


def test_discovery_evidence_is_official_and_dated_and_names_are_not_chased():
    s = ListSpec("members", "name", {"position": {"type": ["string", "null"]}}, 12); L = Ledger([])
    h = SearchHit("Executive Board", "https://www.ecb.europa.eu/ecb/decisions/eb/html/x.en.html", "| [Christine Lagarde](/cv) | President |", "2026-07-07")
    add_row(L, s, "Christine Lagarde", h, "Christine Lagarde | President", "Who is on the ECB Executive Board?", T, official_domains=["ecb.europa.eu"])
    ev = L.evidence["members[0].name"][0]
    assert ev.official and ev.published == dt.date(2026, 7, 7)
    assert "members[0].name" not in {x.id for x in L.open_slots(T, include_single=True)}


def test_bought_searches_hold_their_extraction_cost(tmp_path):
    import dataclasses, pathlib, time
    import linkup_agent.loop as loop
    from linkup_agent.config import HAIKU
    from linkup_agent.steps import MAX_TOKENS, SearchSpec
    from linkup_agent.trace import Trace

    class SlowModel(FakeModel):
        async def ask(self, **kw):
            await asyncio.sleep(0.01)  # let the three reads overlap, as real calls do
            return await super().ask(**kw)

    e = loop._estimate(HAIKU, 10 * loop.TYPICAL_HIT_CHARS, MAX_TOKENS["extract"])
    effort = dataclasses.replace(loop.EFFORTS["low"], cost_cap=3 * 0.005 + e + 0.0005, answer_reserve=0.0, searches=3)
    state = loop._State(effort=effort, deadline=time.monotonic() + 30, trace=Trace(tmp_path, []))
    slot = Slot(id="answer", question="who", kind="other", subject="ECB")
    ledger = Ledger([slot])
    qs = ["q0", "q1", "q2"]
    model = SlowModel({"extract": [{"evidence": []}] * 3})
    asyncio.run(loop._run_actions(state, FakeLinkup({q: hits("Christine Lagarde") for q in qs}), model, HAIKU, "who", ledger,
                                  [SearchSpec(q, "standard", ["answer"]) for q in qs], T))
    events = [json.loads(l) for l in next(pathlib.Path(tmp_path).rglob("trace.jsonl")).read_text().splitlines()]
    bought = sum(e.get("type") == "search" for e in events)
    starved = [e for e in events if e.get("type") == "skipped" and e.get("step") == "extract" and e.get("why") == "budget"]
    assert bought >= 1 and not starved, (bought, starved)


# --- after the fix pass: live ECB runs at low and high, 20 Dec 2026 ---

def test_one_newer_unofficial_no_does_not_beat_official_yes():
    s = ListSpec("members", "name", {}, 12); L = Ledger([])
    h = SearchHit("ECB", "https://www.ecb.europa.eu/ecb/decisions/eb/html/x.en.html", "| [Christine Lagarde](/cv) | President |", "2026-07-07")
    add_row(L, s, "Christine Lagarde", h, "Christine Lagarde | President", "q", T)
    L.add(Evidence("members[0].__qualifies", "yes", "supports", "Christine Lagarde | President", h.url, h.name, published=dt.date(2026, 7, 7), official=True))
    L.add(Evidence("members[0].__qualifies", "yes", "supports", "Lagarde will step down on 7 February 2027", "https://a.example/x", "a", published=dt.date(2026, 10, 30)))
    L.add(Evidence("members[0].__qualifies", "no", "supports", "the day after Christine Lagarde's departure", "https://b.example/y", "b", published=dt.date(2026, 12, 17)))
    v = L.judge(next(x for x in L.slots if x.id.endswith("__qualifies")), T)
    assert v.value == "yes"


def test_departure_written_with_the_leaver_as_object():
    assert _future_change("Christine Lagarde", "Pablo Hernandez de Cos will take up his post at the ECB on 8 February 2027, the day after Christine Lagarde's departure.", T)
    assert _future_change("Christine Lagarde", "Mr Hernández de Cos will succeed the outgoing President, Christine Lagarde, as of 8 February 2027.", T)
    assert not _future_change("Pablo Hernández de Cos", "Pablo Hernández de Cos will succeed Christine Lagarde on 8 February 2027.", T)


def test_role_holder_who_leaves_later_is_current_now():
    slot = Slot(id="name", question="Who is the President of the European Central Bank?", kind="role", subject="European Central Bank")
    q = "Once confirmed, Mr Hernández de Cos is expected to replace Christine Lagarde, when she leaves office on 7 February 2027."
    hit = SearchHit("ECB President Lagarde to leave", "https://news.example/ecb", q, "2026-11-27")
    kept, _ = to_evidence([{"slot_id": "name", "result_index": 0, "value": "Christine Lagarde", "stance": "supports", "quote": q, "effective_date": ""}], [hit], [slot], T)
    assert kept and kept[0].effective is None


def test_pages_without_text_are_not_copies_of_each_other():
    from linkup_agent.ledger import independent_sources
    a = Evidence("x", "no", "supports", "Luis de Guindos left the ECB at the end of May", "https://reuters.example/a", "r", published=dt.date(2026, 6, 2))
    b = Evidence("x", "no", "supports", "De Guindos, whose term ended in May, was replaced", "https://ft.example/b", "f", published=dt.date(2026, 6, 3))
    assert len(independent_sources([a, b])) == 2


WIKI = ("The Executive Board is chaired by Christine Lagarde, with Boris Vujčić as Vice-President.\n"
        "| Name | Country | Role | Start | End |\n| - | - | - | - | - |\n| Lagarde | France | President | 1 November 2019 | 7 February 2027 |\n")


def test_surname_in_a_table_quote_counts_when_the_page_has_the_full_name():
    hit = SearchHit("European Central Bank - Wikipedia", "https://en.wikipedia.org/wiki/ECB", WIKI, None)
    kept = to_candidates([{"name": "Christine Lagarde", "result_index": 0, "quote": "| Lagarde | France | President | 1 November 2019 | 7 February 2027 |"}], [hit])
    assert [k["name"] for k in kept] == ["Christine Lagarde"]
    bare = SearchHit("ECB", "https://x.example", "| Lagarde | France | President | 1 November 2019 | 7 February 2027 |", None)
    assert not to_candidates([{"name": "Christine Lagarde", "result_index": 0, "quote": "| Lagarde | France | President | 1 November 2019 | 7 February 2027 |"}], [bare])


def test_an_empty_list_keeps_discovering_after_a_round_of_rejected_candidates():
    plan1 = {"slots": [], "searches": [{"query": q1, "depth": "standard", "slot_ids": ["members[]"]}]}
    bad = {"candidates": [{"name": "Christine Lagarde", "result_index": 0, "quote": "not in the page at all, invented"}]}
    model = FakeModel({"plan": [plan1], "discover": [bad, cands("Christine Lagarde")], "extract": [{"evidence": []}] * 4,
                       "follow_up": [{"searches": [], "fetches": []}] * 4, "text": [{"text": "x"}] * 2})
    base = "Who is on the ECB board?"
    lk = FakeLinkup({q1: hits("Christine Lagarde"), base: hits("Christine Lagarde")})
    asyncio.run(run(base, effort="medium", output_schema=SCHEMA, linkup=lk, model=model, trace_dir=tempfile.mkdtemp(), today=T))
    assert base in [q for _, q in lk.calls]
