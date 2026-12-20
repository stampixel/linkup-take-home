# Benchmarks of search APIs and research agents

Collected 20 December 2026. Extends `findings.md` sections 2, 3 and 6 (Artificial Analysis index, Linkup GTM claims, ATLAS contamination figures); those are not repeated except where needed.
Not opened: the Notion take-home brief (the fetch returned only "Notion"), so "Linkup's own benchmarks" come from linkup.so, GitHub and blog. Page text was read through a summarising fetch tool, so numbers should be spot-checked before they go in the write-up. Every vendor number below is vendor-run.

## 1. Table

| Benchmark | Made by | Measures | Metric | Size | Linkup / Exa results |
| - | - | - | - | - | - |
| [SimpleQA](https://openai.com/index/introducing-simpleqa/) | OpenAI | Short single-fact questions, picked to make GPT-4o/3.5 hallucinate | correct / incorrect / not attempted; F-score | 4,326 | Linkup blog, Feb 2025: Deep 90.10, Exa 90.04, Standard 85 ([post](https://www.linkup.so/blog/linkup-establishes-sota-performance-on-simpleqa)). Linkup's current page: Fast 94, Exa Fast 63 ([benchmarks](https://www.linkup.so/benchmarks)) |
| [SimpleQA Verified](https://arxiv.org/abs/2509.07968) | Google DeepMind | Cleaned SimpleQA subset | F1 | 1,000 | Parallel's run (not Linkup's): Exa Auto 91 ([article](https://parallel.ai/articles/simpleqa-benchmark.md)) |
| [BrowseComp](https://openai.com/index/browsecomp/) | OpenAI | Hard-to-find, easy-to-verify facts | accuracy | 1,266 | AA index: Linkup 71, Exa 85 (findings §2). Perplexity's repo: Exa Agent 0.38 ([repo](https://github.com/perplexityai/search_evals)) |
| [BrowseComp-Plus](https://arxiv.org/abs/2508.06600) | Academic | BrowseComp on a fixed corpus, so retrievers compare fairly | accuracy, search calls | not stated on page | none found |
| [FRAMES](https://huggingface.co/datasets/google/frames-benchmark) | Google | Multi-hop Wikipedia questions (numerical, tabular, temporal) | accuracy | 824 | none found |
| [DeepSearchQA](https://arxiv.org/abs/2601.20975) | Google DeepMind | Exhaustive answer lists | F1 per prompt, averaged | 900 | AA index: Linkup 69, Exa 89. Perplexity's repo: Exa Agent 0.53 |
| [WideSearch](https://arxiv.org/abs/2508.07999) | ByteDance | Collecting many facts into a table | success rate; row F1 | 200 (100 EN, 100 ZH) | Exa Agent post charts row F1 but gives no readable number ([post](https://exa.ai/blog/exa-agent)). Perplexity's repo: Exa Agent 0.471 |
| [ATLAS](https://exa.ai/blog/atlas-benchmark) | Exa | Find every entity, then enrich 2-10 attributes | row F1 (also discovery F1, item F1) | 547 | Best system 0.66 at $8.92 per task; Linkup not listed |
| [FinSearchComp](https://github.com/LinkupPlatform/linkup-finance-benchmark) | third party; Linkup ran T2/T3 | Filing figures (T2); multi-step finance (T3) | strict accuracy, LLM grader | 119 (T2), 84 (T3) | T2: Linkup research 82.4, Exa research_pro 42.0. T3: 58.3 vs 26.2 |
| [SealQA](https://arxiv.org/abs/2506.01062) | Academic | Questions where search results conflict or mislead | accuracy | not on abstract page | Seal-0: Linkup Research 61, Exa Research Pro 45 ([benchmarks](https://www.linkup.so/benchmarks)) |
| [FreshQA](https://arxiv.org/abs/2310.03214) | Google | Fast-changing facts and false premises | strict/relaxed correctness (not confirmed from page) | not on abstract page | none found |
| [GAIA](https://arxiv.org/abs/2311.12983) | Meta et al. | General assistant tasks with browsing and tools | percent correct | 466 | none found |
| [Mind2Web 2](https://arxiv.org/abs/2506.21506) | OSU | Long-horizon browsing with cited answers | tree-rubric agent judge: correctness and attribution | 130 | none found |
| [DeepResearch Bench](https://arxiv.org/html/2506.11763) | Academic | Long reports | RACE (report quality), FACT (citations) | 100 | none found |
| [Deep Research Bench](https://epoch.ai/benchmarks/deepresearchbench) | FutureSearch | Web research on a frozen web snapshot | 0-1 score, varies by task type | 91 (89 in the [paper](https://arxiv.org/abs/2506.06287v1)) | neither appears |
| [WebWalkerQA](https://arxiv.org/pdf/2501.07572) | Alibaba | Traversing a site's subpages | accuracy, action count; GPT-4 judge | 680 | none found |
| [HotpotQA](https://arxiv.org/abs/1809.09600) | Academic | Multi-hop over Wikipedia with supporting sentences | metrics not on the abstract page | 113k | none found |
| [AA Search Index](https://artificialanalysis.ai/agents/search-api) | Artificial Analysis | Search API with a fixed model | mean of DeepSearchQA F1, BrowseComp accuracy, AA-Omniscience accuracy | 900 + 200 + 600 | Linkup 68, Exa 82 (findings §2) |

### Linkup's other published benchmarks

- **GTM repo** ([repo](https://github.com/LinkupPlatform/Search-Benchmarks-on-GTM-Usecases)), beyond findings §3:
  - Richness, 100 sales briefs, Opus judge: Linkup 64.8, Exa 55.8.
  - Company research, 500 sections, search-only: on-target quality 80.7% vs 76.8%.
  - Funding: blanks count as misses, so abstaining is not rewarded.
  - Linkup says each task set was fixed independently of any engine's output.
- **Places and consumer** ([repo](https://github.com/LinkupPlatform/general-consumer-and-places-benchmark)): 200 queries, judged against Samsung's partner criteria. Linkup 8.32 vs Exa 4.99 on places. No sourcing for the queries.
- **RedlineBench** (140 contract tasks, GPT-5.5 with and without search): 58.6% vs 50.5% closed-book. No Exa ([benchmarks](https://www.linkup.so/benchmarks)).
- **eval-simpleQA harness** ([repo](https://github.com/LinkupPlatform/eval-simpleQA)): reports F-score, accuracy on attempted, attempt rate and latency. Its table shows an implausible accuracy of 8.23, probably a typo.
- **Openbenchmarks**, cited by [Parallel](https://parallel.ai/ai/articles/linkup-vs-parallel): Linkup Fast 96.7% on 300 company-news questions at 1.57 s; 45-question company search F1 41.1 (Parallel Basic 46.5). No Exa.

### Exa's published benchmarks

- **Exa's own datasets** ([repo](https://github.com/exa-labs/benchmarks)): People Search 1,400 queries (Exa R@1 89.5%); Company Search 839; Publication Retrieval 1,866; WebCode 840. Comparators were Brave and Parallel, not Linkup. The repo does not say how tasks were chosen.
- **Early evals** ([api-evals](https://exa.ai/blog/api-evals), [evals-at-exa](https://exa.ai/blog/evals-at-exa)): SimpleQA, MS MARCO, 5,000 real queries and ~500 hand-written "Olympiad" queries. Exa says its SimpleQA score uses a simple prompt and is not its best.
- **Exa Agent launch** ([post](https://exa.ai/blog/exa-agent)): WideSearch, row F1 against cost. It tried cell-level F1 and called it "too permissive".
- **ATLAS** (above): Exa says 9% of its tasks are recalled by closed-book models, against 48% of BrowseComp, 59% of WideSearch and 61% of DeepSearchQA.
- Exa's [evaluation guide](https://exa.ai/docs/reference/evaluating-exa-search.md) names no benchmark; it gives latency and price.

**Same benchmark, opposite results.** Linkup's February 2025 SimpleQA post had Exa at 90.04, level with Linkup. Its current page has Exa Fast at 63. Perplexity's repo has Exa Agent below Perplexity, OpenAI and Parallel on all four suites, and omits Linkup. Parallel's article has no Exa agent results beyond SimpleQA. Treat each vendor's table as that vendor's evidence.

## 2. Measures the field accepts

- **SimpleQA grades** ([OpenAI](https://openai.com/index/introducing-simpleqa/)): "not attempted" covers "I don't know"; "incorrect" contradicts the reference even if hedged.
  - **Correct given attempted** = correct ÷ (correct + incorrect). **F-score** = harmonic mean of overall correct and correct given attempted ([Parallel](https://parallel.ai/articles/simpleqa-benchmark.md)). Both formulas are the article's wording or its inference; the primary page does not define them.
- **Calibration** (OpenAI, same page): stated confidence against actual accuracy, and answer frequency across repeated samples.
- **Net score and hallucination rate** ([AA-Omniscience](https://artificialanalysis.ai/evaluations/omniscience)): net score from -100 to 100 (correct adds, wrong subtracts, refusing is neutral). Hallucination rate = incorrect ÷ (incorrect + partial + not attempted).
- **Row F1** ([ATLAS](https://exa.ai/blog/atlas-benchmark), [WideSearch](https://exa.ai/blog/exa-agent)): a row counts only if every cell is right. Item F1 counts cells.
- **List F1** ([DeepSearchQA](https://arxiv.org/abs/2601.20975)): per prompt, then averaged. Precision definitions differ across sources.
- **Citation accuracy** ([FACT](https://arxiv.org/html/2506.11763)): share of statement-URL pairs a judge marks "support", plus effective citations per task.
- **Freshness classes** ([Linkup GTM](https://github.com/LinkupPlatform/Search-Benchmarks-on-GTM-Usecases)): fresh, stale, wrong person, no answer.
- **Cost per task and cost against score** ([AA](https://artificialanalysis.ai/agents/search-api); Exa's WideSearch chart). "Cost per correct answer" is not a published standard; I found only cost per task.
- **Latency**, **searches per task**, and **95% bootstrap confidence intervals** ([Exa repo](https://github.com/exa-labs/benchmarks)).

## 3. Which accepted measures suit our agent

Evidence is our 8 practice tasks (findings §10-11), which are too few to bear a headline.

| Measure | Fit | Why |
| - | - | - |
| Not-attempted / hallucination rate / net score | Good | We blank rather than guess, and no run had a wrong answer. Exa marked errors "high" (findings §8). |
| Correct given attempted | Good | Blanks are excluded from the denominator. |
| SimpleQA F-score | Mixed | Blanks lower overall correct, which is half the harmonic mean. Parallel notes it rewards guessing. |
| Cost per task | Good | About half of Exa's per level. |
| Score per dollar | Good, derived | Low: $0.013 for 0.84 vs $0.025 for 0.88. High: $0.068 for 0.98 vs $0.50 for 1.00. Exa scores slightly higher on the same tasks. |
| Citation accuracy / attribution | Likely good, untested | One quote and source per field, checked word for word. Not run through FACT. |
| Freshness (job changes) | Good | Joey Humke: we were right, Exa was stale. n is tiny, and Linkup's own n≈50 set is deliberately built from recent movers. |
| Calibration | Plausible, untested | Codified confidence rules, but low-effort runs vary and "medium" appeared on a single-source answer. |
| Row F1 / ATLAS | Risky | Strict on blanks and lists; our list scores only reached 0.71-1.00 after five fixes. |
| Accuracy (BrowseComp, FRAMES, DeepSearchQA) | Unknown, likely worse | Slower and blank-prone at low effort. These are hard multi-hop sets we have not run. |
| Latency | Bad | Slower. Exa's search is also faster in AA (19 s vs 37 s for Linkup). |
| Funding-style "blank = miss" scoring | Bad | Linkup's funding benchmark counts abstaining as a miss. |

## 4. Task styles vendors use, and our 6 task groups

| Vendor task style | Source | Our group that covers it |
| - | - | - |
| Current employer of someone who recently moved | Linkup freshness | People who changed jobs |
| Return a full profile from a LinkedIn URL | Linkup enrichment | None |
| Total funding within 25% of Crunchbase | Linkup funding | Partly: 6-row enrichment |
| Offerings, customers, case studies for 100 companies | Linkup company research | None |
| Revenue or inventory for a fiscal year; multi-source ratios | Linkup FinSearchComp | Quarterly-filing figures (T2 style). Multi-step T3 is not covered |
| Find people by role and location; find companies and facts | Exa People/Company Search | Short lists and 6-row enrichment, partly |
| Find every entity meeting conditions, then enrich | ATLAS, WideSearch, DeepSearchQA | Short lists, 6-row enrichment |
| Single hard facts with false premises or conflicting sources | SimpleQA, SealQA, FreshQA | Traps (stale CTO, unanswerable) |
| French or German registry facts | no vendor benchmark found | FR/DE company registers |

Gaps: no group covers LinkedIn-URL enrichment, local or consumer queries, briefs or report-style output. FR/DE registers is our own niche; no field-accepted measure covers it, so it cannot lead a headline.
