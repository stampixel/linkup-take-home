# Test of version 2

Written after the first benchmark and before any version 2 code or any new task. The first result stands unchanged: it
belongs to the tag `benchmarked-agent`.

Version 2 changes the agent in two ways: it gives its best-supported answer, marked low confidence, where version 1 left a
blank; and it reads a whole list from its official page. It also has the two bug fixes made after the first benchmark.

## Test A: the same 48 tasks

Version 2 runs once at low and once at medium on `tasks/headline.jsonl`. Exa Agent is not run again: its saved results are
used. The answer key is used both as frozen and with the corrections already logged. These tasks showed us the problems, so
this test favours version 2. It is reported as "after fixes, same tasks", never as the headline.

## Test B: 12 new tasks

Two tasks from each of the six groups, chosen by the rules in PROTOCOL.md, with these draws:

- people: the next qualifying releases, for eight people not used before. One task of four people each.
- registry: one French and one German company, the next in the original draws that qualify.
- filings: the next two companies in the original draw.
- lists: one software release series and one award or competition (kinds drawn with seed 8).
- enrich: one task of six companies from the DAX and one from the FTSE 100 (indexes drawn with seed 8), companies not used before.
- traps: one question with no public answer and one stale fact (kinds drawn with seed 8).

People who collect tasks and answers are not told what version 2 changes. Both agents run once at low and once at medium.
Tasks and answers are committed before the runs. Version 2 is frozen (tag `v2-agent`) before it sees any of these tasks.

Everything else (marking, scores, no reruns, intervals) is as in PROTOCOL.md. Twelve tasks can only show a large difference.
Results are reported whichever way they come out.

Added before any run on the new tasks: version 1 (tag `benchmarked-agent`) also runs once at low and medium on Test B, so the
two versions can be compared on tasks neither was tuned on. One company in the enrichment tasks, Deutsche Telekom, was also in
a register question of the first benchmark, with different facts asked.
