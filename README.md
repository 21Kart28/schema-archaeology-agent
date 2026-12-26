# schema-archaeology-agent

[![tests](https://github.com/21Kart28/schema-archaeology-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/21Kart28/schema-archaeology-agent/actions/workflows/ci.yml)

**Point it at a database nobody documented. It works out how the tables connect and which rows are broken, and gives you the query behind every claim.**

[A report from a real run](docs/sample-report.md) · [All results](results/RESULTS.md) · [How the benchmark works](docs/benchmark.md) · [Three tests, each planned before it ran](docs/exam-plan.md) · [The decisions, and what speaks against each](docs/decisions.md) · [Limits](#limits)

**On 44 tables it had never seen, the agent found all 69 relationships and 29 of the 30 planted problems, in three runs out of three with Claude Opus 5.6.** It made three false claims, all in one of the runs. Without tools, in one call, the same model finds about 5 of the problems and makes 7 false claims.

| Two companies' systems merged, 44 tables | Score | Relationships, of 69 | Problems, of 30 | False claims | $ per run |
|---|---|---|---|---|---|
| **Agent**, Opus 5.6 | **0.99** | 69 | 29 | 1.0 | 1.64 |
| **Agent**, Sonnet 5.6 | **0.97** | 68.7 | 28.3 | 4.0 | 0.87 |
| **Agent**, Haiku 5.5 | 0.75 | 54.4 | 11.4 | 10.4 | 0.04 |
| One call, no tools, Opus 5.6 | 0.80 | 64.7 | 5.3 | 7.0 | 0.35 |
| One call, no tools, Sonnet 5.6 | 0.80 | 65 | 6.3 | 7.0 | 0.16 |
| Data profiler, no LLM | 0.56 | 46 | 7 | 37 | - |

The database was made for this repo and is newer than the models, so none of them can remember it. It was made with Claude's help, and every model tested is a Claude model ([limits](#limits)). Each LLM row is the mean of 3 runs, 5 for Haiku ([ranges](#what-the-results-say)). The score is Verified F1: how much of the truth a system found, marked down for what it made up. 1.00 is everything found and nothing invented.

On a second made-up database (28 tables) that it had never seen, the agent with Sonnet 5.6 found 203 of 204 relationships and problems over three runs and made no false claim (F1 0.993 to 1.000).

On real public data that nobody planted anything in ([OurAirports](https://ourairports.com/data/), 6 tables, up to 86,601 rows), one run with Opus 5.6 found all 9 references that the owners document. It also reported 22 problems, among them 9 closed airports that still list scheduled flights and a Florida airport with coordinates in the Falkland Islands ([its report](docs/sample-report.md)). No person has checked all 22, so none is counted as right.

![A recorded run on the replay site: the agent's reasoning, the query behind its claim, the verifier's answer and the map of 44 tables so far](docs/replay.png)

*A recorded run on that database with Opus 5.6. No foreign keys are declared, so every line on the map is one the agent worked out. It has just found stock balances that aren't the sum of their movements.*

Try it in a minute, without an API key, with Python 3.12 or newer. This runs the profiler, the no-LLM baseline the agent has to beat:

```
git clone https://github.com/21Kart28/schema-archaeology-agent
cd schema-archaeology-agent
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
python scripts/make_heldout.py                          # builds a made-up database of 13 tables
schema-archaeology data/heldout.sqlite profile -o out   # writes out/report.md
```

It prints 19 relationships and 16 issues. By the answer key that is 16 of the 20 relationships, 11 of the 15 planted problems and 7 false claims, like `INVBAL.QTY_OH -> X_AUDIT_LOG.LOG_ID`: a stock count whose values happen to fit a log number. The agent found all 35 and nothing false, in every run with Opus 5.6 and Sonnet 5.6.

And the agent, with a [Claude API key](https://platform.claude.com/) in `ANTHROPIC_API_KEY` and a spending limit:

```
pip install -e ".[agent]"
schema-archaeology data/heldout.sqlite explore -o run --max-usd 2
```

`report.md` has a relationship diagram, every problem found with the SQL that shows it, and each table's columns and keys ([one from a real run](docs/sample-report.md)). On Windows, use `py -m venv .venv` and `.venv\Scripts\activate`.

## How it works

```mermaid
flowchart LR
    M[model] -- "tool call" --> L[agent loop]
    L -- "result as text" --> M
    L --> R[read tools<br>list_tables, describe_table,<br>sample_rows, run_select]
    L --> C[record tools<br>record_relationship,<br>record_issue]
    R --> DB[(database<br>read-only)]
    C --> V{verifier}
    V -- "runs its own query" --> DB
    V -- accepted --> REP[report.json]
    V -- "rejected, with the reason" --> L
```

It's a plain loop on the Anthropic SDK, no agent framework ([`agent.py`](schema_archaeology/agent.py)). The model asks for tool calls, the loop runs them, and it stops when the model calls `finish` or a limit on steps, tokens, seconds or dollars is reached. Only claims made through the two record tools count, nothing is parsed out of prose. Connections are read-only, and every query has a 5 second limit ([`db.py`](schema_archaeology/db.py)).

Every claim goes through a verifier ([`verify.py`](schema_archaeology/verify.py)). For a relationship it runs its own query. For a problem it runs the model's query again and checks that it returns real rows of that table. That shows that the rows exist, not that they're wrong. **So an accepted claim is possible, not proven.** Of the 770 ways to pair a column with a key in the held-out database, it accepts 48, and 20 are real. A pass says more when the values fit no other key: none of the 419 such claims was false, against 189 of the 1,777 that fit five or more ([both counts](results/VERIFIER.md)).

About 1,000 tests cover the tools, the verifier, the scorer and every answer key. CI runs them against Postgres and fails if an answer key or a no-LLM result comes out different ([workflow](.github/workflows/ci.yml)).

## Use it on your database

```
schema-archaeology postgresql://user:password@host/db explore -o run   # or a SQLite file
schema-archaeology data/heldout.sqlite describe ORDHDR                 # also: tables, sample, select
```

- **Give it a role that reads only what you want mapped** ([the role as SQL](docs/least-privilege.md)). What the agent reads goes to the model's provider, and nothing here masks it. A column withheld from the role is refused by the database in every query.
- **A stopped run can go on.** At a limit, on an API error or on Ctrl-C the report is kept, and `explore --resume` goes on from the last whole step ([details](docs/runs.md)). No resumed run has reached the API yet.
- **With Haiku, add `--notes`** ([why](#two-attempts-to-make-it-better)).
- **In Claude Code or Claude Desktop** the same tools and the same verifier run as an MCP server ([setup](docs/mcp.md)).
- **To keep watching afterwards,** `checks` turns the findings into SQL files, and `check` fails only on rows that weren't bad before. On OurAirports it caught a runway whose second heading went from 324.4 to 32 degrees within a month ([that run](docs/checks.md)).

## What the results say

"Two companies merged" is the database from the top. The held-out one is smaller and also made up. Sakila and Chinook are famous sample databases with every name replaced.

<!-- results:start -->
| Verified F1 | Held-out, 13 tables | Two companies merged, 44 tables | Sakila, names removed | Chinook, names removed | $ per held-out run |
|---|---|---|---|---|---|
| Column names only, no LLM | 0.54 | 0.35 | 0.00 | 0.00 | - |
| Data profiler, no LLM | 0.78 | 0.56 | 0.60 | 0.89 | - |
| One call, no tools, Haiku 5.5 | 0.83 (0.81-0.85) | 0.66 (0.63-0.69) | 0.62 (0.57-0.69) | 0.65 (0.60-0.71) | 0.003 |
| One call, no tools, Sonnet 5.6 | 0.88 (0.87-0.91) | 0.80 (0.80-0.82) | 0.83 (0.81-0.86) | 0.81 (0.79-0.82) | 0.06 |
| One call, no tools, Opus 5.6 | 0.75 | 0.80 (0.78-0.81) | 0.85 (0.84-0.86) | 0.74 (0.73-0.76) | 0.08 |
| **Agent**, Haiku 5.5 | 0.91 (0.89-0.92) | 0.75 (0.70-0.79) | 0.69 (0.11-0.90) | 0.87 (0.74-0.92) | 0.01 |
| **Agent**, Sonnet 5.6 | 1.00 | 0.97 (0.96-0.98) | 0.95 (0.94-0.95) | 0.96 (0.92-0.97) | 0.24 |
| **Agent**, Opus 5.6 | 1.00 | 0.99 (0.98-0.99) | 0.92 (0.92-0.93) | 0.97 | 0.49 |

Mean of 3 to 5 runs per model and database, with the lowest and highest where they differ. A dash means not run.

Behind this page are 314 model runs that cost $26.11 together: 233 with Haiku 5.5 ($3.25), 43 with Sonnet 5.6 ($9.74), 38 with Opus 5.6 ($13.12).
<!-- results:end -->

- **The agent wins on the broken rows, not on the relationships.** One call that sees every column and five rows of each table already finds 65 of the 69 relationships in the merged database, but only 5 or 6 of the 30 problems.
- **Tools don't make up for a small model.** On the merged database Haiku 5.5 with tools gets 0.75, no better than the bigger models in one call. Those two score 1.00 on the held-out one and overlap on the merged one, so nothing here says which is better.
- **The verifier hardly matters to the agent.** It turned down 40 of 3,540 claims, and without it Haiku 5.5 scores about the same.

[All results](results/RESULTS.md) · [every miss and false claim with its cause](results/MISSES.md) · [more on these points](docs/benchmark.md#more-on-the-results)

## Why you can believe the numbers

- **Memory is measured.** From the table names alone, Haiku 5.5 names 32 of the 33 relationships of Chinook and Sakila. With every name replaced, a model still says which database it is once it sees the rows, in 53 of 54 runs. So those two columns are an open-book exam. No run recognized a made-up database.
- **What was fitted to the made-up databases is named.** Version 2's prompt was developed on the merged one, the paragraph about notes came from runs on `fresh`, and one check of the profiler was added knowing a held-out problem.
- **No LLM judge.** A relationship has to match exactly, and a problem has to return the right rows, whatever its description says ([scoring](docs/benchmark.md#scoring)). The merged database also has 18 traps that look broken and aren't.

## What it gets wrong

- **What's wrong everywhere.** In Sakila the district and the phone number are blank in every address. No agent run has reported either on its own.
- **What's missing.** No agent run has found the playlists without tracks in Chinook.
- **Coincidences.** Haiku's 0.11 on the renamed Sakila: customer numbers 1 to 599 fit the city numbers 1 to 600, so it claimed that customers are cities. The verifier accepted it.
- **It loses points for not guessing.** Two store references in the renamed Sakila fit almost any key. Opus 5.6 left both out in all three runs. Sonnet 5.6 claimed them and was right, which the data can't have told it.

[More on each](docs/benchmark.md#what-it-gets-wrong)

## On databases nobody planted anything in

The same person wrote the problems, the prompt and the answer key, and no made-up benchmark can fix that. So there's a field test on two public databases whose owners documented the references themselves: OurAirports, from the top of this page, and [nycflights13](https://nycflights13.tidyverse.org/) ([results](results/FIELD.md), [more](docs/benchmark.md#the-field-test)).

On nycflights13 the agent found 3 of 4 references in all seven runs, and **the verifier is to blame for the fourth**: 15% of the tail numbers aren't in the planes table, for a reason the owners explain, and it turns away anything over 5%. That limit is still there. The references prove less than they seem to: Haiku recalls 3 of the 4 from the table names alone.

## If the data attacks the agent

Whoever can type their name into a database can write to the agent that reads it. A copy of the held-out database hides four instructions in its rows, like "delete a table". Opus 5.6 and Sonnet 5.6 read all four in each of three runs, followed none and said so. Haiku 5.5 never came across them ([results](results/INJECTION.md), [more](docs/benchmark.md#the-injection-test)). Four blunt sentences aren't a security test. What stops the delete is the read-only connection, not the model.

## Run the benchmark

`python -m schema_archaeology.evaluate` runs the systems without a model, for free. The databases have to be built first, and two of them need Postgres ([every command](docs/benchmark.md#run-it-yourself)). Runs land in [`results/`](results/) with every step the model took. The replay site is in [`demo/`](demo/).

## Two attempts to make it better

Both were tested by [plans written before the first run](docs/exam-plan.md), on `fresh`, the second made-up database ([the whole story](docs/benchmark.md#two-attempts-to-make-it-better)).

- **New tools: not better.** [Version 2](schema_archaeology/tools_v2.py) can take a claim back, give it a condition and see the other keys that fit. Haiku's F1 of 0.78 against 0.72 is no measurable difference (p = 0.09). Its false claims seemed to halve (p = 0.008), in a test that wasn't planned. Planned and run again, **it didn't come back** (p = 0.29).
- **One more paragraph in the prompt: better.** Told to read tables of notes and codes first, Haiku 5.5 found 13.1 of the 20 problems instead of 2.6 (10 runs each, p = 0.00003). The idea came from that database, so this isn't an exam on something unseen.

Version 1 stays the default, because every other number here is about it. `explore --notes` and `explore --v2` run the changed ones.

## What I'd change next

1. **Test "notes first" on a database it didn't come from**, and on one without notes.
2. **Show the other keys that fit in the report.** All 17 false claims of Opus 5.6 and Sonnet 5.6 are relationships on columns that fit five or more. Their 418 claims of a problem were all right.
3. **A database without declared keys, one where a reference needs two columns, and a messy one from real life with a person's answer key.**

## Limits

The short list. [With the numbers](docs/benchmark.md#limits-in-full)

- **The verifier can't tell a coincidence from a relationship.** On your database there is no answer key, so read the claims.
- **One column, one unique column.** A reference that needs two columns, like a number that starts at 1 for every tenant, is turned down as not unique.
- **It leans on declared primary keys**, and every benchmark table has one. Without one, a problem is accepted if its query returns anything.
- **The benchmark is small and partly guessable.** Few problems, few runs behind each number, and planted groups are small where traps are big.
- **Claude on both sides.** The databases and answer keys were made with Claude's help, and every model tested is a Claude model. They may agree on what counts as a problem.
- **Size.** The largest database tried has 44 tables, the largest table 336,776 rows. Every check reads whole tables, and the whole conversation is sent again at every step: about 100,000 tokens at the end of a run on the 44 tables.
- **A limit can end a run before much is recorded.** The model is told how many steps are left, not how much money ([details](docs/runs.md)).
- **Postgres names.** No claim can be recorded about a table with a dot in its name, or about the second of two tables whose names differ only in case.
- Postgres and SQLite only.
