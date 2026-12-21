# Linkup Agent: design

Status: draft for approval, 20 December 2026.
Checked by an independent reviewer; their findings are included.
Evidence behind the choices: [research/findings.md](../../../research/findings.md). Section numbers below (F1 to F9) point there.

## 1. What we are building and why

Linkup's take-home asks for two things within 72 hours:

1. An open-source research agent whose only web tools are Linkup `/search` and `/fetch`, with the same kind of interface as Exa Agent.
2. A fair benchmark of the two, with an honest explanation of where Linkup wins, where it loses, and what to build next.

The reader is Linkup's team. They want a harness they could keep using, results sales can quote, and causes product can fix.

**The bet:** Exa's search is faster and surfaces more official sources (F9), but the clearest Exa Agent mistakes we saw were agent mistakes:
trusting one stale page, and saying "high confidence" when wrong (F8). We compete on checking, sourcing and cost per row.

### What the brief requires

- Agent inputs: `query`, `effort`, optional `outputSchema`, optional `input.data`. Any LLM may be used. Each effort level must really change depth and cost.
- With a schema, return valid JSON with a source URL for every field.
- Every run returns a trace: tool calls, tokens, cost in dollars, and time.
- Both agents run the same tasks at matched effort. Our own tasks are encouraged, and an LLM may score quality.
- Explain disagreements by cause: retrieval, reading, reasoning or harness. Say where each index is stronger, which harness change is worth most, and what to build next.
- Send back, within 72 hours: a GitHub repo shared with Linkup (agent, eval runner, raw results with traces, README that works in 5 minutes), the results and interpretation in the README, and the full unedited coding-agent sessions.

### Goals

- Meet every requirement above.
- At each effort level, cost no more than Exa Agent at list price.
- Beat Exa Agent on three things we can measure: fields whose cited page really supports them, wrong answers marked "high", and people who recently changed jobs.
- Name the cause of every disagreement between the two agents, using traces.

### Non-goals

Contact lookup, premium data providers, follow-up runs, a hosted API, a web page, long-form reports, model training, and Exa's `minimal`, `xhigh`, `auto` and `ultra` levels.
Linkup's `/research` endpoint is out because the brief allows only `/search` and `/fetch`.

### What would make this a failure even if it runs

- Winning by weakening Exa's settings, or by choosing tasks after seeing results.
- Confidence that reflects the model's mood instead of the evidence.
- A headline number with no uncertainty shown.

## 2. Approaches considered

| | Approach | Trade-off |
| - | - | - |
| A | One search-and-read loop, like Exa's Scout | Quick to build. Nothing catches a stale or single-source answer |
| B | Full multi-agent system, like Exa Agent | Strong on long lists. Slow and expensive on simple questions |
| **C** | **One loop built around checked evidence, with parallel workers only when the work is wide** | **More to build. Fits every input in the brief** |

C was recommended, revised after testing both products, and is the version written up here.

## 3. How the agent works

### Interface

Python package and command line. Field names match the brief and Exa's request body, so one task file drives both agents.

```
linkup-agent run "Who is the CTO of Stripe?" --effort low --schema schema.json --data rows.json
```

| Input | Meaning |
| - | - |
| `query` | The research task |
| `effort` | `low`, `medium` (default) or `high` |
| `outputSchema` | Optional JSON Schema for the answer |
| `input.data` | Optional rows to enrich |

The result has `output.text`, `output.structured`, `output.grounding`, `stopReason`, `costDollars`, `seconds` and the path to the trace.

### The evidence ledger

This is the core of the design. The agent does not carry a growing chat history. It keeps a table.

- **Slot:** one thing to find out, such as "Submittable, current CRO". Every leaf field of the schema, for every row, becomes a slot. With no schema, the planner writes its own short list of questions.
- **Evidence:** one value found for a slot, with URL, page title, publication date, the exact quote, and whether the source is official.
  Evidence can also **rule a value out**: "former Stripe CTO Rahul Patil" counts against Patil as the current CTO.

A quote must appear word for word in the text Linkup returned. Code checks this and drops evidence that fails. That is the guard against invented facts, and it makes every answer traceable.

### One run, step by step

1. **Plan.** Turn the task into slots. Tag each one: role, number, date, registry fact, or other.
2. **Search.** Send the first searches.
3. **Extract.** Pull evidence from the results into the ledger.
4. **Judge.** Code groups the values and marks each slot settled, missing, conflicting, stale or single-source.
5. **Follow up.** For unsettled slots, the model picks the next searches or pages from an allowed list. Return to step 3.
6. **Answer.** Code fills the JSON from the ledger. The model writes the text using settled facts only.

The loop ends when every slot is settled, or when the budget, round or time limit is reached. Enough budget is always held back for step 6.

### Search tactics

Most of these were tried live (F9). `deep` searches and the two-part role searches have not been tested yet.

| Situation | Action |
| - | - |
| One simple question | One `fast` search |
| Several rows or questions | One `standard` search covering up to 10 of them, `maxResults` 20 |
| A role, asked by company | One `standard` search with two parts: who holds it, and whether that person has left |
| A role, asked by person | Same idea: where the person works now, and any recent appointment. Then check who holds that job at the company found |
| Company, finance or government fact with no official source yet | A search limited to official domains. Never the only search, in case the domain guess is wrong |
| A page is known to hold the answer | `/fetch` with a schema |
| French company number known | Search Pappers by SIREN |
| High effort, still unsettled | At most two `deep` searches |

### Rules the code applies

- **Copied articles count once.** Pages with the same title or nearly the same text are one source. Press releases usually appear on many sites.
- **Appointed is not started.** If the start date is in the future, the person is not the current holder.
- **A release date is not a start date.** A date field needs a quote that states that event's date.
- **Ruled out beats repeated.** If newer evidence says a person has left, older pages naming them no longer count, however many there are.
- **Missing dates.** If Linkup gives no publication date, read it from the URL or text. If there is still none, treat the age as unknown.

### Confidence

Set by code, using the same three labels as Exa. The first rule that fits wins.

| Label | Rule |
| - | - |
| high | One official source, or two independent sources, support the value, and nothing as recent disagrees. For roles, that evidence must be dated within 12 months |
| medium | One unofficial source. Or an official source or agreement that is undated or too old for "high" |
| low | Sources disagree, and neither date nor officialness settles it. Alternatives are listed |
| `null` | No quote supports any value, or every supported value has been ruled out. The entry lists the pages checked and a short reason, worded as "none found", not "none exists" |

A recent official source beats older pages without losing its "high" label. An undated page never outranks a dated official one.

"Official" means the subject's own site, a regulator, a company registry, a statistics office, or a press release issued by the subject.

### Output rules

- Every filled field gets its own citations, including inside lists. Exa cites whole rows (F8).
- Values copied from `input.data` are marked as input and need no URL.
- If the schema requires a field and no evidence supports it, return `null` and list it under `output.unfilled`. This is what Exa does. We prefer an honest gap to a schema-valid guess.

### Effort levels

Caps are hard, at list price, and include model cost. They equal Exa's prices.

| | low | medium | high |
| - | - | - | - |
| Cost cap | $0.025 | $0.10 | $0.50 |
| Time cap | 45 s | 2 min | 5 min |
| Search rounds | up to 2 | up to 4 | up to 8 |
| Searches / pages read, at most | 3 / 2 | 10 / 8 | 30 / 25 |
| Most that tools can cost | $0.019 | $0.066 | $0.29 |
| Left for the model | $0.006 | $0.034 | $0.21 |
| Parallel workers | no | no | over 5 rows, and for lists |
| Separate checker | no | no | yes |

Low always keeps one of its three searches for follow-up. At every level, follow-up handles missing slots first, then conflicts, then stale roles.

**Workers** split rows or candidates, run steps 2 to 5 on their share, and write to the same ledger.
**The checker** sees only the question, the value and its evidence, and tries to prove the value wrong. It covers up to 10 slots per run: conflicts first, then "high" labels resting on one source.
It may use three many-part searches, counted inside the cap. If it finds a problem, the slot reopens.

**List-building tasks** add slots as they go: each candidate found becomes a row, and each condition becomes a slot to verify. Discovery stops after a round that adds nothing new.
A row that fails a condition is dropped. A row with an unchecked condition is kept, with that field `null`.

### Models

| Step | low | medium | high |
| - | - | - | - |
| Plan and follow-up choices | Claude Haiku 5.5 | Claude Sonnet 5.5 | Claude Sonnet 5.5 |
| Extract, write text | Claude Haiku 5.5 | Claude Haiku 5.5 | Claude Haiku 5.5 |
| Checker | none | none | Claude Sonnet 5.5 |

This is a price decision. Low leaves about half a cent for the model, which Claude Opus 5.5 cannot fit.
Model names live in one config file, and all model replies use structured outputs.

### Traces

Every run writes one JSON Lines file, plus the raw Linkup responses. Each line has the time, step, request, result summary, tokens, cost and duration.
Ledger changes and code decisions are logged too, so "why did it say high?" has an answer. Keys are never written.

## 4. The benchmark

### Tasks

| Set | Size | Use |
| - | - | - |
| Development | 12 | Tuning only, never scored. Includes the examples already studied: Humke, Mills, ESO |
| Linkup's samples | 30 | Reported separately, because we have already looked at them and most end in ties (F9). Sample 6, Hugging Face headcount, is run but not scored: sources disagree too much |
| Our tasks | 48 | The headline result |

Our 48 tasks are eight from each of six groups, chosen to be even-handed. Each prediction is written down before any run.

| Group | Predicted edge |
| - | - |
| People who changed jobs in the last 60 days, asked by person, four people per task | Linkup |
| French and German registry and local facts | Linkup |
| Numbers from company filings | Exa |
| Lists of up to 12, where one authoritative page gives the complete answer | Exa |
| Enriching six rows with two fields each | Even |
| Traps: stale facts, appointed but not started, false premises, unanswerable | Even |

**Ground truth** comes from primary sources found without Linkup or Exa. Claude Code collects it, and each answer stores its URL, quote and date checked. You spot-check 30 values. All are rechecked on the day of the runs.
Claude then plays three parts: collecting answers, running our agent, and judging. The README will say so.
Tasks and answers are committed to git before the first scored run. Later corrections are logged in the README, not silently changed.

### Systems compared

| System | Our 48 tasks | Samples | Question it answers |
| - | - | - | - |
| Linkup Agent | low, medium; 12 at high | low | The headline |
| Exa Agent | low, medium; same 12 at high | low | The headline |
| Same queries sent to both search APIs | every task | every task | Which index holds the answer? |
| Our agent with Exa's search swapped in | low | | A system check: how much of a loss the agent around the index explains |
| The model with no search | once | | How much is memory? |
| Our agent with one feature off, three versions | 24 tasks at medium | | Which harness change is worth most? |

- The 12 high-effort tasks are two from each group, and the 24 feature-off tasks are four from each. Both are picked at random before any run.
- The three features switched off in turn: stale and conflict checks, the official-domain search, and many-rows-per-search.
- The swap changes search only, and page reading stays on Linkup. Exa runs its `lite` type with highlights on, which scored the same as `auto` in the independent index (82, F2).
- Exa search has no many-part queries, so in the swap each part becomes its own Exa search. They count as one search against our limits, and the swap has no cost cap. That keeps Exa from being handicapped.
- The swap still differs in more than the index: query count, snippet style and page access. So it is reported as a system check.
  The index question is answered by the same-query test: each task's plain query goes to both search APIs with the same
  result limit, and we score whether the known answer appears in the results.
- The swap and same-query code live in the benchmark folder, not in the agent.
- Exa Agent runs through its direct API, not the Claude connector, so that we get real timings and whatever trace it offers.
- Ten tasks run three times at low on both agents, to show how much results move by chance. This matters: in live testing
  the same Stripe question gave four different answers in six runs of our agent, because search results and model choices vary.
- No reruns to improve a score. One retry is allowed for a network error. A failed run scores zero.

### Measures

| Measure | How |
| - | - |
| **Task score (headline)** | The share of a task's fields that are right. For lists, precision and recall over cells, combined (F1). Every task counts equally, however many fields it has |
| Correct, wrong, unanswered | The same results counted per field |
| Citation support | Open each cited page and check that it states the value. Unreachable pages are reported separately |
| Citation granularity | Reported separately from support: one citation per field (ours) versus per row (Exa) is a feature difference, not an accuracy one |
| Trustworthy confidence | Share of "high" answers that are wrong, shown next to the share of fields marked "high" |
| Cost | List price for both, although our Linkup credits are free |
| Time | Full run, median and 95th percentile, same machine, alternating order |

**How fields are marked.** Code compares numbers, dates and IDs. A model judges names and text against the known answer, without seeing which agent wrote it.
Where the true answer is "there isn't one", a deliberate `null` is correct and any value is wrong. Anywhere else, `null` counts
as unanswered. A crash or timeout with no answer is never correct. Fields copied from `input.data` are not scored.

**Frozen before any task is written:** how tasks are chosen for each group (including the cut-off date for "recent" job
changes), what is excluded, how rows are matched, number tolerances, and how unanswered fields count. These rules are
committed first, so the task set cannot be shaped to suit our agent. Ambiguous answers are settled by you and a second
model from another vendor, and the README lists each one.

Low and medium are reported side by side, and neither is picked as the winner afterwards. High is a smaller, separate table.

Differences are paired by task with 95% confidence intervals. With 48 tasks, only large gaps will be clear, and the README will say so. The job-change result covers 32 people in eight tasks, so it is a strong hint at best. You check 30 judge decisions by hand, and the agreement rate is published.

### Explaining disagreements

Every field where the agents differ gets one cause:

| Cause | Test |
| - | - |
| Retrieval | The right value never appeared in any result |
| Reading | It was in the results but never reached the ledger |
| Reasoning | It was in the ledger but another value was chosen |
| Harness | A budget, time limit, merge or formatting problem |
| Task | Our answer or question was ambiguous |

For our agent, code assigns this from the trace. Exa's trace may show less, so its causes are labelled **observed** or **inferred**. To infer, we run the question through Exa's search: if the answer is there, the loss happened after retrieval.

### Budget

Exa credits, at list price:

| Item | Cost |
| - | - |
| Already spent in testing | $0.36 |
| Development tasks, once at low and once at medium | $1.50 |
| Samples at low | $0.75 |
| Our tasks at low | $1.20 |
| Our tasks at medium | $4.80 |
| 12 tasks at high | $6.00 |
| Swapped-in search and cause checks, about 420 calls at $0.004 | $1.70 |
| Repeat runs, 10 tasks twice more | $0.50 |
| **Total** | **$16.81** |

This needs the full $20: $10 at signup plus $10 for finishing Exa's onboarding. The runner stops at $19.
With only $10, we skip high effort and the development runs at medium, which brings the total to $9.61.
If credits run short, we ask Linkup for more, as they offered, rather than open extra Exa accounts.

Claude costs are capped at $15. Scored runs use at most about $7.50 of that. The rest covers development, judging, citation checks and the no-search baseline.
Linkup use could reach about $15 at list price. The brief promises unlimited Linkup credits, so confirm they are on the account.

## 5. What we hand over

```
linkup_agent/   the agent
bench/          tasks, answers, runners, scoring, report
results/        raw answers and traces for every run
research/       findings and early probes
sessions/       full coding-agent sessions
docs/           this design
README.md       quick start, results table, interpretation
```

- The quick start needs a Linkup key and a Claude key, and gets to a first answer in under five minutes. Results can be recomputed from stored files with no keys.
- The README covers results by group, why we win, why we lose, where each index is stronger, the most valuable harness change, what Linkup should build next, and the choices that could favour us.
- The code has an MIT licence. The GitHub repo was private at first, because results contain page text from other sites. It was made public before submission, and personal email addresses in the saved pages were removed. The agent folder can be made public on its own later.
- Before pushing: rotate the Linkup key, since it appears in the session file. Sessions are added unedited, so read them first.

## 6. Testing

- The ledger rules, confidence labels, copy detection, number and date comparison, and budget caps are plain code with unit tests.
- Recorded Linkup responses, including the ones in `research/probes/`, drive full runs without keys.
- Every known answer is run through the scorer first and must score as correct.

## 7. Order of work, and what gets cut

1. Agent at low effort, with ledger and trace
2. Benchmark runner and scoring, tried on the development tasks and both agents
3. Medium effort, then the 48 tasks and their answers, spot-checked by you
4. High effort and list building: workers and checker
5. All scored runs, only once every effort level and list building work through the public interface
6. Disagreement analysis and README

If time runs short, cut in this order: feature-off versions, the checker, then high effort down to six tasks.
Never cut: traces, repeat runs, all three effort levels (the brief requires them), the Exa comparison, the same-query
index test, and the written interpretation.

## 8. Risks

| Risk | Response |
| - | - |
| Linkup is clearly weaker on hard questions | The swap shows it plainly. That is a finding they asked for |
| Half a cent of model time is too little at low | Haiku reads about 35,000 tokens for that. Measure on the development tasks first. If needed, drop to two searches: one first, one follow-up |
| Exa's API shows little of its trace | Label causes as inferred, as above |
| Many-rows searches miss some rows | Missing rows are first in line for follow-up |
| Answers change between writing and running | Recheck on run day |

## 9. Left to the builder

Prompt wording, how similar two pages must be to count as copies, file formats inside `results/`, libraries beyond the Anthropic SDK, and how tasks are split between workers.
