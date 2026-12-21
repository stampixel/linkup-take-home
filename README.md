# Linkup Agent

An open-source research agent whose only web tools are Linkup `/search` and `/fetch`, and a benchmark of it against
Exa Agent.

**Result in one paragraph.** On 48 new tasks, Exa Agent scored higher at every effort level: 0.91 against 0.81 at low,
and 0.95 against 0.84 at medium. Our agent cost about half as much per task (a fifth at high effort). Why we lost depends
on effort. At low, answers our search never retrieved were the largest single cause (45% of the lost score). At medium,
94% of the loss was our own harness: the answer was in what we had retrieved.

## Quick start (about 5 minutes)

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), a [Linkup key](https://app.linkup.so) and an Anthropic key.

```bash
git clone https://github.com/stampixel/linkup-take-home && cd linkup-take-home
uv sync
cp .env.example .env        # then fill in LINKUP_API_KEY and ANTHROPIC_API_KEY
uv run linkup-agent run "Who is the current CEO of Datadog and where is it based?" --effort low
```

The first answer takes 10 to 20 seconds and costs about $0.01. With a schema, and with rows to fill in:

```bash
uv run linkup-agent run "Where does Joey Humke work now, and what is his job title?" --schema examples/employer.schema.json
uv run linkup-agent run "Find who holds each role now and since when." --effort medium \
  --schema examples/executives.schema.json --data examples/executives.data.json
```

From Python:

```python
from linkup_agent import run
result = await run("...", effort="medium", output_schema={...}, input={"data": [...]})
result.to_dict()   # output, a source per field, cost, tokens, time, path to the trace
```

| Input | Meaning |
| - | - |
| `query` | The task |
| `effort` | `low`, `medium` or `high`: caps of $0.025, $0.10 and $0.50, up to 2, 4 and 8 rounds, and 3, 10 and 30 searches |
| `output_schema` | JSON Schema for the answer. Each filled field comes back with its source URL, a quote and a confidence label |
| `input.data` | Rows to enrich |

Every run writes a trace: each search, page read and model call, with tokens, dollars and seconds.

## How it works

The agent keeps an **evidence table**: one slot per fact, each piece of evidence with its quote, source and date. The
model plans, searches and reads. Code decides what counts:

1. **Plan** the slots and the first searches.
2. **Search**, often packing several questions into one Linkup query.
3. **Extract** evidence. A quote must appear word for word on the page and must state the value, or it is rejected.
4. **Judge** each slot: official or independent sources, newer evidence against older, people who have left.
5. **Follow up** on what is missing, stale or in conflict, until it is settled or the budget or time runs out.

High effort adds parallel workers and a checker that tries to disprove the answers.

## The benchmark

The rules, including the predicted winner of each group, are in [bench/PROTOCOL.md](bench/PROTOCOL.md). They were
committed before any task was written, and the tasks and sourced answers before any run (see `git log`). There are 48
tasks in six groups of eight. There are 226 answers. The four "there is no answer" ones carry their evidence in the
task notes, and the other 222 have a source URL and quote. None was found with Linkup or Exa. Each run happened once.

### Headline

| Effort | Tasks | Linkup Agent | Exa Agent | Difference (95% interval) | Our cost | Exa's cost | Our median time | Exa's |
| - | - | - | - | - | - | - | - | - |
| Low | 48 | 0.81 | **0.91** | −0.11 (−0.20 to −0.01) | **$0.014** | $0.025 | 15 s | **6 s** |
| Medium | 48 | 0.84 | **0.95** | −0.11 (−0.20 to −0.02) | **$0.055** | $0.100 | 23 s | **19 s** |
| High | 12 | 0.83 | 0.90 | −0.07 (−0.17 to +0.00) | **$0.104** | $0.500 | 44 s | **13 s** |

With no search at all, the model alone scores 0.31. After the runs we corrected ten answers in the key
([Corrections](#corrections-to-the-answer-key)). That widens Exa's lead: 0.98 against 0.84 at low, 0.99 against 0.87 at
medium, and 0.99 against 0.92 at high.

### By group

| Group | We predicted | Low: ours / Exa | Medium: ours / Exa |
| - | - | - | - |
| People who changed jobs | Linkup | 0.86 / **1.00** | 0.97 / 0.95 |
| French and German registers | Linkup | 0.83 / **0.88** | 0.79 / **1.00** |
| Company filings | Exa | 0.88 / 0.88 | 1.00 / 1.00 |
| Lists | Exa | 0.67 / **1.00** | 0.82 / **1.00** |
| Enrichment | Even | 0.74 / **0.99** | 0.83 / **1.00** |
| Traps | Even | 0.88 / 0.75 | 0.62 / 0.75 |

**Our predictions for our own strengths were wrong.** We expected to win on job changes and on European registers.
We did neither, apart from a near-tie on job changes at medium. Our lead on traps at low comes from errors in our own
answer key: on the corrected key that group is 1.00 for both at low, and 0.71 against 1.00 at medium. With eight tasks
per group, only the larger gaps mean much.

### Where Linkup's index trails and where it does not

We sent the same plain query to both search APIs and checked whether the known answer was in the top 10 results.

| | Linkup | Exa |
| - | - | - |
| Answers found | 203 of 214 | **213 of 214** |
| The primary source page itself returned | 51 of 155 | **67 of 155** |
| Median time | 1.9 s | **0.25 s** |
| Price per query | $0.005 | $0.004 |

- **Trails:** complete lists (4 of 8 against 8 of 8), very recent hires (60 of 64 against 64 of 64) and register dates.
  No answer was found by Linkup alone.
- **Level:** filings, enrichment and the trap questions, where both found everything.
- **Speed** is the widest gap, about seven times. This was Linkup `standard` against Exa `lite`, the modes our agent and
  the swap use. Linkup's `fast` mode had a median of 1.2 s in our earlier probes, at the same price; we did not test it here.

This tests the text each API returns, not the size of its index.

### Why we lost fields

For each field where the two agents' marks differ (on the corrected key), one cause. Ours are read from the trace. Exa's are inferred,
because its API does not show what it read.

| Cause | Fields, all efforts | Share of lost score: low | Medium | What it looks like |
| - | - | - | - | - |
| Reasoning | 38 | 34% | **82%** | 18 of these: the answer was in the evidence table and we output nothing |
| Reading | 20 | 21% | 12% | The page had it, but it was not extracted, or its quote failed the word-for-word check |
| Retrieval | 16 | **45%** | 6% | Never in anything we retrieved |

The 74 fields are 55 different ones, some lost at more than one effort level.

As a second check we put **Exa's search inside our agent**. It scored 0.87, against 0.81 with Linkup's search and 0.91
for Exa Agent. So search explains somewhere between a third of the gap (corrected key) and a little over half (frozen key)
at low effort. The interval for the swap includes zero (−0.05 to +0.17), and Exa's search also gave the agent more results
per search (22 against 14).

### The one harness change worth the most

**When the evidence backs a value, output it with a low-confidence label instead of leaving the field blank.** It is the
best change we could measure. We replayed the stored evidence with it, with no new runs
(`uv run python -m bench.replay`):

| Rule | Low | Medium | Medium: correct / wrong / blank |
| - | - | - | - |
| As run | 0.808 | 0.841 | 184 / 12 / 14 |
| Wording fix alone (now in the agent) | 0.814 | 0.857 | 193 / 11 / 6 |
| Never blank when evidence backs a value | 0.820 | 0.865 | 197 / 13 / 0 |
| Both | 0.820 | 0.867 | 198 / 12 / 0 |

Together they close about a quarter of the gap at medium, with no net increase in wrong answers, and about a tenth at low.
The wording fix does more than half of that at medium. These are the tasks that revealed the problem, so expect less on
new ones. The "never blank" rule is not in the shipped agent yet.

**One idea may be worth more, but we have not tested it:** read a list whole from its one official page. We build lists
name by name from snippets, even when that page is open. If that matched Exa's 1.00 on lists, it would add up to 0.06 at
low and 0.03 at medium.

### Did our own ideas earn their place?

Not measurably. We switched off one feature at a time on 24 tasks at medium effort:

| Switched off | Score | Full agent, same tasks | Difference (95% interval) |
| - | - | - | - |
| Stale and conflict checks | 0.87 | 0.89 | −0.02 (−0.13 to +0.06) |
| Official-source preference | 0.88 | 0.89 | −0.01 (−0.11 to +0.06) |
| Many questions per search | 0.91 | 0.89 | +0.02 (−0.02 to +0.06), at 15% more cost |

On the corrected key all three versions score slightly **above** the full agent, and switching off the official-source
preference helps by 0.03 (+0.00 to +0.06). So that rule may be doing harm. This is why we named the best change from the
replay and not from these runs, as the protocol had planned.

High effort did not beat medium either: 0.83 against 0.86 on the same 12 tasks, for about twice the money. Exa Agent's
high effort did not help it much on those tasks either (0.90 at both).

### What Linkup should build next

1. **Return the official list page, and all of it.** On four of our eight lists, Linkup's results held 64% to 83% of the
   items while Exa's held all of them. For three of those four, the current official page was not in Linkup's top 10.
2. **Rank the primary source higher**: the company's own page, the issuer's release, the register.
3. **Cut search time.** At 1.9 s a call against 0.25 s, latency limits how many rounds an agent can afford.
4. **Date every result.** 52% of Linkup's 5,919 results in these runs had no `publishedAt`. Exa is little better (47%), so
   this is a chance to lead: without a date, an agent cannot tell a stale job title from a current one.

### Other measures

The field uses more than accuracy, so here are the common ones. Definitions and sources are in
[research/benchmarks.md](research/benchmarks.md).

| | Low: ours / Exa | Medium: ours / Exa | High: ours / Exa |
| - | - | - | - |
| Cost per score point | **$0.017** / $0.027 | **$0.066** / $0.105 | **$0.125** / $0.556 |
| Correct when it answered (SimpleQA) | 94% / **96%** | 94% / **98%** | 92% / **94%** |
| SimpleQA F-score | 0.87 / **0.96** | 0.91 / **0.98** | 0.90 / **0.94** |
| Net score, correct minus wrong | +76 / **+92** | +82 / **+95** | +81 / **+89** |
| Fields marked "high" that were wrong | 4% / 4% | 4% / **2%** | **4%** / 6% |
| Cited page states the value | **98%** / 82% | 98% / 97% | **100%** / 86% |

Every row except cost leaves out the list tasks, because each list gets one score instead of right or wrong per field.

**Where our agent is the better choice:** cost at every level, and answers you can check. Every filled field has its own
source and quote. Exa cited a whole row, not the field, for 63% of its answers at low, 38% at medium and 32% at high. Our
cited pages state the value more often at low and high effort; at medium the two are level. Pages that could not be opened
are left out for both. We leave a field blank where Exa always answers, but that did not make our confident answers more
reliable than Exa's.

### How much to trust this

- **We wrote the tasks, the answers, the scorer and one of the two agents.** Claude collected the answers, runs our
  agent and judges text answers.
- **The judge:** a second vendor's model, blind to the system and to our verdicts, agreed on 98 of 101 decisions
  (`results/second_judge/`).
- **The spot-check was mostly not done by a person.** The protocol promised one. The project owner ruled on two disputed
  names and handed the rest to Claude, which found 30 of 30 sampled answers right and agreed with 28 of 30 judge decisions
  ([tasks/spot-check.md](tasks/spot-check.md)).
- **Chance:** ten tasks run three times at low. Our score changed on 5 of 10 (mean spread 0.38), Exa's on 3 of 10 (0.13).
- **Linkup's 30 sample tasks,** which we had already studied, at low: Exa 0.94, ours 0.83 (26 gradable tasks), or
  1.00 against 0.84 on the corrected key. They
  exposed two number-reading bugs, which we fixed before the headline runs. The samples were not rerun.
- **The shipped agent is newer than the benchmarked one.** Afterwards we fixed two bugs the runs exposed: "will" in any
  sentence was read as "has not started yet", and a value labelled "not net income" was accepted. The scores belong to
  the git tag `benchmarked-agent`.

### Corrections to the answer key

The headline table uses the key as frozen. These corrections, each with its reason and evidence, are in
`tasks/headline-corrections.jsonl` and `tasks/samples-corrections.jsonl`. They are scored separately
(`bench score --corrected`):

- **ITEN** (3 fields): two French companies fit the name we gave, so either is accepted.
- **Airbus head office** (2): its own page gives Blagnac as the address of its Toulouse headquarters.
- **Cohere's purchase of AISLE** (1): dropped. We had said no price was public, but press estimates exist.
- **Avanade's purchase of Robiquity** (1): "undisclosed" now counts as "no public answer".
- **Short names** (3): VIA for VIA Science, and two chief executives' full first names. The second judge and
  the project owner both say the last two are the same person.
- **Samples** (2): two ambiguous questions dropped.

**Departures from the protocol.** The best harness change comes from the replay, not the feature-off runs. While scoring the
samples, and before any headline run, we changed the scorer so that a task with no gradable answer no longer counts as zero
for either agent. The answers were checked against their sources minutes before the first run, not again after. Runs of both agents overlapped on one machine instead of alternating, so treat the times as
rough. The job-change tasks use PR Newswire only, because the other wires refuse automated
checks. Two people were replaced before any run, one because he was in the practice set. Three filing and trap sources
are syndicated copies of the issuer's release.

## Reproduce it

Scoring from the stored runs needs no search keys. An Anthropic key is needed only for text the judge has not seen.

```bash
uv run bench score --tasks tasks/headline.jsonl               # results/report-headline.md
uv run bench score --tasks tasks/headline.jsonl --corrected   # results/report-headline-corrected.md
uv run bench gold  --tasks tasks/headline.jsonl               # re-check every answer against its source
uv run python -m bench.replay                                 # price the harness changes
uv run python -m bench.readme_numbers                         # the other figures quoted above
uv run pytest -q
```

Running the agents again: `uv run bench run --system linkup --effort low --tasks tasks/headline.jsonl --results my-results`.
Exa runs also need `EXA_API_KEY` and a spend ledger; add `--dry-run` to see the price first. All Exa runs together cost
about $17.

| Folder | What is in it |
| - | - |
| `linkup_agent/` | The agent |
| `bench/` | Protocol, runners, scorer, judge, cause analysis, report |
| `tasks/` | Tasks, sourced answers, subsets, corrections |
| `results/` | Every raw answer and trace, and the reports |
| `research/` | Notes on Exa Agent, Linkup and existing benchmarks |
| `docs/` | Design and plans |
| `sessions/` | The full Claude Code sessions that built this, unedited except that the API key is replaced |

## Known limits

- An object nested inside list items comes back null. A list at the top of the schema is not supported, and a list of
  plain strings is not expanded by searching for more items.
- When a required field cannot be found, the agent returns `null` and lists it under `unfilled`, even if the schema
  forbids null.
- Low effort varies from run to run.

MIT licence.
