"""The answer checker: every stored answer must be stated by its stored quote, and the quote must be on its page."""

import asyncio

from bench.gold import check_task, draw_subsets

PAGE = ("Acme Corp today announced that Jane Doe has joined as Chief Revenue Officer, effective December 1, 2026. "
        "Total revenue was $35,082 million. | Lagarde | President | 01/11/2019 |")


def run(task, pages):
    async def fetch(url):
        return pages.get(url)
    return asyncio.run(check_task(task, fetch))


def task(gold, sources):
    return {"id": "t", "gold": gold, "sources": sources}


def src(quote, url="https://acme.example/pr"):
    return {"url": url, "quote": quote, "checked": "2026-12-20"}


def test_quote_on_page_with_value_passes():
    out = run(task({"employer": "Acme Corp", "title": "Chief Revenue Officer"},
                   {"employer": src("Acme Corp today announced that Jane Doe has joined as Chief Revenue Officer"),
                    "title": src("Jane Doe has joined as Chief Revenue Officer")}), {"https://acme.example/pr": PAGE})
    assert [r["status"] for r in out] == ["ok", "ok"]


def test_quote_not_on_page_fails():
    out = run(task({"employer": "Acme Corp"}, {"employer": src("Acme Corp hired Jane Doe last week")}), {"https://acme.example/pr": PAGE})
    assert out[0]["status"] == "quote missing"


def test_value_missing_from_quote_fails():
    out = run(task({"title": "Chief Financial Officer"}, {"title": src("Jane Doe has joined as Chief Revenue Officer")}), {"https://acme.example/pr": PAGE})
    assert out[0]["status"] == "value not in quote"


def test_unreachable_page_is_reported_not_passed():
    out = run(task({"employer": "Acme Corp"}, {"employer": src("Acme Corp today announced")}), {})
    assert out[0]["status"] == "unreachable"


def test_missing_source_is_reported_and_null_needs_none():
    out = run(task({"employer": "Acme Corp", "codename": None}, {}), {})
    assert {r["path"]: r["status"] for r in out} == {"employer": "no source", "codename": "ok"}


def test_numbers_match_through_table_scale_and_dates_through_table_format():
    out = run(task({"revenue_usd": 35082000000, "since": "2019-11-01", "start": "2026-12-01"},
                   {"revenue_usd": src("Total revenue was $35,082 million"), "since": src("| Lagarde | President | 01/11/2019 |"),
                    "start": src("effective December 1, 2026")}), {"https://acme.example/pr": PAGE})
    assert [r["status"] for r in out] == ["ok", "ok", "ok"]


def test_any_gold_passes_if_one_option_is_stated():
    out = run(task({"employer": {"any": ["Acme", "Acme Corp"]}}, {"employer": src("Acme Corp today announced that Jane Doe has joined")}), {"https://acme.example/pr": PAGE})
    assert out[0]["status"] == "ok"


def test_list_gold_needs_every_cell_on_the_page():
    rows = [{"name": "Lagarde", "role": "President"}, {"name": "Lane", "role": "Member"}]
    out = run(task({"members": rows}, {"members": src("| Lagarde | President | 01/11/2019 |")}), {"https://acme.example/pr": PAGE})
    assert out[0]["status"].startswith("cell not on page") and "Lane" in out[0]["status"]
    out = run(task({"members": rows[:1]}, {"members": src("| Lagarde | President | 01/11/2019 |")}), {"https://acme.example/pr": PAGE})
    assert out[0]["status"] == "ok"


def test_subsets_are_stratified_and_stable():
    groups = ["people", "registry", "filings", "lists", "enrich", "traps"]
    tasks = [{"id": f"h-{g}-{i:02d}", "group": g} for g in groups for i in range(1, 9)]
    s = draw_subsets(tasks)
    assert (len(s["high"]), len(s["feature_off"]), len(s["repeats"])) == (12, 24, 10)
    for g in groups:
        assert sum(f"-{g}-" in i for i in s["high"]) == 2 and sum(f"-{g}-" in i for i in s["feature_off"]) == 4
    assert s == draw_subsets(list(reversed(tasks)))
    assert set(s["high"]) <= set(s["feature_off"])


def test_gold_command_reports_failures_and_exit_code(tmp_path, capsys, monkeypatch):
    import json
    from bench import cli, gold
    f = tmp_path / "t.jsonl"
    line = {"id": "a", "set": "headline", "group": "traps", "query": "q", "output_schema": {"type": "object", "properties": {"x": {"type": ["string", "null"]}}},
            "gold": {"x": "Acme Corp"}, "sources": {"x": {"url": "https://acme.example/pr", "quote": "Acme Corp today announced", "checked": "2026-12-20"}}}
    f.write_text(json.dumps(line) + "\n")

    class Fake:
        def __init__(self, **kw):
            self.http = self

        async def __call__(self, url):
            return PAGE

        async def aclose(self):
            pass

    monkeypatch.setattr(gold, "GoldFetcher", Fake)
    assert cli.main(["gold", "--tasks", str(f)]) == 0
    assert "1 of 1 answers confirmed" in capsys.readouterr().out
    line["sources"]["x"]["quote"] = "Acme Corp was founded in 1900"
    f.write_text(json.dumps(line) + "\n")
    assert cli.main(["gold", "--tasks", str(f)]) == 1
    assert "quote missing" in capsys.readouterr().out


def test_unreachable_source_with_a_recorded_second_check_is_reported_separately():
    s = src("Total net sales 114,477", url="https://www.sec.gov/Archives/x.htm")
    s["verified_by"] = "SEC XBRL: full year 478,834 minus nine months 364,357"
    out = run(task({"revenue_usd": 114477000000}, {"revenue_usd": s}), {})
    assert out[0]["status"] == "ok (verified another way)"
    out = run(task({"revenue_usd": 114477000000}, {"revenue_usd": src("Total net sales 114,477", url="https://www.sec.gov/Archives/x.htm")}), {})
    assert out[0]["status"] == "unreachable"


def test_sec_data_api_gets_a_declared_client_name_not_a_browser_one():
    from bench.gold import user_agent_for
    assert "Mozilla" not in user_agent_for("https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/NetIncomeLoss.json")
    assert "Mozilla" in user_agent_for("https://www.prnewswire.com/news-releases/x.html")


def test_pdf_sources_are_read_as_text(tmp_path, monkeypatch):
    import httpx
    from bench import gold

    monkeypatch.setattr(gold, "pdf_text", lambda data: "Die Gesellschaft hat ihren Sitz in Taufkirchen, Landkreis München." if data.startswith(b"%PDF") else "")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=b"%PDF-1.7 fake", headers={"content-type": "application/pdf"}))
    fetch = gold.GoldFetcher(cache_dir=tmp_path, http=httpx.AsyncClient(transport=transport))
    text = asyncio.run(fetch("https://x.example/satzung.pdf"))
    assert "Sitz in Taufkirchen" in text


def test_a_script_only_page_with_a_recorded_second_check_is_reported_separately():
    s = src("Airbus SE has its head office in Leiden", url="https://corp.example/contact")
    s["verified_by"] = "opened in a headless browser on 2026-12-20: the stored quote is on the page"
    out = run(task({"city": "Leiden"}, {"city": s}), {"https://corp.example/contact": "Loading... enable JavaScript"})
    assert out[0]["status"] == "ok (verified another way)"
    s2 = dict(s, quote="Airbus SE has its head office in Toulouse")  # the second check never excuses a quote that lacks the value
    out = run(task({"city": "Leiden"}, {"city": s2}), {"https://corp.example/contact": "Loading... enable JavaScript"})
    assert out[0]["status"] == "value not in quote"
