"""The example walkthroughs are written from real logs, so they must match them and link to them."""

import json
import pathlib

from bench.walkthrough import EXAMPLES, OUT, render


def test_examples_are_current_and_complete():
    for name, run, *_ in EXAMPLES:
        record = json.loads(pathlib.Path(run + ".json").read_text())
        page = (OUT / f"{name}.md").read_text()
        assert render(record["extra"]["trace"]) in page, f"{name} is stale: run python -m bench.walkthrough"
        assert (OUT / "../.." / record["extra"]["trace"]).exists()
        events = [json.loads(line) for line in (pathlib.Path(record["extra"]["trace"]) / "trace.jsonl").read_text().splitlines()]
        assert page.count(". Search (") == sum(e["type"] == "search" for e in events)
        assert page.count(". Open a page (") == sum(e["type"] == "fetch" for e in events)
        assert f"${record['cost']:.3f} in total" in page
