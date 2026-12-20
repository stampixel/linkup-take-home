import datetime as dt
import json
import pathlib

from linkup_agent.text import copy_key, find_date, host, normalize, quote_in

PROBES = pathlib.Path(__file__).resolve().parents[1] / "research" / "probes" / "data"


def hits(file: str, case_id: str) -> list[dict]:
    for line in (PROBES / file).read_text().splitlines():
        row = json.loads(line)
        if row["id"] == case_id:
            return row["response"]["results"]
    raise KeyError(case_id)


def test_normalize_unescapes_and_collapses():
    assert normalize("Joey&#x27;s  CRO\n role") == "joey's cro role"


def test_quote_in_ignores_entities_and_line_breaks():
    content = "Former Stripe CTO Rahul Patil started this week as the AI company&#x27;s new\nchief technical officer"
    assert quote_in("the AI company's new chief technical officer", content)


def test_quote_in_rejects_changed_digit():
    assert not quote_in("revenue of $115.9 billion", "revenue of $115.8 billion for the quarter")


def test_quote_in_rejects_too_short():
    assert not quote_in("CTO", "the CTO of Stripe")


def test_find_date_formats():
    assert find_date("https://x.com/news/2026/12/14/a", "", "") == dt.date(2026, 12, 14)
    assert find_date("", "", "AUSTIN, Texas, Dec. 17, 2026 (GLOBE NEWSWIRE)") == dt.date(2026, 12, 17)
    assert find_date("", "", "published 14 December 2026 by") == dt.date(2026, 12, 14)
    assert find_date("", "", "Updated 2026-10-20T08:00") == dt.date(2026, 10, 20)


def test_find_date_ignores_bare_year():
    assert find_date("", "", "2026 revenue was strong") is None


def test_press_release_copies_share_key():
    results = hits("misses_linkup.jsonl", "humke_company_std")
    by_host = {host(r["url"]): r for r in results}
    a = by_host["markets.businessinsider.com"]
    b = by_host["buffalo.newsnetmedia.com"]
    assert copy_key(a["name"], a["content"]) == copy_key(b["name"], b["content"])


def test_different_articles_differ():
    six = hits("misses_linkup.jsonl", "packed_6_std")
    snowflake = next(r for r in six if "snowflake.com" in r["url"])
    corcept = next(r for r in six if "corcept.com" in r["url"])
    assert copy_key(snowflake["name"], snowflake["content"]) != copy_key(corcept["name"], corcept["content"])


def test_host_strips_www_and_port():
    assert host("https://www.Stripe.com:443/newsroom") == "stripe.com"
