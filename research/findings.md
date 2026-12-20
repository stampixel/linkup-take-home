# Research findings: Exa Agent, open-source options, Linkup levers

Collected 20 December 2026. "Documented" means a vendor says so. "Observed" means I ran or read it myself.
Section 8 has live Exa Agent runs. Section 9 has live Linkup searches. Section 4 was written before section 9; where they differ, trust section 9.

## 1. How Exa Agent works

| Piece | What is known | Source |
| - | - | - |
| Interface | Async runs: `query`, `effort`, `outputSchema`, `input.data`, `input.exclusion`, `previousRunId`, `budget` | [quickstart](https://exa.ai/docs/agent/quickstart.md) |
| Discovery vs proof | A coordinator generates candidates, independent sub-agents verify each one against the criteria, a last step assembles sourced results. Exa calls this split its biggest quality gain | [Render talk write-up, Aug 2026](https://render.com/blog/search-for-agents-splits-discovery-from-proof) |
| Model mix | Expensive model for discovery, cheap model for yes/no checks ("model fusion") | same, and [launch post](https://exa.ai/blog/exa-agent) |
| Reading | Works from query-specific highlights first, fetches the full page only when those fall short | [LangChain case study, June 2025](https://www.langchain.com/blog/exa) (older product) |
| Output | Field-level citations with low/medium/high confidence. A field can be `null` when evidence is missing | [best practices](https://exa.ai/docs/agent/best-practices.md) |

Fixed prices per run: minimal $0.012, low $0.025, medium $0.10, high $0.50, xhigh $1.00.
Metered modes bill $0.10 per compute unit plus $0.005 per search.
Exa's plain search API costs $0.004 per call for `lite` and $0.007 for `auto` ([pricing](https://exa.ai/docs/admin/pricing.md)). In the index in section 2, `lite` scores 82, the same as `auto`.

**Open question:** the OpenAPI spec lists only five lifecycle events (created, started, completed, failed, cancelled), while the
docs also mention search traces, `callId` and `agent_run.source.added`. How much of Exa's trace we can see decides how well we can
attribute its failures. Through the Claude connector we get none of it (section 8). The raw API still needs checking with a key.

**Credits:** $10 at signup, $10 more for finishing onboarding, balance resets to $10 on the first of each month ([pricing](https://exa.ai/docs/admin/pricing.md)).

## 2. Independent comparison of the two indexes

[Artificial Analysis Search Index](https://artificialanalysis.ai/agents/search-api): same model (GPT-5.6 Luna), same loop, only the search API changes.

| | Linkup standard | Exa auto |
| - | - | - |
| Index score | 68 | 82 |
| DeepSearchQA F1 | 69 | 89 |
| BrowseComp accuracy | 71 | 85 |
| AA-Omniscience accuracy | 65 | 73 |
| Searches per task | 12.2 | 5.9 |
| Model tokens per task | 401k | 109k |
| Time per task | 37 s | 19 s |
| Model + search cost per task | $0.081 | $0.049 |
| Measured on | 17 Sep 2026 | 10 Dec 2026 |

Linkup's rows are hidden by default; the figures come from the page's embedded data.
They predate Linkup's [dynamic snippets](https://docs.linkup.so/pages/changelog/dynamic-snippets.md) (week of 16 November), which Linkup says halve snippet size
and improve accuracy. The gap may have narrowed. Nobody has published a re-run that I found.

## 3. Where Linkup claims wins (its own benchmarks)

| Claim | Linkup | Exa | Caution |
| - | - | - | - |
| Recent job changes, n≈50 ([repo](https://github.com/LinkupPlatform/Search-Benchmarks-on-GTM-Usecases)) | 74% | 14% | Small sample |
| Correct person from a LinkedIn URL, n=500 | 94% | 56% | Linkup has a LinkedIn tool |
| Total funding within 25%, n=93 | 83% | 72% | |
| FinSearchComp T2, n=119 ([repo](https://github.com/LinkupPlatform/linkup-finance-benchmark)) | 82.4% | 42.0% | Linkup's /research endpoint, which this task rules out |
| Places, 112 queries ([repo](https://github.com/LinkupPlatform/general-consumer-and-places-benchmark)) | 8.32 | 4.99 | Exa ran on its older `fast` type with raw page text capped at 1,500 characters and highlights off |

## 4. Linkup levers (documented, untested)

- `flash`, `fast` and `standard` all cost $0.005. `standard` can run several sub-searches in one call, so packing distinct facets into one query should buy more retrieval per dollar.
- `/search` reaches LinkedIn profiles and posts, and Pappers (French company registry) when the query says a number is a SIREN. Yahoo Finance and Google Maps are excluded from `standard`.
- `publishedAt` on results plus `fromDate`/`toDate` allow an explicit staleness check.
- `/fetch` with a `schema` returns typed fields from one page for $0.002, and omits fields it cannot ground.
- `maxTokensPerSnippet` caps reading cost. Rate limit is 10 requests per second.
- `deep` costs $0.05 per search, so it only fits high effort.

Sources: [linkup-for-agents](https://github.com/LinkupPlatform/linkup-for-agents), [pricing](https://docs.linkup.so/pages/documentation/development/pricing), [fetch](https://docs.linkup.so/pages/documentation/endpoints/fetch/overview).

## 5. Open-source options

| Project | Licence | Fit |
| - | - | - |
| [Scout](https://github.com/exa-labs/benchmarks/blob/master/harness/scout.py) (Exa) | MIT | Best reference. 635-line loop with budgets, forced final answer, cost accounting and full transcript. No fetch tool in the preset I read, no schema, no sub-agents |
| [Stirrup](https://github.com/ArtificialAnalysis/Stirrup) (Artificial Analysis) | MIT | Runs the index in section 2. Search + fetch + finish tool |
| [deepagents](https://github.com/langchain-ai/deepagents) (LangChain) | MIT | Has sub-agents and a research example. Heavier, report-shaped |
| [open_deep_research](https://github.com/langchain-ai/open_deep_research) (LangChain) | MIT | Archived |
| [node-DeepResearch](https://github.com/jina-ai/node-DeepResearch) (Jina) | Apache-2.0 | Good ideas for short answers. TypeScript |
| [MiroFlow](https://github.com/MiroMindAI/MiroFlow) | Apache-2.0 | Strong on benchmarks, built around its own tool stack |
| [GPT Researcher](https://github.com/assafelovic/gpt-researcher), [DeerFlow](https://github.com/bytedance/deer-flow), [STORM](https://github.com/stanford-oval/storm) | Apache-2.0 / MIT / MIT | Long reports or general agents, wrong output shape |
| [Tongyi DeepResearch](https://github.com/Alibaba-NLP/DeepResearch), [DR Tulu](https://github.com/rlresearch/dr-tulu) | Apache-2.0 | Trained models. Need GPUs or hosting |

## 6. What a fair, useful benchmark needs

- **The 30 samples are too easy.** Observed: for 16 of them I sent one query to Exa's free search. 14 had an answer in the top five results, each in under 0.6 s. The other two were an unanswerable one and the Stripe question below.
- **"Who is the CTO of Stripe?" is a stale-answer trap.** The top results name Rahul Patil (August 2024). He [joined Anthropic in October 2025](https://www.anthropic.com/news/rahul-patil-joins-anthropic), and two third-party pages from autumn 2026 say no successor is named. Confirm by hand before using it as a gold answer.
  **Update after live runs:** this is a trap for plain search only. Exa Agent got it right at minimal, low and medium effort.
- **Public sets leak.** [Exa's ATLAS post](https://exa.ai/blog/atlas-benchmark) estimates 48% of BrowseComp, 59% of WideSearch and 61% of DeepSearchQA tasks are memorised by frontier models. Include a no-search baseline.
- **ATLAS** (Exa, 547 list-building tasks, gated) is graded by row F1 for about $0.24 per full run. No system under $1 per task reached 0.5.
- **Metrics the industry reports:** accuracy or F1, citation support, abstention on unanswerable tasks, cost per task, p50/p95 latency, tokens and searches per task, with confidence intervals.

## 7. Model prices that matter

Claude Haiku 5.5: $0.10 in / $0.50 out per million tokens for prompts up to 100k, five times that above. Claude Sonnet 5.5: $2 / $10. Claude Opus 5.5: $4 / $20 ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)).
GPT-6 Luna: $0.10 / $0.50 (from Scout's price table).

## 8. Live Exa Agent runs (20 December 2026)

Nine runs through the Claude connector, $0.36 in total. One run per cell, so these are examples, not rates.
The connector returns only the final answer, so the raw run objects were not saved. Scored runs must use the direct API and keep them.

| Task | Effort | Result | Verdict |
| - | - | - | - |
| CTO of Stripe (sample 16) | minimal, low, medium | `null`; says Patil left in October 2025 and no CTO is named | Good, but no citations |
| Codename of Linkup's first index (sample 29) | low | `null`; declines, mentions "Mercator" as a crawler name | Good, but no citations |
| Mistral AI address and SIREN (sample 25) | low | 15 rue des Halles, 75001 Paris; 952418325 | Matches the official register |
| Hugging Face employees (sample 6) | low | 250, confidence **high**, from Wikipedia and an old CEO post | Conflicts with the medium run |
| Same | medium | 1,260, confidence medium, from TipRanks, LinkedIn, Tracxn | Estimates conflict; neither figure is shown wrong |
| Six executives appointed in December 2026, asked by company | low | 6 of 6 names right | Two start dates are really the press release dates |
| Four people who changed jobs, asked by person | low | 3 of 4 right | Joey Humke placed at his previous job, confidence **high** |

Run IDs: `agent_run_2d6b44e435ac4e76a1c2b04d032351cb`, `agent_run_30c6ffcb51114671bdfc117bead5c9a8`, `agent_run_9879c0ccfd514c15ac5218092f841a82`,
`agent_run_5f17d600ef4f4532967cbcdd0280580b`, `agent_run_7c23d82f55a74017946047b6c22389ee`, `agent_run_960d66c025a2453389ba459393a11a44`,
`agent_run_0d8ec83601bd448692d2a072f7e9dac7`, `agent_run_1d71b68bb1804a428b177ec4ec702e50`, `agent_run_b647bb380d0e4cbbb392341e288bb2d7`.

### Weaknesses seen

1. **Stale person lookups.** Asked by company, Exa named Joey Humke CRO of Submittable
   ([announced 14 December](https://www.globenewswire.com/news-release/2026/12/14/3420732/0/en/submittable-names-joey-humke-chief-revenue-officer-to-lead-its-next-chapter-of-growth.html)).
   Asked by person, it answered Hat Creek Consulting from one LinkedIn copy dated 5 December. Same career history, so same person.
2. **Confidence is not calibrated.** "High" appeared on the Humke error, on the 250 figure, and on the two unsupported start dates.
   The Submittable and ESO releases give no start date.
3. **Nulls carry no evidence.** `grounding` was empty for all four `null` answers, so the claims in the text have no source.
4. **Row-level citations.** With a list, citations attach to `rows[0]`, not to each field in the row. The brief asks for a URL per field.

### Strengths seen

- It handles unanswerable questions and departed executives, even at $0.012.
- Six rows cost the same $0.025 as one question. One $0.005 Linkup search per row would cost $0.03, but section 9 shows one search can cover many rows.

### Trace limits

The connector returns the answer, citations, stop reason and cost. It returns no queries, pages read or timings.
At fixed effort the usage block was identical for every task at the same level (low: 3 searches and 0.1 compute units; medium: 12 and 0.4), even for six rows,
so it looks like a split of the flat price rather than a count of real work.

## 9. Live Linkup tests (20 December 2026)

About $0.44 at list price. Scripts and raw responses are in `research/probes/`. One run each, from one laptop.

### All 30 sample tasks, same wording, top 10 results

Scored by hand-written patterns on 26 tasks (`score_samples.py`). Left out: 6 (no reliable truth), 16 (no current holder named), 29 and 30 (unanswerable).
This measures whether the answer was in the results, not whether an agent would pick it.

| | Linkup standard | Linkup fast | Exa search (free tier) |
| - | - | - | - |
| Answer in top 5 | 23/26 | 26/26 | 26/26 |
| Answer in top 10 | 25/26 | 26/26 | 26/26 |
| Official source in top 3 | 13/26 | 11/26 | 22/26 |
| Results with a publication date | 40% | 41% | 57% |
| Median search time | 1.84 s | 1.19 s | 0.25 s |
| Median text returned | 9.1k chars | 8.8k chars | 8.5k chars |

- The samples do not separate the two indexes on correctness. Harder tasks are needed.
- On these samples Linkup returns about as much text as Exa. That does not show the fourfold token gap in section 2 has closed:
  only a re-run of the same agent loop would show that.
- "Found" means hand-written patterns matched somewhere in the top results, possibly in different snippets. It measures
  whether the answer was retrievable, not whether a reader would pick it.
- "Official" counts any host on my own list, whether or not that page states the answer. Treat those rows as approximate.
- The times compare different access paths from one laptop (Exa's free MCP endpoint, Linkup's HTTP API), not the engines.

### Levers that worked

| Lever | Result |
| - | - |
| Many rows in one `standard` search | 6 of 6 executives in one $0.005 call (2.9 s). 20 of 20 companies in one call (5.4 s). Five unrelated sample questions in one call (2.5 s) |
| Limit on that | The API returned at most 20 results however many I asked for. 30 companies covered only 19. Set `maxResults`: the default of 10 covered 10 of 20 |
| `includeDomains` | Apple's own FY2026 statement ranked first. Without the filter the top five were third-party summaries |
| `/fetch` with `schema` | Returned Michael Mills, Ivanti and the release date, and left out the start date the page never states. Exa Agent had filled that field with the release date |

Coverage for the 10 to 30 company tests means a result about that company mentioning its CEO. I did not check each name.

### Exa Agent's misses, replayed on Linkup search

- **Joey Humke, asked by person:** the Submittable announcement is in Linkup's results, next to stale pages that still say Employ. The agent still has to choose correctly.
- **Michael Mills, asked by person:** missed when the query said "formerly Ivanti", because old Ivanti pages filled the results. Found first with "former Ivanti chief revenue officer new company".
- **Hugging Face headcount:** Linkup returns 170, 250, 270, 288, 449, 635 and about 730. Drop this task or accept "sources disagree" as the answer.

### Things the agent must handle

- **Copied press releases.** One announcement came back from five or more syndication sites. They count as one source, or confidence will be inflated.
- **Missing dates.** Read dates from the URL or text when `publishedAt` is absent.
- **Appointed but not started.** For the ECB, results lead with Pablo Hernandez de Cos, who takes over on 8 February 2027. Lagarde is still president.
- **Fresh events.** Linkup surfaced Mistral's EUR 229M debt financing of 17 December 2026. Exa's top results stopped at the September Series D. Whether debt counts as a "funding round" needs a rule.

## 10. Our agent, first live runs (20 December 2026)

Results are in `research/live/`. Each run's trace is in `runs/`, which git ignores.

| Task | First run | After fixes |
| - | - | - |
| Stripe CTO, low | "Rahul Patil", high: Anthropic articles counted as support | `null` in 2 of the last 3 runs; once "William Gaybrick", medium, from one crypto article |
| Joey Humke, low | Submittable, Chief Revenue Officer, high | Same, $0.007, 10 s |
| Mistral address and SIREN, low | Right, but SIREN written two ways counted as a conflict | Right, both high, cited to the official register |
| Six December executives, medium | 6/6 names; two start dates were release dates, marked high | 6/6 names; Submittable's date medium (one article), ESO's empty; $0.074 |

What the bugs had in common: each was a rule the design states but only a prompt enforced, such as "a release date is not a
start date" and "always check whether the holder has left". The model ignored those prompts at times. Each rule now lives in code.

Two independent reviews of the code (a Claude reviewer and OpenAI Codex, given a copy without keys) found the same core
problems: quotes accepted without checking that they state the value, and a cost cap that parallel calls could break.
Both are fixed, with tests. The suite has 92 tests. Open limits: rewrites of one filing can still count as two sources, and
schema keys that contain dots are not supported.

## 11. Milestone 3 trial (20 Dec 2026)

Two list tasks were added to the practice set: the Python 3.15 releases, and the current ECB Executive Board, which has two traps. Luis de Guindos left on 31 May 2026. Hernández de Cos and two new members are appointed but have not started.

**Our agent's list scores went from 0.00–0.86 to 0.71–1.00 after five fixes.** The trial found these bugs:

- Version numbers counted as copies of each other, so 3.15.3 was dropped as a duplicate of 3.15.2.
- A departure dated after today ruled out the person leaving. Lagarde was excluded on the strength of "after Christine Lagarde steps down" on 8 February 2027. One of those quotes was in Swedish.
- Candidates that were never checked were output as blank rows.
- Quotes from Markdown tables failed the word-for-word check, so the list came back empty.

**The scorer had two bugs of its own.** The judge saw only the whole question, so it rejected "Executive Board member" as "too vague to answer the question". Version strings were treated as identifiers that must match exactly. Exa's list scores went from 0.72–0.78 to 1.00 once these were fixed.

After the fixes and a second review, on the 8 practice tasks:

| System | Low | Medium | High |
| - | - | - | - |
| Ours: score, cost per task | 0.84, $0.013, nothing wrong | 0.92, $0.049, nothing wrong | 0.98, $0.068, nothing wrong |
| Exa: score, cost per task | 0.88, $0.025, one stale answer marked high | 1.00, $0.10 | 1.00 on the two lists, $0.50 |

**The milestone 3 review found 2 critical and 8 important problems, all fixed with tests.** The two critical ones:

- Discovery stopped after the first round.
- An old official "yes" kept a former member on the list.

Live checks after the fixes found four more:

- One misread news story could overturn an official page.
- Succession phrasing such as "will succeed the outgoing President, Christine Lagarde" wasn't read as Lagarde leaving.
- Two pages with no text counted as one source.
- A Wikipedia table that gives surnames only rejected every candidate.

What we still get wrong:

- We take 3.15.2's date from the PEP 790 schedule (26 October) rather than from python.org's release page (25 October). Both are official, so this is a conflict between a planned date and an actual one, caused by reading.
- At low and medium effort we sometimes leave Lagarde's start date blank, because the news about her successor crowds out the 2019 start. The cause is retrieval.
- Results vary noticeably from run to run at low effort.
