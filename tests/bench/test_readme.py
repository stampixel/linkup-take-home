"""The README's numbers must match the stored results, and its images and links must exist."""

import pathlib
import re

from bench.charts import collect
from bench.readme_charts import charts, LIGHT, pct, sec, two, usd

README = pathlib.Path("README.md").read_text()


def alt(name):
    block = README[README.index(f"{name}-dark.svg"):]
    return re.search(r'alt="([^"]+)"', block).group(1)


def test_table_and_chart_descriptions_match_the_results():
    d = collect()
    k = d["keys"]["frozen"]
    for i, name in enumerate(("Low", "Medium", "High")):
        row = next(line for line in README.splitlines() if line.startswith(f"| {name} |"))
        mean, low, high = k["difference"][i]
        for value in (two(k["linkup"]["score"][i]), two(k["exa"]["score"][i]), f"${d['cost']['linkup'][i]:.3f}", f"${d['cost']['exa'][i]:.3f}",
                      f"−{abs(mean):.2f} (−{abs(low):.2f} to", sec(d["seconds"]["linkup"][i]), sec(d["seconds"]["exa"][i])):
            assert value in row, (name, value, row)
        assert f"{two(k['linkup']['score'][i])} and {two(k['exa']['score'][i])}" in alt("score-and-cost")
        assert f"{usd(d['cost']['linkup'][i])} and {usd(d['cost']['exa'][i])}" in alt("score-and-cost")
        assert f"{pct(k['linkup']['cited'][i])} and {pct(k['exa']['cited'][i])}" in alt("citations-and-time")
        c = d["keys"]["corrected"]
        assert f"({two(c['exa']['score'][i])} to {two(c['linkup']['score'][i])})" in README
    for effort in ("low", "medium"):
        for a, b in zip(k["linkup"]["groups"][effort], k["exa"]["groups"][effort]):
            assert f"{two(a)} and {two(b)}" in alt("task-types")
        for share in d["loss"][effort].values():
            assert pct(share) in alt("why-we-lost")
    for (a, n), (b, m) in zip(d["index"]["linkup"], d["index"]["exa"]):
        assert f"{pct(a / n)} and {pct(b / m)}" in alt("search")
    same, new = d["v2"]["same_48_original_key"], d["v2"]["new_12"]
    for test in (same, new):
        for e in ("low", "medium"):
            assert f"{e} {two(test[e]['v1']['score'])}, {two(test[e]['v2']['score'])} and {two(test[e]['exa']['score'])}" in alt("version-2")
    for e in ("low", "medium"):
        assert f"from {two(same[e]['v1']['groups']['lists'])} to {two(same[e]['v2']['groups']['lists'])}" in README
    assert f"from {two(k['linkup']['score'][0])} to {two(k['swap'])}" in README and f"scores {two(k['no_search'])}" in README


def test_committed_images_are_current_and_every_link_exists():
    for name, svg in charts(collect(), LIGHT).items():
        assert pathlib.Path(f"results/charts/{name}-light.svg").read_text() == svg, f"{name} is stale: run python -m bench.charts"
    for page in ("README.md", "docs/benchmark-details.md"):
        text = pathlib.Path(page).read_text()
        for link in re.findall(r"\]\(([^)#h][^)]*)\)", text) + re.findall(r'(?:src|srcset)="([^"]+)"', text):
            assert (pathlib.Path(page).parent / link).exists(), (page, link)
