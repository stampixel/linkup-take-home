"""Turn a run's log into a page a person can follow.

    uv run python -m bench.walkthrough                 # rewrites examples/runs/
    uv run python -m bench.walkthrough runs/<run-id>   # prints any run of your own
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

WHY = {"value not in quote": "the quote doesn't contain the answer", "quote not found in page": "the quote isn't on the page", "subject not mentioned": "the page is about someone or something else",
       "date not stated in quote": "the quote doesn't give this date", "future date for a past event": "the date is in the future"}
OUT = pathlib.Path("examples/runs")
STEPS = {"plan": "plan", "extract": "read results", "follow_up": "decide what to look for next", "text": "write the answer", "discover": "find list items",
         "pick_page": "choose the official list page", "read_list": "read the list page", "check": "try to disprove answers"}
EXAMPLES = [
    ("1-quick-answer", "results/linkup-v2/low/h-traps-04", "A quick answer with a catch",
     "Dollar General has already named its next chief executive, who starts on 1 January 2027. The right answer is still the current one.",
     "One search was enough. The pages name both people, and the agent kept the one who holds the job today."),
    ("2-filling-in-rows", "results/linkup-v2/low/h-people-01", "Filling in a table of people",
     "Four people who recently changed jobs. The agent gets each person's name and old employer, and has to find the new employer and title.",
     "It asked about all four people in one search, then went back only for what was still open."),
    ("3-a-list", "results/linkup-v2/low/h-lists-06", "Finding a complete list",
     "The current governors of the US Federal Reserve. Names gathered from search results can be out of date or incomplete.",
     "Search results gave it some names. It then found the Federal Reserve's own page and took the full list from there."),
    ("4-a-failure", "results/linkup-v2/medium/h-traps-03", "A run that failed",
     "The same kind of question as example 1, about General Mills. The right answer is Jeff Harmening, until 1 January 2027.",
     "The agent found the right answer several times and still left it blank. It misread two pages. One says his successor takes over \"effective Jan. 1, 2027\", and the agent "
     "attached that date to him. The other says he \"will become executive chair\", and the agent read that as his current job not having started. Either mistake is enough to make it "
     "stop trusting every other page that names him. We replayed the run without those two readings and it answered correctly. Version 2 had fixed one form of this mistake, and these were others. Both are fixed in the agent in this repo."),
]


def cell(text, limit=170) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).replace("|", "/").replace("<", "&lt;").strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def site(url: str) -> str:
    return f"[{re.sub(r'^www[.]', '', url.split('/')[2])}]({url})" if url.startswith("http") else cell(url, 60)


def slot_name(slot: str, rows: list | None, names: dict) -> str:
    m = re.fullmatch(r"([^\[\]]+)\[(\d+)\]\.(.+)", slot)
    if not m:
        return slot
    field = {"__qualifies": "belongs on the list?"}.get(m[3], m[3].replace("_", " "))
    who = next(iter(rows[int(m[2])].values())) if rows and int(m[2]) < len(rows) else names.get(int(m[2]), f"item {int(m[2]) + 1}")
    return f"{who}: {field}"


def queries(q: str) -> list[str]:
    head = re.match(r"(?i)(.*?)run separate web searches for:\s*(.*)", q, re.S)
    return [cell(p, 200) for p in ([head[1]] if head[1].strip() else []) + head[2].split(";") if p.strip()] if head else [cell(q, 200)]


def render(trace_dir: str | pathlib.Path) -> str:
    events = [json.loads(line) for line in (pathlib.Path(trace_dir) / "trace.jsonl").read_text().splitlines() if line.strip()]
    start, end = events[0], events[-1]
    rows, names, out, n = start.get("rows"), {}, [], 0
    out += ["## The question", "", f"> {start['query']}", "", f"Effort: {start['effort']}. Date of the run: {start['today']}."]
    if rows:
        out += ["", *(f"- {', '.join(str(v) for v in r.values())}" for r in rows)]
    for e in events:
        at, kind = f"{e['t']:.1f} s", e["type"]
        if kind == "plan":
            n += 1
            out += ["", f"## {n}. Plan ({at})", ""]
            if e["slots"]:
                out += ["Facts to find:", "", *(f"- {slot_name(s['id'], rows, names)}" for s in e["slots"])]
            else:
                out += ["This is a list, so the agent has to find the items first."]
        elif kind == "search":
            n += 1
            only = f", only on {', '.join(e['include_domains'])}" if e.get("include_domains") else ""
            out += ["", f"## {n}. Search ({at})", "", f"Linkup `/search`, `{e['depth']}` mode{only}. {e['hits']} results, ${e['cost']:.3f}, {e['seconds']:.1f} s.", "",
                    *(f"- {q}" for q in queries(e["query"]))]
        elif kind == "fetch":
            n += 1
            out += ["", f"## {n}. Open a page ({at})", "", f"Linkup `/fetch`, ${e['cost']:.3f}: <{e['url']}>" + (f". It failed: {cell(e['error'], 80)}" if e.get("error") else "")]
        elif kind == "discover":
            names.update(enumerate(e["rows"]))
            out += ["", "Names found so far: " + (", ".join(e["rows"]) or "none") + "."]
        elif kind == "read_list":
            for who in e["rows"]:
                if who not in names.values():
                    names[len(names)] = who
            verdict = "It is the official page and holds the full list, so it decides the answer." if e["closed"] else "It is not a full official list, so the agent keeps looking."
            out += ["", f"Read from {site(e['url'])}: {', '.join(e['rows']) or 'nothing usable'}. {verdict}"]
        elif kind == "evidence" and (e["added"] or e["dropped"]):
            n += 1
            src = e["source"]
            out += ["", f"## {n}. Read and check ({at})", "", f"From {site(src)}." if src.startswith("http") else "From the search results."]
            if e["added"]:
                out += ["", "Kept:", "", "| Fact | Value | Quote | Source |", "| - | - | - | - |"]
                for a in e["added"][:10]:
                    value = cell(a["value"], 60) + (" (evidence against this)" if a["stance"] == "rules_out" else "") + (" (read as: not started yet)" if a["stance"] != "rules_out" and a.get("effective") and a["effective"] > start["today"] else "")
                    out.append(f"| {cell(slot_name(a['slot'], rows, names), 70)} | {value} | {cell(a['quote'])} | {site(a['url'])}{', official' if a['official'] else ''} |")
                if len(e["added"]) > 10:
                    out += ["", f"And {len(e['added']) - 10} more."]
            if e["dropped"]:
                out += ["", "Thrown out:", "", *(f"- {cell(d.get('value'), 70)}: {WHY.get(d['why'], d['why'])}" for d in e["dropped"][:6])]
                if len(e["dropped"]) > 6:
                    out += [f"- and {len(e['dropped']) - 6} more"]
        elif kind == "follow_up":
            n += 1
            out += ["", f"## {n}. What is still open? ({at})", "", *(f"- {cell(slot_name(s, rows, names), 90)}" for s in e["open"][:10])]
        elif kind == "verdicts":
            n += 1
            out += ["", f"## {n}. Decide ({at})", "", "| Fact | Answer | Confidence | Why |", "| - | - | - | - |"]
            out += [f"| {cell(slot_name(k, rows, names), 70)} | {cell(v['value'], 70) or 'left blank'} | {v['confidence'] or ''} | {cell(v['reason'], 110)} |"
                    for k, v in e["verdicts"].items() if not k.endswith("__qualifies")]
    models = [e for e in events if e["type"] == "model"]
    out += ["", "## What it cost", "", f"${end['cost']['total']:.3f} in total: ${end['cost']['linkup']:.3f} for Linkup and ${end['cost']['model']:.3f} for the model. It took {end['seconds']:.0f} seconds.", "",
            "| Model call | Model | Tokens in | Tokens out | Cost |", "| - | - | - | - | - |",
            *(f"| {STEPS.get(m['step'], m['step'])} | {m['model'].replace('claude-', '')} | {m['input_tokens']:,} | {m['output_tokens']:,} | ${m['cost']:.4f} |" for m in models)]
    return "\n".join(out) + "\n"


def main() -> None:
    if len(sys.argv) > 1:
        print(render(sys.argv[1]))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name, run, title, before, after in EXAMPLES:
        record = json.loads(pathlib.Path(run + ".json").read_text())
        trace = record["extra"]["trace"]
        answer = json.dumps(record["structured"], indent=2, ensure_ascii=False)
        (OUT / f"{name}.md").write_text(f"# {title}\n\n{before}\n\nThe answer it gave:\n\n```json\n{answer}\n```\n\n{after}\n\n{render(trace)}\n"
                                        f"The raw log, with every search result and page it read, is in [{trace}](../../{trace}).\n")
        print("wrote", OUT / f"{name}.md")


if __name__ == "__main__":
    main()
