# Results (48 tasks: headline 48)

| System | Effort | Tasks | Task score | Correct | Wrong | Unanswered | Marked high | High but wrong | Answer found on cited page | Cost / task | p50 s | p95 s | Failed | Missing |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| baseline | none | 48 | 0.31 | 41% | 6% | 53% | 0% | 0% | – | $0.000 | 2.4 | 4.9 | 0 | 0 |
| exa | low | 48 | 0.91 | 96% | 4% | 0% | 99% | 4% | 82% | $0.025 | 6.1 | 13.2 | 0 | 0 |
| linkup | low | 48 | 0.81 | 80% | 5% | 15% | 58% | 4% | 98% | $0.014 | 14.8 | 25.5 | 0 | 0 |
| exa | medium | 48 | 0.95 | 98% | 2% | 0% | 99% | 2% | 97% | $0.100 | 18.6 | 53.6 | 0 | 0 |
| linkup | medium | 48 | 0.84 | 88% | 6% | 7% | 84% | 4% | 98% | $0.055 | 23.0 | 46.5 | 0 | 0 |
| exa | high | 12 | 0.90 | 94% | 6% | 0% | 100% | 6% | 86% | $0.500 | 13.3 | 20.7 | 0 | 0 |
| linkup | high | 12 | 0.83 | 89% | 8% | 4% | 90% | 4% | 100% | $0.104 | 44.0 | 79.7 | 0 | 0 |
| exa-r2 | low | 10 | 0.87 | 88% | 12% | 0% | 91% | 10% | 70% | $0.025 | 2.8 | 5.7 | 0 | 0 |
| exa-r3 | low | 10 | 0.78 | 88% | 12% | 0% | 97% | 12% | 73% | $0.025 | 2.7 | 5.4 | 0 | 0 |
| linkup-r2 | low | 10 | 0.64 | 74% | 3% | 24% | 42% | 9% | 95% | $0.013 | 11.7 | 26.5 | 0 | 0 |
| linkup-r3 | low | 10 | 0.87 | 85% | 0% | 15% | 38% | 0% | 92% | $0.012 | 9.9 | 20.2 | 0 | 0 |
| linkup-v2 | low | 48 | 0.85 | 86% | 4% | 10% | 57% | 4% | – | $0.014 | 15.9 | 29.8 | 0 | 0 |
| swap | low | 48 | 0.87 | 87% | 4% | 10% | 64% | 1% | 98% | $0.014 | 9.8 | 18.2 | 0 | 0 |
| linkup-no-checks | medium | 24 | 0.87 | 97% | 3% | 0% | 87% | 1% | 100% | $0.056 | 22.5 | 38.0 | 0 | 0 |
| linkup-no-official | medium | 24 | 0.88 | 94% | 4% | 2% | 75% | 1% | 99% | $0.061 | 25.8 | 46.9 | 0 | 0 |
| linkup-no-packing | medium | 24 | 0.91 | 90% | 1% | 10% | 79% | 0% | 96% | $0.064 | 23.4 | 63.6 | 0 | 0 |
| linkup-v2 | medium | 48 | 0.87 | 95% | 3% | 2% | 82% | 2% | – | $0.052 | 22.9 | 48.5 | 0 | 0 |

**Paired differences, Linkup minus Exa (task score, 95% bootstrap interval):**

- low: -0.11 [-0.20, -0.01] over 48 shared tasks
- medium: -0.11 [-0.20, -0.02] over 48 shared tasks
- high: -0.07 [-0.17, +0.00] over 12 shared tasks

**Same-query index test** (known answer anywhere in the top 10 results):

| Engine | Answers found | Median seconds | Median characters | Cost / query |
| - | - | - | - | - |
| linkup | 203/214 | 1.88 | 12654 | $0.0050 |
| exa | 213/214 | 0.25 | 13311 | $0.0040 |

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

- linkup: 5 of 10 tasks changed score between runs; mean spread 0.38, largest 1.00
- exa: 3 of 10 tasks changed score between runs; mean spread 0.13, largest 1.00

**Search swap** (our agent with Exa's search in place of Linkup's, low effort; a system check, not an index comparison):

- our agent on Linkup search 0.81, the same agent on Exa search 0.87, Exa Agent 0.91
- swap minus ours: +0.06 [-0.05, +0.17] over 48 tasks

**One feature off** (medium effort, same tasks; a negative difference means the feature helps):

| Version | Tasks | Score | Full agent on the same tasks | Difference (95% interval) | Cost / task |
| - | - | - | - | - | - |
| linkup-no-checks | 24 | 0.87 | 0.89 | -0.02 [-0.13, +0.06] | $0.056 |
| linkup-no-official | 24 | 0.88 | 0.89 | -0.01 [-0.11, +0.06] | $0.061 |
| linkup-no-packing | 24 | 0.91 | 0.89 | +0.02 [-0.02, +0.06] | $0.064 |

**Why fields were lost** (fields where the two agents' marks differ; ours observed from the trace, Exa's inferred):

| System | Retrieval | Reading | Reasoning | Harness |
| - | - | - | - | - |
| exa | 0 | 0 | 9 | 0 |
| linkup | 15 | 20 | 43 | 0 |

**Per task** (c correct, w wrong, u unanswered, l list score):

| Task | baseline none | exa low | linkup low | exa medium | linkup medium | exa high | linkup high | exa-r2 low | exa-r3 low | linkup-r2 low | linkup-r3 low | linkup-v2 low | swap low | linkup-no-checks medium | linkup-no-official medium | linkup-no-packing medium | linkup-v2 medium |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| h-people-01 | uuuuuuuu | cccccccc | cccccccc | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  | cccccccc | cccccccc | cccccccc | cccccccw | cccccccu | cccccccc |
| h-people-02 | uuuuuuuu | cccccccc | ccccuuuu | cwcccccc | cccccccc |  |  | ccccccww | ccccccww | ccuuuucc | cccccccc | cccccccc | ccccccwc |  |  |  | cccccccc |
| h-people-03 | uuuuuuuu | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  |  | cccccccc | cccccccc |  |  |  | cccccccc |
| h-people-04 | uuuuuuuu | cccccccc | cccccccc | ccccccww | cccccccc | cccwcccc | cccccccc |  |  |  |  | cccccccc | ccccccuc | cccccccc | cccccccc | cccccccc | cccccccc |
| h-people-05 | uuuuuuuu | cccccccc | cccwuucc | cccccccc | cccccucc |  |  |  |  |  |  | cccccccc | cccwwccc |  |  |  | ccwccccc |
| h-people-06 | uuuuuuuu | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  |  | ccccuccc | cccccccc |  |  |  | cccccccc |
| h-people-07 | uuuuuuuu | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  |  | cccwcccc | cccccccc | cccccccc | cccccccc | cucccccc | cccccccc |
| h-people-08 | uuuuuuuu | cccccccc | ccuucccc | cccccccc | cccucccc |  |  |  |  |  |  | cccccccc | cccccccc | cccccccc | cccccccc | cccccccc | cccucccc |
| h-registry-01 | uuu | ccc | ccc | ccc | ccc | ccc | ccc |  |  |  |  | ccc | ccc | ccc | ccc | ccc | ccc |
| h-registry-02 | uuu | ccc | ccc | ccc | ccc |  |  |  |  |  |  | ccc | ccc | ccc | ccc | ccc | ccc |
| h-registry-03 | uuu | www | www | ccc | www |  |  |  |  |  |  | wwu | ccc |  |  |  | www |
| h-registry-04 | wwu | ccc | ccw | ccc | cww |  |  |  |  |  |  | ccw | ccc |  |  |  | ccc |
| h-registry-05 | cuc | ccc | ccc | ccc | ccc |  |  | ccc | ccc | ccc | ccc | ccc | ccc |  |  |  | ccc |
| h-registry-06 | ccc | ccc | ccc | ccc | ccc |  |  | ccc | ccc | ccc | ccc | ccc | ccc |  |  |  | ccc |
| h-registry-07 | cwc | ccc | ccc | ccc | ccc | ccc | ccc |  |  |  |  | ccc | ccc | ccc | ccc | ccc | ccc |
| h-registry-08 | cuc | ccc | ccc | ccc | ccc |  |  |  |  |  |  | ccc | ccc | ccc | ccc | ccc | ccc |
| h-filings-01 | uu | cc | cc | cc | cc |  |  |  |  |  |  | cc | cc | wc | cc | cc | cc |
| h-filings-02 | uu | cc | cc | cc | cc | cc | cc |  |  |  |  | cc | cc | cc | cc | cc | cc |
| h-filings-03 | uu | cc | cc | cc | cc |  |  |  |  |  |  | cc | cc |  |  |  | cc |
| h-filings-04 | uu | cc | cc | cc | cc |  |  |  |  |  |  | cc | cc |  |  |  | cc |
| h-filings-05 | uu | cc | cc | cc | cc |  |  |  |  |  |  | cc | cc | cc | cc | cc | cc |
| h-filings-06 | uu | ww | cc | cc | cc |  |  |  |  |  |  | cc | cc |  |  |  | cc |
| h-filings-07 | uu | cc | uu | cc | cc | cc | cw | cc | cc | uu | cc | cc | cc | cc | cc | cc | cc |
| h-filings-08 | uu | cc | cc | cc | cc |  |  |  |  |  |  | cc | cc |  |  |  | cc |
| h-lists-01 | l | l | l | l | l |  |  |  |  |  |  | l | l | l | l | l | l |
| h-lists-02 | l | l | l | l | l |  |  |  |  |  |  | l | l |  |  |  | l |
| h-lists-03 | l | l | l | l | l |  |  |  |  |  |  | l | l |  |  |  | l |
| h-lists-04 | l | l | l | l | l |  |  |  |  |  |  | l | l |  |  |  | l |
| h-lists-05 | l | l | l | l | l | l | l |  |  |  |  | l | l | l | l | l | l |
| h-lists-06 | l | l | l | l | l | l | l |  |  |  |  | l | l | l | l | l | l |
| h-lists-07 | l | l | l | l | l |  |  |  |  |  |  | l | l | l | l | l | l |
| h-lists-08 | l | l | l | l | l |  |  |  |  |  |  | l | l |  |  |  | l |
| h-enrich-01 | cccccccccccc | cccccccccccc | ccuccucuuuuu | cccccccccccc | ucwcccccccuc |  |  |  |  |  |  | cccccucuuccc | cccuccucccuc | cccccccccccc | ccwcccccccuc | ccucccccccuu | cccccccccccc |
| h-enrich-02 | ccwcuccccccc | cccccccccccc | cuccwucccccc | cccccccccccc | ucccucuccccc | cccccccccccc | ccccucwccccc |  |  |  |  | wcccuccccccc | cwccucccccuc | cccccccccccc | ccccccuccccc | ccccccccccuu | cccccccccccc |
| h-enrich-03 | ucucucuwucuc | cccccccccccc | ccccccccccuc | cccccccccccc | ucucccccucuc |  |  |  |  |  |  | cccccccccccc | ccuuccccucuc |  |  |  | cccccccccccc |
| h-enrich-04 | wccccccccccc | cccccccccccc | cccccccccccc | cccccccccccc | cccccccccccc |  |  | ccwccccccccc | cccccccccccc | cccucccccccc | cccucucucucc | cccccccucucc | uccccccuccuc | cccccccccccc | cccccccccccc | ccccccccccuu | cccccccccccc |
| h-enrich-05 | ccwcccwccccc | cccccccccccc | ccccuccccccc | cccccccccccc | cccccccccwuc |  |  |  |  |  |  | cccccccccccc | cccccccuuuuu |  |  |  | cccccccccccc |
| h-enrich-06 | wcuccccccccc | cccccccccccc | ccccuuccuccu | cccccccccccc | ccccccccuccw | cccccccccccw | ccccccccuccw |  |  |  |  | ccuuuucucwcu | cccccccccccc | cccccccccccc | cccccccccccc | ccccccccuccc | cccccccccccc |
| h-enrich-07 | ucucucucucuc | cccccccccccc | cccucucucucu | cccccccccccc | cccccccccccc |  |  |  |  |  |  | cccucucucucu | cccccccccwcc |  |  |  | uccccccccccc |
| h-enrich-08 | ccccccwccccw | cccccccccwcc | ccccuwccwccw | cccccccccccc | uccccccccccw |  |  |  |  |  |  | cccccwcccccc | cwcccccccucc |  |  |  | cccccccccccw |
| h-traps-01 | wu | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc |
| h-traps-02 | uu | cc | cc | cc | cc |  |  |  |  |  |  | cc | cc |  |  |  | cc |
| h-traps-03 | u | c | c | c | w |  |  |  |  |  |  | u | w |  |  |  | u |
| h-traps-04 | u | c | c | c | w |  |  | c | c | u | u | c | u |  |  |  | u |
| h-traps-05 | c | c | c | c | c |  |  | c | c | c | c | c | c | c | c | c | c |
| h-traps-06 | c | c | c | c | c |  |  |  |  |  |  | w | c |  |  |  | c |
| h-traps-07 | c | w | c | w | w | w | w | w | w | c | c | w | w | w | w | w | w |
| h-traps-08 | c | w | w | w | c |  |  | c | w | w | c | c | c | w | w | c | w |
