# Linkup Agent

A research agent that can only reach the web through Linkup's `/search` and `/fetch`. We tested it against Exa Agent on 48
research tasks.

Exa Agent scored higher at every effort level. Ours cost less, and at low and high effort its sources held up better.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="results/charts/score-and-cost-dark.svg">
  <img alt="Score, ours then Exa's: low 0.81 and 0.91, medium 0.84 and 0.95, high 0.83 and 0.90. Cost per task: low $0.014 and $0.025, medium $0.055 and $0.10, high $0.10 and $0.50." src="results/charts/score-and-cost-light.svg">
</picture>

The score is the average share of a task's answers that were right. Low and medium cover all 48 tasks, and high covers 12 of
them. The gap at low and medium is 0.11, which is unlikely to be luck. The gap at high could be. With no search at all, the
model scores 0.31.

After the runs we found ten mistakes in our own answer key. The chart uses the original key, which is kinder to us. With the
mistakes fixed, Exa's lead grows at low effort (0.98 to 0.84) and medium (0.99 to 0.87), and stays about the same at high
(0.99 to 0.92).

These are the results for the first version of our agent. We then fixed what went wrong and [tested again](#version-2-did-fixing-these-things-help).
Version 2 did better on the same 48 tasks but not on 12 new ones, and Exa Agent stayed ahead on both.

<details>
<summary>The same results as a table</summary>

| Effort | Tasks | Our score | Exa's score | Gap (95% interval) | With answer-key fixes, ours / Exa | Our cost | Exa's cost | Our time | Exa's time |
| - | - | - | - | - | - | - | - | - | - |
| Low | 48 | 0.81 | 0.91 | −0.11 (−0.20 to −0.01) | 0.84 / 0.98 | $0.014 | $0.025 | 15 s | 6 s |
| Medium | 48 | 0.84 | 0.95 | −0.11 (−0.20 to −0.02) | 0.87 / 0.99 | $0.055 | $0.100 | 23 s | 19 s |
| High | 12 | 0.83 | 0.90 | −0.07 (−0.17 to +0.00) | 0.92 / 0.99 | $0.104 | $0.500 | 44 s | 13 s |

</details>

For the interactive version, clone the repo and open `results/charts/index.html`.

## Try it in 5 minutes

You need Python 3.11 or newer, [uv](https://docs.astral.sh/uv/), a [Linkup key](https://app.linkup.so) and an Anthropic key.

```bash
git clone https://github.com/stampixel/linkup-take-home && cd linkup-take-home
uv sync
cp .env.example .env        # then fill in LINKUP_API_KEY and ANTHROPIC_API_KEY
uv run linkup-agent run "Who is the current CEO of Datadog and where is it based?" --effort low
```

The first answer takes 10 to 20 seconds and costs about $0.01. You can also ask for a fixed output format, or give it rows to
fill in:

```bash
uv run linkup-agent run "Where does Joey Humke work now, and what is his job title?" --schema examples/employer.schema.json
uv run linkup-agent run "Find who holds each role now and since when." --effort medium \
  --schema examples/executives.schema.json --data examples/executives.data.json
```

From Python:

```python
from linkup_agent import run
result = await run("...", effort="medium", output_schema={...}, input={"data": [...]})
result.to_dict()
```

Each answer the agent finds comes with a link, the exact quote and a confidence label. A field it can't fill lists the pages
it read instead, and a field copied from your rows is marked as yours. Each run also saves a log of every search, page and
model call, with the tokens, cost and time.

## How it works

```mermaid
flowchart TD
    Q["Your question"] --> P["Plan: list the facts to find"]
    P --> S["Linkup /search<br/>several questions at once"]
    S --> R["Read the results and copy quotes"]
    F["Linkup /fetch<br/>open a page"] --> R
    R --> C{"Is the quote on the page,<br/>and does it contain the answer?"}
    C -- no --> X["Throw it out"]
    C -- yes --> T[("Table of evidence:<br/>answer, quote, link, date")]
    T --> J{"Is anything missing, outdated<br/>or disputed?"}
    J -- "yes, and there is budget left" --> N["Decide what to look for next"]
    N --> S
    N --> F
    J -- "no, or the limit is reached" --> A["Answer with a link, quote<br/>and confidence for each fact"]
```

The model plans, searches and reads. Plain code checks the quotes, weighs the evidence and enforces the limits.

The agent keeps a table of the facts it needs. For each one it stores what a page said, the quote, the link and the date.

1. It lists the facts to find and searches for them, often several at once.
2. It copies quotes from the results. A quote is thrown out unless it appears word for word on the page and contains the answer.
3. It weighs the evidence. Official and newer sources count for more, and someone who has left a job is ruled out.
4. It searches again for anything missing or disputed, until it is done or reaches its limit.

For a list, it also looks for the official page and reads the whole list from there.

These are real runs, step by step, with what the agent searched, kept, threw out and spent:

- [A quick answer with a catch](examples/runs/1-quick-answer.md): one search, 8 seconds
- [Filling in a table of people](examples/runs/2-filling-in-rows.md): four people in one search
- [Finding a complete list](examples/runs/3-a-list.md): reading it from the official page
- [A run that failed](examples/runs/4-a-failure.md): it found the right answer and left it blank (fixed since)

To see one of your own runs this way, use `uv run python -m bench.walkthrough runs/<run-id>`.

Low effort can spend up to $0.025 per task, medium $0.10 and high $0.50. High effort also works in parallel and tries to
disprove its own answers.

## What we found

### Results by type of task

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="results/charts/task-types-dark.svg">
  <img alt="Score by type of task, ours then Exa's. Low effort: job changes 0.86 and 1.00, registers 0.83 and 0.88, filings 0.88 and 0.88, lists 0.67 and 1.00, filling in rows 0.74 and 0.99, trap questions 0.88 and 0.75. Medium effort: 0.97 and 0.95, 0.79 and 1.00, 1.00 and 1.00, 0.82 and 1.00, 0.83 and 1.00, 0.62 and 0.75." src="results/charts/task-types-light.svg">
</picture>

Before the scored runs, we predicted we would win on job changes and on French and German company registers. We lost on
registers, and on job changes the best we managed was a near tie at medium effort. There are only eight tasks of each type,
so small gaps mean little.

Trap questions have a catch, such as a new CEO who has been named but hasn't started. Our lead there at low effort came from
mistakes in our own answer key, so we don't count it as a win.

On Linkup's own 30 sample tasks, at low effort, Exa Agent scored 0.94 and ours 0.83.

### Why we lost points

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="results/charts/why-we-lost-dark.svg">
  <img alt="Share of the points we lost, by cause. Low effort: search never found it 45%, a page had it and we missed it 21%, we had it and didn't use it 34%. Medium effort: 6%, 12% and 82%." src="results/charts/why-we-lost-light.svg">
</picture>

A script works out each cause from our agent's log, so read these as a good guess, not a diagnosis. At low effort, the
biggest cause was that our searches never turned up the answer. At medium effort, search was rarely the
problem: 82% of the lost points were answers our agent had already collected and then left out or overruled.

Exa Agent lost far fewer: 6 answers to our 74, counted across all effort levels. In all six the answer was within its reach
and it gave another one.

We also ran our agent with Exa's search in place of Linkup's, at low effort. Its score rose from 0.81 to 0.87, against 0.91
for Exa Agent. That could be luck (the change could be anything from −0.05 to +0.17), and Exa's search also gave our agent
more results each time, 22 against 14. So search may explain part of the gap, but we can't say how much.

### Linkup's search against Exa's

We sent the same question to both search APIs and checked whether the answer appeared in the text of the top 10 results. For a
list, that means every name on it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="results/charts/search-dark.svg">
  <img alt="How often the top 10 results held the answer, Linkup then Exa: all answers 95% and 99.5%, job changes 94% and 100%, French and German registers 88% and 96%, complete lists 50% and 100%, the primary source page itself 33% and 43%." src="results/charts/search-light.svg">
</picture>

Linkup trailed on complete lists, recent job changes and company registers. The two were level on company filings, basic
company facts and trap questions. In these 214 checks, Linkup never found an answer that Exa missed.

A Linkup search took 1.9 seconds and an Exa search 0.25. That compares Linkup's `standard` mode with Exa's `lite` mode.
Linkup's `fast` mode took about 1.2 seconds in our earlier tests.

### The change to the agent that would help most

Reading a whole list from its official page, instead of collecting names from search results. When we built it, the score on
lists rose from 0.67 to 0.89 at low effort and from 0.82 to 0.90 at medium. We shipped it together with other changes, so we
can't be sure it did all of that.

Fixing how the agent reads news about job changes came second. It had taken old articles saying someone "will become" chief
executive as a sign that they hadn't started yet, and left the answer blank.

We built the agent around three features: checks for outdated facts, a preference for official sources, and asking several
questions in one search. Switching each one off made no measurable difference to the score. With the answer-key fixes, the
agent did slightly better without the preference for official sources.

### Version 2: did fixing these things help?

We made both changes, plus a rule to give a best guess instead of a blank, and tested again. All the results above are for
version 1. The agent in this repo is version 2, plus bug fixes from a final outside audit that we haven't scored.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="results/charts/version-2-dark.svg">
  <img alt="Score for our version 1, our version 2 and Exa Agent. The same 48 tasks: low 0.81, 0.85 and 0.91, medium 0.84, 0.87 and 0.95. 12 new tasks: low 0.93, 0.92 and 1.00, medium 0.99, 0.96 and 1.00." src="results/charts/version-2-light.svg">
</picture>

On the same 48 tasks, version 2 did better at a similar cost, but Exa Agent stayed ahead. It got worse on trap questions, from
0.88 to 0.62 at low effort. These tasks showed us what to fix,
so they flatter version 2.

On 12 new tasks that neither version had seen, version 2 did no better than version 1. Version 1 already scored 0.93 and
0.99 there, which left little room to improve, and with 12 tasks a difference this small could be luck. So we can't claim that
version 2 is better in general.

The best-guess rule was never needed in 120 runs. Before testing, we had expected it to help most.

### What Linkup should build next

1. Return the official page for a list, with the whole list in it. On four of our eight lists, Linkup's results were missing
   items that Exa's had.
2. Rank original sources higher, such as the company's own page, its press release or the official register.
3. Make search faster, so an agent can afford more rounds.
4. Put a date on every result. In our runs, 52% of Linkup's results had none, and 47% of Exa's. Without a date, an agent can't tell an old
   job title from a current one.

### Where our agent is the better pick

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="results/charts/citations-and-time-dark.svg">
  <img alt="Cited page backs the answer, ours then Exa's: low 96% and 77%, medium 98% and 95%, high 98% and 82%. Median time per task: low 15 and 6 seconds, medium 23 and 19, high 44 and 13." src="results/charts/citations-and-time-light.svg">
</picture>

It costs about half as much at low and medium effort, and a fifth as much at high. When it cites a page, the page nearly
always backs the answer: a blind check found 96% to 98% did, against 77% to 95% for Exa's. Every answer it gives has its own link and quote, while Exa often gives one link for a whole row.

It is slower, though, and it leaves some answers blank where Exa always gives one.

## How far to trust this

- "Matched effort" means the same level name: low against low. Exa spends about twice as much per task at low and medium and
  five times as much at high, and we let it run longer. Our agent stopped at its own limits in about half of its low and
  medium runs.
- We wrote the tasks, the answers, the scoring and one of the two agents. Claude did much of that work and also judged the
  text answers. We fixed the rules before writing the tasks, and the tasks before running anything, as the git history shows.
- A model from another company re-judged 101 decisions without knowing which agent gave the answer. It agreed on 98.
- Our rules promised that a person would spot-check 30 answers and 30 decisions. The project owner settled two disputed
  names, and Claude checked the rest.
- Luck plays a part. When we ran ten tasks three times, our score changed on five of them and Exa's on three.
- We set the rules for testing version 2 before building it, and wrote the new tasks before running them. Version 1 is tagged
  `benchmarked-agent` and version 2 `v2-agent`.

The full tables, every correction and each place we departed from our own rules are in
[docs/benchmark-details.md](docs/benchmark-details.md).

## Repeat the test

You can re-score the saved runs without any search keys.

```bash
uv run bench score --tasks tasks/headline.jsonl --no-citations               # the scores above, with the saved citation checks
uv run bench score --tasks tasks/headline.jsonl --no-citations --corrected   # with the answer-key fixes
uv run bench gold  --tasks tasks/headline.jsonl               # re-check every answer against its source
uv run python -m bench.v2_report                              # version 1, version 2 and Exa Agent
uv run python -m bench.claim_check                            # does each cited page back its answer?
uv run python -m bench.readme_numbers                         # the other figures above
uv run python -m bench.charts                                 # redraw the charts
uv run pytest -q
```

To run the agent on the tasks again (for the versions we scored, check out `benchmarked-agent` or `v2-agent` first):

```bash
uv run bench run --system linkup --effort low --tasks tasks/headline.jsonl --results my-results
```

Running Exa Agent also needs `EXA_API_KEY` and a file that tracks spending, which the first run tells you how to start. Our Exa runs cost about $19 in total.

| Folder | What is in it |
| - | - |
| `linkup_agent/` | The agent |
| `bench/` | The rules, scoring and charts |
| `tasks/` | The tasks and their sourced answers |
| `results/` | Every answer and run log |
| `research/` | Notes on Exa Agent, Linkup and other benchmarks |
| `docs/` | Benchmark details, design and plans |
| `sessions/` | The Claude Code sessions that built this, with the API key removed. They stop shortly before the final commits |

## Known limits

- It can't fill in an object nested inside a list item, or return a bare list with nothing around it. If you ask for a plain
  list of words, it won't search for more items.
- It can still misread wording about job changes, most of all outside English, and then leave the answer blank.
- If it can't find a required answer, it returns `null` and says so, even if your format doesn't allow `null`.
- Low effort can give different results from one run to the next.

MIT licence.
