"""The charts page must show the same numbers as the reports, and must open with no network."""

import re

from bench.charts import build, collect


def report_rows(path):
    out = {}
    for line in open(path):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) == 15 and c[0] in ("exa", "linkup") and c[1] in ("low", "medium", "high"):
            out[(c[0], c[1])] = c
    return out


def test_chart_numbers_match_both_reports():
    data = collect()
    for key, path in (("frozen", "results/report-headline.md"), ("corrected", "results/report-headline-corrected.md")):
        rows = report_rows(path)
        for i, effort in enumerate(("low", "medium", "high")):
            for system in ("linkup", "exa"):
                r, d = rows[(system, effort)], data["keys"][key][system]
                assert f"{d['score'][i]:.2f}" == r[3], (key, system, effort)
                assert f"{100 * d['wrong'][i]:.0f}%" == r[5] and f"{100 * d['blank'][i]:.0f}%" == r[6]
                assert f"${data['cost'][system][i]:.3f}" == r[10] and f"{data['seconds'][system][i]:.1f}" == r[11]


def test_page_is_self_contained():
    page = build(collect())
    assert not re.search(r"(?:src|href)=[\"']https?://|@import|fetch\(", page)
    assert "Exa Agent" in page and "__DATA__" not in page
