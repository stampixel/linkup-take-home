# Results (48 tasks: headline 48)

| System | Effort | Tasks | Task score | Correct | Wrong | Unanswered | Marked high | High but wrong | Citations supported | Cost / task | p50 s | p95 s | Failed | Missing |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| exa | low | 48 | 0.91 | 96% | 4% | 0% | 99% | 4% | – | $0.025 | 6.2 | 13.2 | 0 | 0 |
| linkup | low | 48 | 0.81 | 80% | 5% | 15% | 58% | 4% | – | $0.014 | 15.1 | 25.5 | 0 | 0 |
| exa | medium | 48 | 0.95 | 98% | 2% | 0% | 99% | 2% | – | $0.100 | 19.1 | 53.6 | 0 | 0 |
| linkup | medium | 48 | 0.84 | 88% | 6% | 7% | 84% | 4% | – | $0.055 | 23.3 | 46.5 | 0 | 0 |
| exa | high | 12 | 0.90 | 94% | 6% | 0% | 100% | 6% | – | $0.500 | 13.6 | 20.7 | 0 | 0 |
| linkup | high | 12 | 0.83 | 89% | 8% | 4% | 90% | 4% | – | $0.104 | 44.2 | 79.7 | 0 | 0 |
| exa-r2 | low | 10 | 0.87 | 88% | 12% | 0% | 91% | 10% | – | $0.025 | 2.7 | 5.7 | 0 | 0 |
| exa-r3 | low | 10 | 0.78 | 88% | 12% | 0% | 97% | 12% | – | $0.025 | 2.7 | 5.4 | 0 | 0 |
| linkup-r2 | low | 10 | 0.64 | 74% | 3% | 24% | 42% | 9% | – | $0.013 | 10.3 | 26.5 | 0 | 0 |
| swap | low | 48 | 0.02 | 4% | 0% | 96% | 50% | 0% | – | $0.000 | 0.0 | 0.0 | 0 | 47 |

**Paired differences, Linkup minus Exa (task score, 95% bootstrap interval):**

- low: -0.11 [-0.20, -0.01] over 48 shared tasks
- medium: -0.11 [-0.20, -0.02] over 48 shared tasks
- high: -0.07 [-0.17, +0.00] over 12 shared tasks

**Same-query index test** (known answer anywhere in the top 10 results):

| Engine | Answers found | Median seconds | Median characters | Cost / query |
| - | - | - | - | - |
| linkup | 203/214 | 1.88 | 12654 | $0.0117 |
| exa | 213/214 | 0.25 | 13311 | $0.0093 |

**Accepted measures** (definitions and sources in `research/benchmarks.md`):

| System | Effort | Correct when it answered | F-score | Net score | Wrong when it did not know | Cost per score point |
| - | - | - | - | - | - | - |
| exa | low | 96% | 0.96 | +92 | 100% | $0.027 |
| exa | medium | 98% | 0.98 | +95 | 100% | $0.105 |
| exa | high | 94% | 0.94 | +89 | 100% | $0.556 |
| linkup | low | 94% | 0.87 | +76 | 24% | $0.017 |
| linkup | medium | 94% | 0.91 | +82 | 46% | $0.066 |
| linkup | high | 92% | 0.90 | +81 | 67% | $0.125 |

**By group** (mean task score; the prediction was written before any run):

| Group | Predicted edge | Linkup low | Exa low | Linkup medium | Exa medium | Ahead at low | Ahead at medium |
| - | - | - | - | - | - | - | - |
| people | Linkup | 0.86 | 1.00 | 0.97 | 0.95 | Exa | Even |
| registry | Linkup | 0.83 | 0.88 | 0.79 | 1.00 | Exa | Exa |
| filings | Exa | 0.88 | 0.88 | 1.00 | 1.00 | Even | Even |
| lists | Exa | 0.67 | 1.00 | 0.82 | 1.00 | Exa | Exa |
| enrich | Even | 0.74 | 0.99 | 0.83 | 1.00 | Exa | Exa |
| traps | Even | 0.88 | 0.75 | 0.62 | 0.75 | Linkup | Exa |

**Repeat runs** (the same task run three times at low; how far the task score moved):

- linkup: 2 of 10 tasks changed score between runs; mean spread 0.11, largest 1.00
- exa: 3 of 10 tasks changed score between runs; mean spread 0.13, largest 1.00

**Search swap** (our agent with Exa's search in place of Linkup's, low effort; a system check, not an index comparison):

- our agent on Linkup search 0.81, the same agent on Exa search 0.02, Exa Agent 0.91
- swap minus ours: -0.79 [-0.88, -0.69] over 48 tasks

**Why fields were lost** (fields where the two agents' marks differ; ours observed from the trace, Exa's inferred):

| System | Retrieval | Reading | Reasoning | Harness |
| - | - | - | - | - |
| exa | 0 | 0 | 9 | 0 |
| linkup | 15 | 20 | 43 | 0 |

**Per task** (c correct, w wrong, u unanswered, l list score):

| Task | exa low | linkup low | exa medium | linkup medium | exa high | linkup high | exa-r2 low | exa-r3 low | linkup-r2 low | swap low |
| - | - | - | - | - | - | - | - | - | - | - |
| h-people-01 | cccccccc | cccccccc | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  | uuuuuuuu |
| h-people-02 | cccccccc | ccccuuuu | cwcccccc | cccccccc |  |  | ccccccww | ccccccww | ccuuuucc | uuuuuuuu |
| h-people-03 | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  | cccccccc |
| h-people-04 | cccccccc | cccccccc | ccccccww | cccccccc | cccwcccc | cccccccc |  |  |  | uuuuuuuu |
| h-people-05 | cccccccc | cccwuucc | cccccccc | cccccucc |  |  |  |  |  | uuuuuuuu |
| h-people-06 | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  | uuuuuuuu |
| h-people-07 | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  | uuuuuuuu |
| h-people-08 | cccccccc | ccuucccc | cccccccc | cccucccc |  |  |  |  |  | uuuuuuuu |
| h-registry-01 | ccc | ccc | ccc | ccc | ccc | ccc |  |  |  | uuu |
| h-registry-02 | ccc | ccc | ccc | ccc |  |  |  |  |  | uuu |
| h-registry-03 | www | www | ccc | www |  |  |  |  |  | uuu |
| h-registry-04 | ccc | ccw | ccc | cww |  |  |  |  |  | uuu |
| h-registry-05 | ccc | ccc | ccc | ccc |  |  | ccc | ccc | ccc | uuu |
| h-registry-06 | ccc | ccc | ccc | ccc |  |  | ccc | ccc | ccc | uuu |
| h-registry-07 | ccc | ccc | ccc | ccc | ccc | ccc |  |  |  | uuu |
| h-registry-08 | ccc | ccc | ccc | ccc |  |  |  |  |  | uuu |
| h-filings-01 | cc | cc | cc | cc |  |  |  |  |  | uu |
| h-filings-02 | cc | cc | cc | cc | cc | cc |  |  |  | uu |
| h-filings-03 | cc | cc | cc | cc |  |  |  |  |  | uu |
| h-filings-04 | cc | cc | cc | cc |  |  |  |  |  | uu |
| h-filings-05 | cc | cc | cc | cc |  |  |  |  |  | uu |
| h-filings-06 | ww | cc | cc | cc |  |  |  |  |  | uu |
| h-filings-07 | cc | uu | cc | cc | cc | cw | cc | cc | uu | uu |
| h-filings-08 | cc | cc | cc | cc |  |  |  |  |  | uu |
| h-lists-01 | l | l | l | l |  |  |  |  |  | u |
| h-lists-02 | l | l | l | l |  |  |  |  |  | u |
| h-lists-03 | l | l | l | l |  |  |  |  |  | u |
| h-lists-04 | l | l | l | l |  |  |  |  |  | u |
| h-lists-05 | l | l | l | l | l | l |  |  |  | u |
| h-lists-06 | l | l | l | l | l | l |  |  |  | u |
| h-lists-07 | l | l | l | l |  |  |  |  |  | u |
| h-lists-08 | l | l | l | l |  |  |  |  |  | u |
| h-enrich-01 | cccccccccccc | ccuccucuuuuu | cccccccccccc | ucwcccccccuc |  |  |  |  |  | uuuuuuuuuuuu |
| h-enrich-02 | cccccccccccc | cuccwucccccc | cccccccccccc | ucccucuccccc | cccccccccccc | ccccucwccccc |  |  |  | uuuuuuuuuuuu |
| h-enrich-03 | cccccccccccc | ccccccccccuc | cccccccccccc | ucucccccucuc |  |  |  |  |  | uuuuuuuuuuuu |
| h-enrich-04 | cccccccccccc | cccccccccccc | cccccccccccc | cccccccccccc |  |  | ccwccccccccc | cccccccccccc | cccucccccccc | uuuuuuuuuuuu |
| h-enrich-05 | cccccccccccc | ccccuccccccc | cccccccccccc | cccccccccwuc |  |  |  |  |  | uuuuuuuuuuuu |
| h-enrich-06 | cccccccccccc | ccccuuccuccu | cccccccccccc | ccccccccuccw | cccccccccccw | ccccccccuccw |  |  |  | uuuuuuuuuuuu |
| h-enrich-07 | cccccccccccc | cccucucucucu | cccccccccccc | cccccccccccc |  |  |  |  |  | uuuuuuuuuuuu |
| h-enrich-08 | cccccccccwcc | ccccuwccwccw | cccccccccccc | uccccccccccw |  |  |  |  |  | uuuuuuuuuuuu |
| h-traps-01 | cc | cc | cc | cc | cc | cc | cc | cc | cc | uu |
| h-traps-02 | cc | cc | cc | cc |  |  |  |  |  | uu |
| h-traps-03 | c | c | c | w |  |  |  |  |  | u |
| h-traps-04 | c | c | c | w |  |  | c | c | u | u |
| h-traps-05 | c | c | c | c |  |  | c | c | c | u |
| h-traps-06 | c | c | c | c |  |  |  |  |  | u |
| h-traps-07 | w | c | w | w | w | w | w | w | c | u |
| h-traps-08 | w | w | w | c |  |  | c | w | w | u |
