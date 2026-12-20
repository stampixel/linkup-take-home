# Results (8 tasks: dev 8)

| System | Effort | Tasks | Task score | Correct | Wrong | Unanswered | Marked high | High but wrong | Citations supported | Cost / task | p50 s | p95 s | Failed | Missing |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| baseline | none | 8 | 0.12 | 9% | 4% | 87% | 0% | 0% | – | $0.000 | 2.2 | 5.5 | 0 | 2 |
| exa | low | 8 | 0.88 | 90% | 10% | 0% | 100% | 10% | 100% | $0.025 | 3.4 | 7.1 | 0 | 0 |
| linkup | low | 8 | 0.84 | 76% | 0% | 24% | 62% | 0% | 100% | $0.013 | 15.5 | 22.5 | 0 | 0 |
| exa | medium | 8 | 1.00 | 100% | 0% | 0% | 100% | 0% | 100% | $0.100 | 15.3 | 72.0 | 0 | 0 |
| linkup | medium | 8 | 0.92 | 95% | 0% | 5% | 90% | 0% | 95% | $0.049 | 31.0 | 51.3 | 0 | 0 |
| exa | high | 8 | 0.25 | 0% | 0% | 100% | 0% | 0% | – | $0.125 | 0.0 | 13.7 | 0 | 6 |
| linkup | high | 8 | 0.98 | 100% | 0% | 0% | 100% | 0% | 90% | $0.068 | 30.2 | 66.2 | 0 | 0 |

**Paired differences, Linkup minus Exa (task score, 95% bootstrap interval):**

- low: -0.04 [-0.23, +0.15] over 8 shared tasks
- medium: -0.08 [-0.20, +0.00] over 8 shared tasks
- high: +0.73 [+0.36, +1.00] over 8 shared tasks

**Same-query index test** (known answer anywhere in the top 10 results):

| Engine | Answers found | Median seconds | Median characters | Cost / query |
| - | - | - | - | - |
| linkup | 12/21 | 1.63 | 10598 | $0.0050 |
| exa | 15/21 | 0.24 | 6364 | $0.0040 |

**Per task** (c correct, w wrong, u unanswered):

| Task | baseline none | exa low | linkup low | exa medium | linkup medium | exa high | linkup high |
| - | - | - | - | - | - | - | - |
| dev-humke | uu | ww | cu | cc | cc | uu | cc |
| dev-mills | uu | cc | cc | cc | cc | uu | cc |
| dev-cates | uu | cc | cc | cc | cc | uu | cc |
| dev-executives | wuuuuuuuuu | cccccccccc | ucucccuccc | cccccccccc | cccccccccc | uuuuuuuuuu | cccccccccc |
| dev-ecb | cc | cc | cu | cc | cu | uu | cc |
| dev-braze | uuu | ccc | ccc | ccc | ccc | uuu | ccc |
| dev-python315 | u | l | l | l | l | l | l |
| dev-ecb-board | u | l | l | l | l | l | l |
