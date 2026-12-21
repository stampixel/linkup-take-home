# Benchmark details

The numbers behind the [README](../README.md): full tables, corrections, and where we departed from our own rules. The rules
themselves are in [bench/PROTOCOL.md](../bench/PROTOCOL.md).

Terms used here:

- Task score: the average share of a task's answers that were right. A list counts as one answer and can be partly right.
- Original key: our answer key as committed before the runs. The headline uses it. Corrected key: the same key with the ten
  fixes listed below.
- 95% interval: the range the true difference probably falls in. If it includes zero, the difference could be chance.

## Scores

| Effort | Tasks | Linkup Agent | Exa Agent | Difference (95% interval) | Our cost | Exa's cost | Our median time | Exa's |
| - | - | - | - | - | - | - | - | - |
| Low | 48 | 0.81 | **0.91** | −0.11 (−0.20 to −0.01) | **$0.014** | $0.025 | 15 s | **6 s** |
| Medium | 48 | 0.84 | **0.95** | −0.11 (−0.20 to −0.02) | **$0.055** | $0.100 | 23 s | **19 s** |
| High | 12 | 0.83 | 0.90 | −0.07 (−0.17 to +0.00) | **$0.104** | $0.500 | 44 s | **13 s** |

With no search at all, the model alone scores 0.31. After the runs we corrected ten answers in the key
([listed below](#corrections-to-the-answer-key)). That widens Exa's lead: 0.98 against 0.84 at low, 0.99 against 0.87 at
medium, and 0.99 against 0.92 at high.

"Matched effort" means the same level name. The levels are not equal in money or time: our agent may take 45, 120 or 300
seconds, and we waited up to 300, 600 or 1,800 for Exa's. Ours stopped at its round or budget limit in 23 of 48 low runs, 24
of 48 medium runs and 5 of 12 high runs.

The filing tasks also ask for the date the quarter ended. That field was left out of the score before the runs, because it only
says which quarter is meant. Counting the 48 tasks' filings, ours had it right in 7 of 8 at low, 7 of 8 at medium and 2 of 2 at
high, and Exa in 7 of 8, 8 of 8 and 2 of 2. Version 2 had 8 and 7 of 8. On the two new filing tasks at medium, version 2 got one wrong.

## By type of task

| Group | We predicted | Low: ours / Exa | Medium: ours / Exa |
| - | - | - | - |
| People who changed jobs | Linkup | 0.86 / **1.00** | 0.97 / 0.95 |
| French and German registers | Linkup | 0.83 / **0.88** | 0.79 / **1.00** |
| Company filings | Exa | 0.88 / 0.88 | 1.00 / 1.00 |
| Lists | Exa | 0.67 / **1.00** | 0.82 / **1.00** |
| Enrichment | Even | 0.74 / **0.99** | 0.83 / **1.00** |
| Traps | Even | 0.88 / 0.75 | 0.62 / 0.75 |

We expected to win on job changes and on European registers.
We did neither, apart from a near-tie on job changes at medium. Our lead on traps at low comes from errors in our own
answer key: on the corrected key that group is 1.00 for both at low, and 0.71 against 1.00 at medium. With eight tasks
per group, only the larger gaps mean much.

## Linkup's search against Exa's

We sent the same plain query to both search APIs and checked whether the known answer was in the top 10 results.

| | Linkup | Exa |
| - | - | - |
| Answers found | 203 of 214 | **213 of 214** |
| The primary source page itself returned | 51 of 155 | **67 of 155** |
| Median time | 1.9 s | **0.25 s** |
| Price per query | $0.005 | $0.004 |

- Trails: complete lists (4 of 8 against 8 of 8), very recent hires (60 of 64 against 64 of 64) and register dates.
  No answer was found by Linkup alone.
- Level: filings, enrichment and the trap questions, where both found everything.
- Speed is the widest gap, about seven times. This was Linkup `standard` against Exa `lite`, the modes our agent and
  the swap use. Linkup's `fast` mode had a median of 1.2 s in our earlier probes, at the same price; we did not test it here.

This tests whether the answer appears in the text each API returns, not the size of its index. A list counts as found when every
name on it appears, whether or not its other details do. Times are medians over the 48 tasks. We saved the addresses returned but
not the text, so the counts can't be re-checked without searching again.

## Why we lost points

For each field where the two agents' marks differ (on the corrected key), one cause. Ours are read from the trace. Exa's are inferred,
because its API does not show what it read. A script applies fixed rules, so these are likely causes, not proven ones. It can
mislabel: the Netflix answer of $3.00 at high effort counts as reasoning, but the real fault was turning "$3" into a number
without "billion".

| Cause | Fields, all efforts | Share of lost score: low | Medium | What it looks like |
| - | - | - | - | - |
| Had it, didn't use it (reasoning) | 38 | 34% | **82%** | 18 of these: the answer was in the evidence table and we output nothing |
| A page had it, we missed it (reading) | 20 | 21% | 12% | The page had it, but it was not extracted, or its quote failed the word-for-word check |
| Search never found it (retrieval) | 16 | **45%** | 6% | Never in anything we retrieved |

The 74 fields are 55 different ones, some lost at more than one effort level. The rules put none down to a crash or to running out of time or money. Exa lost
6 fields, all put down to reasoning: the answer was in its search results or on a page it cited, and it gave another.

As a second check we put Exa's search inside our agent. It scored 0.87, against 0.81 with Linkup's search and 0.91
for Exa Agent. The interval for that change includes zero (−0.05 to +0.17), and Exa's search also gave the agent more results
per search (22 against 14). So this can't say how much of the gap is due to search.

## An estimate from the saved evidence

We made this estimate before building version 2. It turned out wrong about live runs: the best-guess rule below was never used, and
reading whole lists looks like the change that helped.

When the evidence supports a value, give it with a low-confidence label where the agent left a blank. It was the best
change we could measure at the time. We re-scored the saved evidence with this rule, with no new runs
(`uv run python -m bench.replay`):

| Rule | Low | Medium | Medium: correct / wrong / blank |
| - | - | - | - |
| As run | 0.808 | 0.841 | 184 / 12 / 14 |
| Wording fix alone (now in the agent) | 0.814 | 0.857 | 193 / 11 / 6 |
| Never blank when evidence backs a value | 0.820 | 0.865 | 197 / 13 / 0 |
| Both | 0.820 | 0.867 | 198 / 12 / 0 |

Together they close about a quarter of the gap at medium, with no net increase in wrong answers, and about a tenth at low.
The wording fix does more than half of that at medium. These are the tasks that revealed the problem, so expect less on
new ones. Both rules are now in version 2. See [Version 2](#version-2) for how they did in live runs.

One idea looked worth more, and version 2 now does it: read a list whole from its one official page. We build lists
name by name from snippets, even when that page is open. If that matched Exa's 1.00 on lists, it would add up to 0.06 at
low and 0.03 at medium.

## Switching off our own features

Not measurably. We switched off one feature at a time on 24 tasks at medium effort:

| Switched off | Score | Full agent, same tasks | Difference (95% interval) |
| - | - | - | - |
| Stale and conflict checks | 0.87 | 0.89 | −0.02 (−0.13 to +0.06) |
| Official-source preference | 0.88 | 0.89 | −0.01 (−0.11 to +0.06) |
| Many questions per search | 0.91 | 0.89 | +0.02 (−0.02 to +0.06), at 15% more cost |

On the corrected key all three versions score slightly **above** the full agent, and switching off the official-source
preference helps by 0.03 (+0.00 to +0.06). So that rule may be doing harm. Our rules had planned to pick
the best change from these runs. None stood out, so we picked it from the saved evidence.

High effort did not beat medium either: 0.83 against 0.86 on the same 12 tasks, for about twice the money. Exa Agent's
high effort did not help it much on those tasks either (0.90 at both).

## Version 2

The rules are in [bench/PROTOCOL-V2.md](../bench/PROTOCOL-V2.md), written before version 2 was built. Every other section on this page is about version 1. Differences are shown with their 95% interval.

The same 48 tasks, original key:

| Effort | Version 1 | Version 2 | Exa Agent | Version 2 minus version 1 | Version 2 minus Exa |
| - | - | - | - | - | - |
| Low | 0.81 | 0.85 | 0.91 | +0.04 (−0.06 to +0.15) | −0.06 (−0.16 to +0.03) |
| Medium | 0.84 | 0.87 | 0.95 | +0.03 (−0.03 to +0.08) | −0.08 (−0.16 to −0.02) |

The same 48 tasks, corrected key:

| Effort | Version 1 | Version 2 | Exa Agent | Version 2 minus version 1 | Version 2 minus Exa |
| - | - | - | - | - | - |
| Low | 0.84 | 0.88 | 0.98 | +0.04 (−0.05 to +0.14) | −0.10 (−0.18 to −0.02) |
| Medium | 0.87 | 0.92 | 0.99 | +0.05 (+0.02 to +0.09) | −0.07 (−0.14 to −0.01) |

12 new tasks:

| Effort | Version 1 | Version 2 | Exa Agent | Version 2 minus version 1 | Version 2 minus Exa |
| - | - | - | - | - | - |
| Low | 0.93 | 0.92 | 1.00 | −0.01 (−0.12 to +0.06) | −0.08 (−0.18 to −0.01) |
| Medium | 0.99 | 0.96 | 1.00 | −0.03 (−0.12 to +0.02) | −0.04 (−0.12 to +0.00) |

- Version 2 cost about the same as version 1: about $0.014 a task at low and $0.05 at medium.
- What improved on the 48 tasks: lists (0.67 to 0.89 at low, 0.82 to 0.90 at medium) and filling in company rows at medium
  (0.83 to 0.98).
- What got worse: trap questions (0.88 to 0.62 at low, 0.62 to 0.50 at medium, original key). One lost mark was an answer
  that said the deal was terminated. Our rules count any text as wrong where the right answer is "there isn't one".
- On the new tasks, version 2's one wrong scored answer was Intuit's revenue rounded to $4.4 billion ($4.354 billion is right). That
  is just outside our 1% limit, and it cost 0.04 of the medium score.
- The best-guess rule never fired in 120 runs. Version 2 still left 20 fields blank at low and 4 at medium on the 48 tasks, but in
  none of them did it hold evidence the rule was allowed to use.
- The changes shipped together, so we can't say how much each one did.
- We took the new job-change tasks from PR Newswire's newest releases first, not in search order as our rules say.

## Other common measures

The field uses more than accuracy, so here are the common ones. Definitions and sources are in
[research/benchmarks.md](../research/benchmarks.md).

| | Low: ours / Exa | Medium: ours / Exa | High: ours / Exa |
| - | - | - | - |
| Cost per score point | **$0.017** / $0.027 | **$0.066** / $0.105 | **$0.125** / $0.556 |
| Correct when it answered (SimpleQA) | 94% / **96%** | 94% / **98%** | 92% / **94%** |
| SimpleQA F-score | 0.87 / **0.96** | 0.91 / **0.98** | 0.90 / **0.94** |
| Net score, correct minus wrong | +76 / **+92** | +82 / **+95** | +81 / **+89** |
| Fields marked "high" that were wrong | 4% / 4% | 4% / **2%** | **4%** / 6% |
| Cited page backs the answer | **96%** / 77% | **98%** / 95% | **98%** / 82% |
| The same, out of all scored fields | **79%** / 73% | 87% / **91%** | **94%** / 77% |

Every row except cost leaves out the list tasks, because each list gets one score instead of right or wrong per field.

Our agent is cheaper at every level. Every filled field has its own
source and quote. Exa cited a whole row, not the field, for 63% of its answers at low, 38% at medium and 32% at high. Our
cited pages back the answer more often at low and high effort, and slightly more often at medium. Pages that could not be opened
are left out of the first figure for both. The second counts them, and our blanks, against us.

We replaced our first citation check after the final audit. It only asked whether the value appeared on the page, and gave 98%
against 82% at low, 98% against 97% at medium and 100% against 86% at high. It had passed a net income of $3.00 for Netflix because
there was a "3" on the page. The new one asks a model whether the page backs this answer for this company and measure, without
saying which agent answered. The verdicts are in `results/claim_support.json`.

 We leave a field blank where Exa always answers, but our confident
answers were no more reliable than Exa's.

## Checks on the results

- The judge: a second vendor's model, blind to the system and to our verdicts, agreed on 98 of 101 decisions
  (`results/second_judge/`).
- The spot-check was mostly not done by a person. The protocol promised one. The project owner ruled on two disputed
  names and handed the rest to Claude, which found 30 of 30 sampled answers right and agreed with 28 of 30 judge decisions
  ([tasks/spot-check.md](../tasks/spot-check.md)).
- Chance: ten tasks run three times at low. Our score changed on 5 of 10 (mean spread 0.38), Exa's on 3 of 10 (0.13).
- Linkup's 30 sample tasks, which we had already studied, at low: Exa 0.94, ours 0.83 (26 gradable tasks), or
  1.00 against 0.84 on the corrected key. They exposed two number-reading bugs, which we fixed before the 48-task runs. The samples were not rerun.
- Version 2 also has two fixes for bugs the runs exposed: "will" in any
  sentence was read as "has not started yet", and a value labelled "not net income" was accepted. The first benchmark's scores belong
  to the git tag `benchmarked-agent`, and version 2's to `v2-agent`.
- The agent in this repo is newer than both. A final audit by a second vendor's model found bugs, which we reproduced and fixed
  ([tests](../tests/test_final_audit.py)). None of the saved runs had gone over its cost limit or returned output that broke the
  format. We haven't scored the fixed agent. On the eight practice tasks it got nothing wrong: 0.89 and 0.90 at low (0.91
  before), 1.00 and 0.94 at medium (0.94 before), and 0.99 at high.

## Corrections to the answer key

The headline uses the original key. These corrections, each with its reason and evidence, are in
`tasks/headline-corrections.jsonl` and `tasks/samples-corrections.jsonl`. They are scored separately
(`bench score --corrected`):

- ITEN (3 fields): two French companies fit the name we gave, so either is accepted.
- Airbus head office (2): its own page gives Blagnac as the address of its Toulouse headquarters.
- Cohere's purchase of AISLE (1): dropped. We had said no price was public, but press estimates exist.
- Avanade's purchase of Robiquity (1): "undisclosed" now counts as "no public answer".
- Short names (3): VIA for VIA Science, and two chief executives' full first names. The second judge and
  the project owner both say the last two are the same person.
- Samples (2): two ambiguous questions dropped.

## Where we departed from our rules

The best change to the agent comes from re-scoring saved evidence, not from the runs with a feature switched off. While scoring the
samples, and before any headline run, we changed the scorer so that a task with no gradable answer no longer counts as zero
for either agent. The answers were checked against their sources minutes before the first run, not again after.
After the runs we changed two measures, though not the score: median times, which had been approximate, and the citation check. Runs of both agents overlapped on one machine instead of alternating, so treat the times as
rough. The job-change tasks use PR Newswire only, because the other wires refuse automated
checks. Two people were replaced before any run, one because he was in the practice set. Three filing and trap sources
are syndicated copies of the issuer's release.
