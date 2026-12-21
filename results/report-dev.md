# Results (8 tasks: dev 8)

| System | Effort | Tasks | Task score | Correct | Wrong | Unanswered | Marked high | High but wrong | Citations supported | Cost / task | p50 s | p95 s | Failed | Missing |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| baseline | none | 8 | 0.12 | 9% | 4% | 87% | 0% | 0% | – | $0.000 | 2.1 | 5.5 | 0 | 2 |
| exa | low | 8 | 0.88 | 90% | 10% | 0% | 100% | 10% | – | $0.025 | 3.4 | 7.1 | 0 | 0 |
| linkup | low | 8 | 0.84 | 76% | 0% | 24% | 62% | 0% | – | $0.013 | 14.1 | 22.5 | 0 | 0 |
| exa | medium | 8 | 1.00 | 100% | 0% | 0% | 100% | 0% | – | $0.100 | 12.2 | 72.0 | 0 | 0 |
| linkup | medium | 8 | 0.92 | 95% | 0% | 5% | 90% | 0% | – | $0.049 | 22.5 | 51.3 | 0 | 0 |
| exa | high | 8 | 0.25 | 0% | 0% | 100% | 0% | 0% | – | $0.125 | 0.0 | 13.7 | 0 | 6 |
| linkup | high | 8 | 0.98 | 100% | 0% | 0% | 100% | 0% | – | $0.068 | 26.6 | 66.2 | 0 | 0 |
| linkup-v2 | low | 8 | 0.91 | 86% | 0% | 14% | 94% | 0% | – | $0.013 | 15.2 | 31.6 | 0 | 0 |
| swap | low | 8 | 0.12 | 9% | 0% | 91% | 100% | 0% | – | $0.001 | 0.0 | 7.1 | 0 | 7 |
| linkup-no-packing | medium | 8 | 0.06 | 4% | 0% | 96% | 100% | 0% | – | $0.007 | 0.0 | 24.2 | 0 | 7 |
| linkup-v2 | medium | 8 | 0.94 | 95% | 0% | 5% | 100% | 0% | – | $0.030 | 15.9 | 29.6 | 0 | 0 |

**Paired differences, Linkup minus Exa (task score, 95% bootstrap interval):**

- low: -0.04 [-0.23, +0.15] over 8 shared tasks
- medium: -0.08 [-0.20, +0.00] over 8 shared tasks
- high: +0.73 [+0.36, +1.00] over 8 shared tasks

**Same-query index test** (known answer anywhere in the top 10 results):

| Engine | Answers found | Median seconds | Median characters | Cost / query |
| - | - | - | - | - |
| linkup | 12/21 | 1.63 | 10598 | $0.0050 |
| exa | 15/21 | 0.24 | 6364 | $0.0040 |

**Accepted measures** (definitions and sources in `research/benchmarks.md`):

| System | Effort | Correct when it answered | F-score | Net score | Wrong when it did not know | Cost per score point |
| - | - | - | - | - | - | - |
| exa | low | 90% | 0.90 | +81 | 100% | $0.029 |
| exa | medium | 100% | 1.00 | +100 | 0% | $0.100 |
| exa | high | 0% | 0.00 | +0 | 0% | $0.500 |
| linkup | low | 100% | 0.86 | +76 | 0% | $0.015 |
| linkup | medium | 100% | 0.98 | +95 | 0% | $0.053 |
| linkup | high | 100% | 1.00 | +100 | 0% | $0.069 |

**By group** (mean task score; the prediction was written before any run):

| Group | Predicted edge | Linkup low | Exa low | Linkup medium | Exa medium | Ahead at low | Ahead at medium |
| - | - | - | - | - | - | - | - |
| people | Linkup | 0.83 | 0.67 | 1.00 | 1.00 | Linkup | Even |
| filings | Exa | 1.00 | 1.00 | 1.00 | 1.00 | Even | Even |
| lists | Exa | 1.00 | 1.00 | 0.94 | 1.00 | Even | Exa |
| traps | Even | 0.50 | 1.00 | 0.50 | 1.00 | Exa | Exa |
| enrichment | – | 0.70 | 1.00 | 1.00 | 1.00 | Exa | Even |

**Search swap** (our agent with Exa's search in place of Linkup's, low effort; a system check, not an index comparison):

- our agent on Linkup search 0.84, the same agent on Exa search 0.12, Exa Agent 0.88
- swap minus ours: -0.71 [-1.00, -0.31] over 8 tasks

**One feature off** (medium effort, same tasks; a negative difference means the feature helps):

| Version | Tasks | Score | Full agent on the same tasks | Difference (95% interval) | Cost / task |
| - | - | - | - | - | - |
| linkup-no-packing | 8 | 0.06 | 0.92 | -0.86 [-0.98, -0.69] | $0.007 |

**Why fields were lost** (fields where the two agents' marks differ; ours observed from the trace, Exa's inferred):

| System | Retrieval | Reading | Reasoning | Harness |
| - | - | - | - | - |
| exa | 0 | 0 | 2 | 21 |
| linkup | 0 | 4 | 4 | 0 |

**Per task** (c correct, w wrong, u unanswered, l list score):

| Task | baseline none | exa low | linkup low | exa medium | linkup medium | exa high | linkup high | linkup-v2 low | swap low | linkup-no-packing medium | linkup-v2 medium |
| - | - | - | - | - | - | - | - | - | - | - | - |
| dev-humke | uu | ww | cu | cc | cc | uu | cc | cc | cc | cu | cc |
| dev-mills | uu | cc | cc | cc | cc | uu | cc | cc | uu | uu | cc |
| dev-cates | uu | cc | cc | cc | cc | uu | cc | cc | uu | uu | cc |
| dev-executives | wuuuuuuuuu | cccccccccc | ucucccuccc | cccccccccc | cccccccccc | uuuuuuuuuu | cccccccccc | ccccccuucc | uuuuuuuuuu | uuuuuuuuuu | cccccccccc |
| dev-ecb | cc | cc | cu | cc | cu | uu | cc | cu | uu | uu | cu |
| dev-braze | uuu | ccc | ccc | ccc | ccc | uuu | ccc | ccc | uuu | uuu | ccc |
| dev-python315 | u | l | l | l | l | l | l | l | u | u | l |
| dev-ecb-board | u | l | l | l | l | l | l | l | u | u | l |
