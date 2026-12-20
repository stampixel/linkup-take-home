# Brief for answer collectors

You are writing benchmark tasks and their known answers for a comparison of two web research agents (Linkup Agent and
Exa Agent). Today is **20 December 2026**. The frozen rules are in `bench/PROTOCOL.md`: read the section for your group
and follow it exactly. This brief covers the format and the standard of evidence.

## Hard rules

1. **Never use Linkup or Exa** to choose tasks or find answers: no tool with "linkup" or "exa" in its name, no code from
   `linkup_agent/`, and do not read `.env`. Use the ordinary web: WebSearch, WebFetch, or `curl` from the shell.
2. **Never guess and never fill in from memory.** Every answer must be read off a primary page you opened in this
   session. If you cannot source a value, drop that candidate and take the next one. A smaller, fully sourced file is
   better than a full one with one doubtful answer.
3. **Primary sources only** for the stored source: the company's or body's own site, an official register, a
   regulator's filing, or the issuer's own press release (a wire copy on Business Wire, PR Newswire or GlobeNewswire
   counts as the issuer's release). Wikipedia and news stories may help you find the primary page but are never the
   stored source.
4. **Do not pick tasks for difficulty or ease.** Follow the selection rule for your group mechanically and record in
   each task's `notes` how it was selected. Where the rule says a random draw, run it:
   `python3 -c "import random; print(random.Random(7).sample(sorted(NAMES), K))"`.
5. Write only your own output file, `tasks/collect/<group>.jsonl`. Do not edit other files. Do not run git.

## File format

One JSON object per line:

```json
{"id": "h-people-01", "set": "headline", "group": "people",
 "query": "...", "output_schema": {...}, "data": [...],
 "gold": {"<path>": <value>}, "sources": {"<path>": {"url": "...", "quote": "...", "checked": "2026-12-20"}},
 "ungraded": [], "index_template": "...", "notes": "..."}
```

- `id`: `h-<group>-01` to `h-<group>-08` (samples: `s-01` to `s-30`, with `"set": "samples", "group": "samples"`).
- `gold` paths: a top-level field is `"field"`; a row field is `"rows[0].field"`; a list answer is the list's path
  with the whole list of row objects as its value.
- A gold value is a string, a number, `null` (meaning "there is no answer"; the schema must allow null there), or
  `{"any": ["A", "B"]}` when two answers are equally right. Dates are `YYYY-MM-DD`. Money is a plain number of units
  (35082000000, not "35.1 billion").
- `sources`: one entry per gold path that has a non-null answer. `quote` is copied character for character from the
  page text and must itself contain the answer (the name, the number as printed, the date as printed). Keep quotes
  to one sentence or one table row. For a list answer, give one source for the whole list: the page that holds it,
  with one row as the quote; every cell of every row must appear on that page.
- `ungraded`: paths that are asked but not scored (use sparingly, and say why in `notes`).
- `index_template` (row tasks only): a plain one-row search question with `{field}` placeholders from `data`, for
  example `"Where does {person}, formerly of {previously_at}, work now and what is their job title?"`.
- Every nullable field in `output_schema` uses `"type": ["string", "null"]` (or `["number", "null"]`).

## Check your own work

Run this until it prints `0 to fix`:

```bash
uv run bench gold --tasks tasks/collect/<group>.jsonl
```

It re-opens every source over plain HTTP and checks that the quote is on the page and states the answer.

- `quote missing`: the quote is not on the page as fetched. Copy it again from the page text.
- `value not in quote`: the quote does not state the answer. Pick the sentence that does.
- `unreachable`: the page refuses plain HTTP or is a PDF. Prefer another primary page that works. If none exists, keep
  the entry and list it in your report under "needs a browser check".

## Your report

When done, reply with: how many tasks you wrote; every candidate you skipped and why (one line each); every entry
that needs a browser check; anything ambiguous that a person should decide. Keep it under 400 words.
