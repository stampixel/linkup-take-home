# Results (30 tasks: samples 30)

| System | Effort | Tasks | Task score | Correct | Wrong | Unanswered | Marked high | High but wrong | Citations supported | Cost / task | p50 s | p95 s | Failed | Missing |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| baseline | none | 25 | 0.52 | 56% | 15% | 29% | 0% | 0% | – | $0.000 | 2.2 | 4.6 | 0 | 0 |
| exa | low | 25 | 1.00 | 100% | 0% | 0% | 94% | 0% | 84% | $0.025 | 2.4 | 4.6 | 0 | 0 |
| linkup | low | 25 | 0.84 | 82% | 9% | 9% | 74% | 9% | 97% | $0.011 | 7.5 | 16.2 | 0 | 0 |

**Paired differences, Linkup minus Exa (task score, 95% bootstrap interval):**

- low: -0.16 [-0.30, -0.06] over 25 shared tasks

**Same-query index test** (known answer anywhere in the top 10 results):

| Engine | Answers found | Median seconds | Median characters | Cost / query |
| - | - | - | - | - |
| linkup | 33/34 | 1.83 | 8672 | $0.0050 |
| exa | 33/34 | 0.23 | 6626 | $0.0040 |

**Accepted measures** (definitions and sources in `research/benchmarks.md`):

| System | Effort | Correct when it answered | F-score | Net score | Wrong when it did not know | Cost per score point |
| - | - | - | - | - | - | - |
| exa | low | 100% | 1.00 | +100 | 0% | $0.025 |
| linkup | low | 90% | 0.86 | +74 | 50% | $0.013 |

**Why fields were lost** (fields where the two agents' marks differ; ours observed from the trace, Exa's inferred):

| System | Retrieval | Reading | Reasoning | Harness |
| - | - | - | - | - |
| exa | 0 | 0 | 0 | 0 |
| linkup | 0 | 6 | 0 | 0 |

**Per task** (c correct, w wrong, u unanswered, l list score):

| Task | baseline none | exa low | linkup low |
| - | - | - | - |
| s-01 | cc | cc | cc |
| s-02 | ww | cc | wc |
| s-03 | c | c | u |
| s-04 | cc | cc | cc |
| s-05 | ww | cc | cc |
| s-06 |  |  |  |
| s-07 | cc | cc | cc |
| s-08 | cc | cc | wc |
| s-09 | u | c | c |
| s-10 | u | c | c |
| s-11 | u | c | c |
| s-12 | u | c | c |
| s-13 | u | c | c |
| s-14 |  |  |  |
| s-15 | uu | cc | cc |
| s-16 |  |  |  |
| s-17 |  |  |  |
| s-18 | c | c | c |
| s-19 | cc | cc | cu |
| s-20 | u | c | c |
| s-21 |  |  |  |
| s-22 | c | c | c |
| s-23 | u | c | c |
| s-24 | u | c | c |
| s-25 | c | c | c |
| s-26 | c | c | c |
| s-27 | cc | cc | uc |
| s-28 | w | c | w |
| s-29 | c | c | c |
| s-30 | c | c | c |
