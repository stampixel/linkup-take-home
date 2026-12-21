# Results (48 tasks: headline 48)

| System | Effort | Tasks | Task score | Correct | Wrong | Unanswered | Marked high | High but wrong | Answer found on cited page | Cost / task | p50 s | p95 s | Failed | Missing |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| baseline | none | 47 | 0.30 | 41% | 6% | 53% | 0% | 0% | – | $0.000 | 2.4 | 4.9 | 0 | 0 |
| exa | low | 47 | 0.98 | 99% | 1% | 0% | 99% | 1% | 83% | $0.025 | 6.1 | 13.2 | 0 | 0 |
| linkup | low | 47 | 0.84 | 82% | 3% | 15% | 58% | 2% | 98% | $0.014 | 14.8 | 25.5 | 0 | 0 |
| exa | medium | 47 | 0.99 | 99% | 1% | 0% | 99% | 1% | 97% | $0.100 | 18.6 | 53.6 | 0 | 0 |
| linkup | medium | 47 | 0.87 | 89% | 4% | 7% | 84% | 2% | 98% | $0.055 | 23.0 | 46.5 | 0 | 0 |
| exa | high | 11 | 0.99 | 98% | 2% | 0% | 100% | 2% | 88% | $0.500 | 13.3 | 20.7 | 0 | 0 |
| linkup | high | 11 | 0.92 | 94% | 2% | 4% | 92% | 2% | 100% | $0.104 | 44.0 | 79.7 | 0 | 0 |
| exa-r2 | low | 9 | 0.98 | 94% | 6% | 0% | 94% | 6% | 72% | $0.025 | 2.8 | 5.7 | 0 | 0 |
| exa-r3 | low | 9 | 0.99 | 97% | 3% | 0% | 97% | 3% | 75% | $0.025 | 2.7 | 5.4 | 0 | 0 |
| linkup-r2 | low | 9 | 0.71 | 76% | 0% | 24% | 44% | 0% | 95% | $0.013 | 11.7 | 26.5 | 0 | 0 |
| linkup-r3 | low | 9 | 0.85 | 85% | 0% | 15% | 39% | 0% | 92% | $0.012 | 9.9 | 20.2 | 0 | 0 |
| linkup-v2 | low | 47 | 0.88 | 88% | 3% | 10% | 57% | 3% | – | $0.014 | 15.9 | 29.8 | 0 | 0 |
| swap | low | 47 | 0.89 | 88% | 3% | 10% | 64% | 1% | 99% | $0.014 | 9.8 | 18.2 | 0 | 0 |
| linkup-no-checks | medium | 23 | 0.95 | 99% | 1% | 0% | 88% | 1% | 100% | $0.056 | 22.5 | 38.0 | 0 | 0 |
| linkup-no-official | medium | 23 | 0.96 | 96% | 2% | 2% | 75% | 1% | 99% | $0.061 | 25.8 | 46.9 | 0 | 0 |
| linkup-no-packing | medium | 23 | 0.95 | 90% | 0% | 10% | 80% | 0% | 96% | $0.064 | 23.4 | 63.6 | 0 | 0 |
| linkup-v2 | medium | 47 | 0.92 | 97% | 1% | 2% | 82% | 1% | – | $0.052 | 22.9 | 48.5 | 0 | 0 |

**Paired differences, Linkup minus Exa (task score, 95% bootstrap interval):**

- low: -0.14 [-0.23, -0.05] over 47 shared tasks
- medium: -0.12 [-0.19, -0.06] over 47 shared tasks
- high: -0.06 [-0.17, +0.01] over 11 shared tasks

**Same-query index test** (known answer anywhere in the top 10 results):

| Engine | Answers found | Median seconds | Median characters | Cost / query |
| - | - | - | - | - |
| linkup | 203/214 | 1.88 | 12654 | $0.0050 |
| exa | 213/214 | 0.25 | 13311 | $0.0040 |

**Accepted measures** (definitions and sources in `research/benchmarks.md`):

| System | Effort | Correct when it answered | F-score | Net score | Wrong when it did not know | Cost per score point |
| - | - | - | - | - | - | - |
| exa | low | 99% | 0.99 | +98 | 100% | $0.025 |
| exa | medium | 99% | 0.99 | +97 | 100% | $0.101 |
| exa | high | 98% | 0.98 | +96 | 100% | $0.506 |
| linkup | low | 97% | 0.89 | +79 | 16% | $0.017 |
| linkup | medium | 96% | 0.93 | +86 | 36% | $0.063 |
| linkup | high | 98% | 0.96 | +92 | 33% | $0.112 |

**By group** (mean task score; the prediction was written before any run):

| Group | Predicted edge | Linkup low | Exa low | Linkup medium | Exa medium | Ahead at low | Ahead at medium |
| - | - | - | - | - | - | - | - |
| people | Linkup | 0.86 | 1.00 | 0.97 | 0.95 | Exa | Even |
| registry | Linkup | 0.92 | 1.00 | 0.88 | 1.00 | Exa | Exa |
| filings | Exa | 0.88 | 0.88 | 1.00 | 1.00 | Even | Even |
| lists | Exa | 0.67 | 1.00 | 0.82 | 1.00 | Exa | Exa |
| enrich | Even | 0.75 | 1.00 | 0.84 | 1.00 | Exa | Exa |
| traps | Even | 1.00 | 1.00 | 0.71 | 1.00 | Even | Exa |

**Repeat runs** (the same task run three times at low; how far the task score moved):

- linkup: 4 of 10 tasks changed score between runs; mean spread 0.28, largest 1.00
- exa: 2 of 10 tasks changed score between runs; mean spread 0.02, largest 0.12

**Search swap** (our agent with Exa's search in place of Linkup's, low effort; a system check, not an index comparison):

- our agent on Linkup search 0.84, the same agent on Exa search 0.89, Exa Agent 0.98
- swap minus ours: +0.05 [-0.05, +0.14] over 47 tasks

**One feature off** (medium effort, same tasks; a negative difference means the feature helps):

| Version | Tasks | Score | Full agent on the same tasks | Difference (95% interval) | Cost / task |
| - | - | - | - | - | - |
| linkup-no-checks | 23 | 0.95 | 0.93 | +0.02 [-0.04, +0.07] | $0.056 |
| linkup-no-official | 23 | 0.96 | 0.93 | +0.03 [+0.00, +0.06] | $0.061 |
| linkup-no-packing | 23 | 0.95 | 0.93 | +0.01 [-0.03, +0.06] | $0.064 |

**Why fields were lost** (fields where the two agents' marks differ; ours observed from the trace, Exa's inferred):

| System | Retrieval | Reading | Reasoning | Harness |
| - | - | - | - | - |
| exa | 0 | 0 | 6 | 0 |
| linkup | 16 | 20 | 38 | 0 |

**Per task** (c correct, w wrong, u unanswered, l list score):

| Task | baseline none | exa low | linkup low | exa medium | linkup medium | exa high | linkup high | exa-r2 low | exa-r3 low | linkup-r2 low | linkup-r3 low | linkup-v2 low | swap low | linkup-no-checks medium | linkup-no-official medium | linkup-no-packing medium | linkup-v2 medium |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| h-people-01 | uuuuuuuu | cccccccc | cccccccc | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  | cccccccc | cccccccc | cccccccc | cccccccw | cccccccu | cccccccc |
| h-people-02 | uuuuuuuu | cccccccc | ccccuuuu | cwcccccc | cccccccc |  |  | cccccccw | cccccccw | ccuuuucc | cccccccc | cccccccc | cccccccc |  |  |  | cccccccc |
| h-people-03 | uuuuuuuu | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  |  | cccccccc | cccccccc |  |  |  | cccccccc |
| h-people-04 | uuuuuuuu | cccccccc | cccccccc | ccccccww | cccccccc | cccwcccc | cccccccc |  |  |  |  | cccccccc | ccccccuc | cccccccc | cccccccc | cccccccc | cccccccc |
| h-people-05 | uuuuuuuu | cccccccc | cccwuucc | cccccccc | cccccucc |  |  |  |  |  |  | cccccccc | cccwwccc |  |  |  | ccwccccc |
| h-people-06 | uuuuuuuu | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  |  | ccccuccc | cccccccc |  |  |  | cccccccc |
| h-people-07 | uuuuuuuu | cccccccc | cccccccc | cccccccc | cccccccc |  |  |  |  |  |  | cccwcccc | cccccccc | cccccccc | cccccccc | cucccccc | cccccccc |
| h-people-08 | uuuuuuuu | cccccccc | ccuucccc | cccccccc | cccucccc |  |  |  |  |  |  | cccccccc | cccccccc | cccccccc | cccccccc | cccccccc | cccucccc |
| h-registry-01 | uuu | ccc | ccc | ccc | ccc | ccc | ccc |  |  |  |  | ccc | ccc | ccc | ccc | ccc | ccc |
| h-registry-02 | uuu | ccc | ccc | ccc | ccc |  |  |  |  |  |  | ccc | ccc | ccc | ccc | ccc | ccc |
| h-registry-03 | uuu | ccc | ccw | ccc | ccw |  |  |  |  |  |  | ccu | ccc |  |  |  | ccw |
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
| h-enrich-02 | ccwcuccccccc | cccccccccccc | cucccucccccc | cccccccccccc | ucccucuccccc | cccccccccccc | ccccuccccccc |  |  |  |  | wcccuccccccc | cwccucccccuc | cccccccccccc | ccccccuccccc | ccccccccccuu | cccccccccccc |
| h-enrich-03 | ucucucuwucuc | cccccccccccc | ccccccccccuc | cccccccccccc | ucucccccucuc |  |  |  |  |  |  | cccccccccccc | ccuuccccucuc |  |  |  | cccccccccccc |
| h-enrich-04 | wccccccccccc | cccccccccccc | cccccccccccc | cccccccccccc | cccccccccccc |  |  | ccwccccccccc | cccccccccccc | cccucccccccc | cccucucucucc | cccccccucucc | uccccccuccuc | cccccccccccc | cccccccccccc | ccccccccccuu | cccccccccccc |
| h-enrich-05 | ccwcccwccccc | cccccccccccc | ccccuccccccc | cccccccccccc | cccccccccwuc |  |  |  |  |  |  | cccccccccccc | cccccccuuuuu |  |  |  | cccccccccccc |
| h-enrich-06 | wcuccccccccc | cccccccccccc | ccccuuccuccu | cccccccccccc | ccccccccuccc | cccccccccccc | ccccccccuccc |  |  |  |  | ccuuuucucwcu | cccccccccccc | cccccccccccc | cccccccccccc | ccccccccuccc | cccccccccccc |
| h-enrich-07 | ucucucucucuc | cccccccccccc | cccucucucucu | cccccccccccc | cccccccccccc |  |  |  |  |  |  | cccucucucucu | cccccccccwcc |  |  |  | uccccccccccc |
| h-enrich-08 | ccccccwccccw | cccccccccccc | ccccuwccwccw | cccccccccccc | uccccccccccw |  |  |  |  |  |  | cccccwcccccc | cwcccccccucc |  |  |  | cccccccccccw |
| h-traps-01 | wu | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc | cc |
| h-traps-02 | uu | cc | cc | cc | cc |  |  |  |  |  |  | cc | cc |  |  |  | cc |
| h-traps-03 | u | c | c | c | w |  |  |  |  |  |  | u | w |  |  |  | u |
| h-traps-04 | u | c | c | c | w |  |  | c | c | u | u | c | u |  |  |  | u |
| h-traps-05 | c | c | c | c | c |  |  | c | c | c | c | c | c | c | c | c | c |
| h-traps-06 | c | c | c | c | c |  |  |  |  |  |  | w | c |  |  |  | c |
| h-traps-07 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| h-traps-08 | c | c | c | c | c |  |  | c | c | c | c | c | c | c | c | c | c |
