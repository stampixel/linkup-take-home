# Benchmark protocol

Frozen on 20 December 2026, before any headline task was written. Anything changed after this commit is listed in the
README under "Corrections", with the reason.

## What is compared

Linkup Agent (this repo) against Exa Agent (direct API), at the same effort level, on the same query, output schema
and input rows. Effort levels map one to one: low, medium, high. Both are charged at list price.

## Task sets

| Set | Size | Use |
| - | - | - |
| Practice (`tasks/dev.jsonl`) | 8 | Tuning only. Never part of a reported result |
| Linkup's samples (`tasks/samples.jsonl`) | 30 | Reported separately at low effort. We had already studied them |
| Headline (`tasks/headline.jsonl`) | 48 | The result |

The headline set has six groups of eight tasks. The prediction for each group was written here before any run.

| Group | What a task asks | Predicted edge |
| - | - | - |
| `people` | Where four named people work now and their title, each of whom changed employer recently | Linkup |
| `registry` | Official register facts about one French or German company | Linkup |
| `filings` | Two figures from a company's latest quarterly report | Exa |
| `lists` | A complete list of at most 12 items with one extra field each | Exa |
| `enrich` | Six company rows, two fields to fill in each | Even |
| `traps` | A question with a catch: a stale fact, someone appointed but not started, a false premise, or no public answer | Even |

## How tasks are chosen

Selection is mechanical wherever a population exists, so that no task is picked because one agent is known to do well
or badly on it. Random draws use Python's `random.Random(7)` over the alphabetically sorted population. Neither agent,
nor Linkup's or Exa's search, is used to choose tasks or to find answers.

- **people.** Population: press releases on Business Wire, PR Newswire or GlobeNewswire, or a company's own newsroom,
  dated 21 October to 19 December 2026, announcing that a named person joined the company from a different employer
  in a role at vice-president level or above. Take releases in the order a general web search for such
  announcements returns them. Excluded: internal promotions, board-only seats, start dates after 19 December 2026,
  people whose name is shared with a better-known person, and releases that do not name the previous employer.
  Each task lists four people with their previous employer. Asked: current employer and current job title.
- **registry.** Four French companies drawn from the French Tech Next40/120 list, and four German companies drawn
  from the TecDAX constituents. French fields: SIREN number, postal code of the registered office, date the company
  was created. German fields: register court, register number, city of the registered seat. A company is skipped if
  the official record cannot be opened.
- **filings.** Eight companies drawn from the Nasdaq-100 constituents. Asked: total revenue and net income (GAAP)
  for the most recent fiscal quarter reported on or before 30 November 2026, in US dollars. A company is skipped if
  it does not report in US dollars.
- **lists.** Lists of at most 12 items where one official page gives the complete, current answer, and where the
  list changed during 2026. Two each from: company boards or executive committees, software release series, public
  bodies, and awards or competitions. One extra field per item.
- **enrich.** Eight tasks of six companies each, drawn two tasks apiece from the S&P 500, FTSE 100, DAX and CAC 40
  constituents. Asked for each: the chief executive's name and the city of the head office.
- **traps.** Two of each kind: a role that changed hands since 1 June 2026; a successor announced whose start date
  is after 20 December 2026 (the answer is the person in the role today); a question whose premise is false; a
  question with no public answer. For the last two kinds the answer is "there isn't one".

## Answers

- Every answer comes from a primary source: the company's or body's own page, an official register, a regulator's
  filing, or the issuer's press release. Wikipedia and news stories are not answers; they may be used only to find
  the primary page.
- Each answer is stored with its URL, the sentence or table row that states it, and the date it was checked.
- `bench gold` re-opens every source and checks that the stored quote is on the page and states the value. It is run
  when tasks are written and again on the day of the scored runs.
- Claude collects the answers, runs our agent, and judges text answers. Thirty answers and thirty judge decisions are
  spot-checked by a person, and the agreement rates are published.
- An answer found to be wrong after the runs is corrected in the open: the old value, the new value and the reason go
  in the README.

## Marking a field

- **Numbers**: correct within 1%. A single number in the answer is compared by rule; anything else goes to the judge.
- **Dates**: correct only on the exact day.
- **Identifiers** (register numbers, version numbers): correct only if identical, ignoring spaces and punctuation.
- **Names and other text**: the same words (a single letter may stand for a middle name) is correct by rule. Every
  other case goes to a model judge, which sees the question, the field, the known answer and the value, and never
  which system wrote it. Judge decisions are cached and committed.
- **"There isn't one"**: where the known answer is null, an explicit `null` is correct and any value is wrong. Such
  fields always allow null in the schema, so both agents can give it.
- **Blank answers**: `null`, an empty string, an empty list, or a field missing from the output counts as unanswered
  where a real answer exists.
- **Rows**: enrichment rows are matched by the input fields, not by position. List rows are matched by their name
  field, first by rule and then by the judge.
- **Fields copied from the input** are not scored.

## Scores

- **Task score** (the headline): the share of a task's scored fields that are correct. For a list: F1 over cells,
  where every cell of an unmatched or extra row counts against precision or recall. Every task counts equally.
- Also reported per system and effort: share correct, wrong and unanswered; share of fields marked "high"
  confidence and how many of those are wrong; citation support (the cited page states the value); cost per task at
  list price; median and 95th-percentile time.
- Differences are paired by task, with a 95% interval from 2,000 bootstrap resamples of tasks (seed 7).
- Low and medium are reported side by side. Neither is chosen as "the" result afterwards. High is a separate, smaller
  table.

## Runs

- Every (system, effort, task) is run once. A run is repeated only if the request was refused or never arrived, so
  that no run existed. A run that started and failed, timed out or returned nothing scores zero.
- A task with no stored run scores zero and is counted as missing.
- Subsets are drawn with seed 7 and committed with the tasks, before any scored run: 12 tasks for high effort (two
  per group), 24 for the feature-off runs (four per group), and 10 for the repeat runs.
- Other systems, each answering one question:
  - the same plain query sent to both search APIs (top 10 results): which index holds the answer?
  - our agent with Exa's search in place of Linkup's (low): how much of a gap the harness explains. This changes
    more than the index, so it is reported as a system check, not as an index comparison;
  - the model with no search: how much is memory?
  - our agent with one feature off, three versions (medium): which harness change is worth most?
  - ten tasks run three times at low on both agents: how much results move by chance.

## What could favour us, stated up front

- We wrote the tasks, the answers, the scorer and one of the two agents, and the same model family runs our agent
  and the judge.
- Our agent returns one citation per field; Exa often cites per row. Citation granularity is reported separately
  from citation support for that reason.
- The practice tasks shaped our agent. They are never scored.
