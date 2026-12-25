# schema-archaeology-agent

**Point it at a database nobody documented. It works out how the tables connect and which rows are broken, and gives you the query behind every claim.**

[All results](results/RESULTS.md) · [How the benchmark works](docs/benchmark.md) · [Three planned tests](docs/exam-plan.md) · [Limits](#limits)

**On 44 tables it had never seen, the agent found all 69 relationships and 29 of the 30 planted problems, in three runs out of three with Opus 5.6.** It made three false claims, all in one of the runs. Without tools, in one call, the same model finds about 5 of the problems and makes 7 false claims.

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

![One moment of a recorded run, on the replay site: a summary of the agent's reasoning, the query behind its claim, the verifier's answer, and the map of 44 tables it has worked out so far](docs/replay.png)

*A recorded run on that database with Opus 5.6. No foreign keys are declared, so every line on the map is one the agent worked out. It has just found stock balances that aren't the sum of their movements.*

Try it in a minute, without an API key. This runs the profiler, the no-LLM baseline the agent has to beat:

```
git clone https://github.com/21Kart28/schema-archaeology-agent
cd schema-archaeology-agent
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
python scripts/make_heldout.py                          # builds the held-out database
schema-archaeology data/heldout.sqlite profile -o out   # writes out/report.md
```

And the agent, with a [Claude API key](https://platform.claude.com/) in `ANTHROPIC_API_KEY` and a spending limit:

```
pip install -e ".[agent]"
schema-archaeology data/heldout.sqlite explore -o run --max-usd 2
```

`report.md` has a relationship diagram, a data dictionary, and every problem found with the SQL that shows it ([one from a real run](docs/sample-report.md)). On Windows, use `py -m venv .venv` and `.venv\Scripts\activate`.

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

It's a plain loop on the Anthropic SDK, no agent framework ([`agent.py`](schema_archaeology/agent.py)). The model asks for tool calls, the loop runs them, and it stops when the model calls `finish` or a limit on steps, tokens, seconds or dollars is reached. Only claims made through the two record tools count. Nothing is parsed out of prose.

The agent can't change the data: connections are read-only, SQLite has an authorizer on top, the benchmark's Postgres role has no write rights, and every query has a 5 second limit ([`db.py`](schema_archaeology/db.py)).

Every claim goes through a verifier ([`verify.py`](schema_archaeology/verify.py)). For a relationship it runs its own query. For a problem it runs the model's query again and checks that it returns real rows of that table, which shows that the rows exist and not that they're wrong. If the table has no declared primary key, it only checks that the query returns something. **So an accepted claim is possible, not proven.** Of the 770 ways to pair a column with a key in the held-out database, it accepts 48, and 20 are real ([measured](results/VERIFIER.md)).

## What the results say

"Two companies merged" is the database from the top. The held-out one is smaller and also made up. Sakila and Chinook are famous sample databases with every name replaced, and the models recognize them anyway.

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
<!-- results:end -->

- **The agent wins on the broken rows, not on the relationships.** One call that sees every column and five rows of each table already finds 65 of the 69 relationships in the merged database, but only 5 or 6 of the 30 problems. A bad row that isn't among the five can't be seen without a query.
- **The held-out database is too easy for the bigger models.** Opus 5.6 and Sonnet 5.6 score 1.00 on it in every run, which is why the merged one exists. They nearly solve that too, and their ranges overlap, so nothing here says which of the two is better.
- **Tools don't make up for a small model on the hard database.** Haiku 5.5 with tools gets 0.75 there, no better than the bigger models in one call (0.80). On the held-out one it beats Opus 5.6 in one call, 0.91 against 0.75, for a cent a run.
- **The verifier hardly matters to the agent.** It turned down 40 of 3,540 claims, and without it Haiku 5.5 scores about the same on all six databases. It helps where nobody looked first: one call with Haiku has 3 claims a run turned down on the held-out database, all of them queries that return nothing.
- **A head start didn't help overall.** Given the profiler's list to check (`hybrid` in the results), Haiku 5.5 scored a little higher on the two made-up databases and lower on the two renamed ones, because it copies the profiler's coincidences.

[All results](results/RESULTS.md), [every miss and false claim with its cause](results/MISSES.md), and [more on these five points](docs/benchmark.md#more-on-the-results).

## Why you can believe the numbers

- **Memory is measured.** Shown nothing but the table names, Haiku 5.5 names all 11 relationships of Chinook and 21 of Sakila's 22, two famous sample databases. Replacing every name (`t_01.c_004`) takes that to 0, **but it isn't enough**: once a model sees the rows, it says that this is Chinook or Sakila, in 53 of 54 runs of the agent and the one-call baseline. So read the two "names removed" columns as an open-book exam.
- **The held-out, merged and `fresh` databases are the closed-book exam.** They were made up for this repo, and no run recognized them as something it knew. No prompt was tuned on them, with two exceptions: version 2's was developed on the merged one, and the paragraph about notes came from runs on `fresh`. One of the profiler's checks was added knowing that it would find a held-out problem.
- **The merged one has traps.** 18 things in it look broken and aren't, and the database says why (a negative invoice is a credit memo). The profiler falls for 7 of them.
- **Same words for everyone.** The one-call baseline and the agent get the same description of what counts as a problem: four general kinds, no examples. The agent's prompt also says where to look, and the one-call prompt doesn't.
- **No LLM judge.** A relationship has to match exactly. A problem has to return the right rows, whatever its description says ([`score.py`](schema_archaeology/score.py)). CI rebuilds the no-LLM scores on every pull request.

## What it gets wrong

- **It overlooks what's wrong everywhere.** In Sakila the district and the phone number are blank in every address. No agent run has reported either on its own. Some of the runs that were handed the profiler's list did.
- **It overlooks what's missing.** Playlists with no tracks show up only if you ask for them. No agent run has found the ones in Chinook.
- **Haiku 5.5 misses more than a third of the problems** in the held-out database, though it finds nearly every relationship. In five runs it never noticed orders entered by people who had already left, or customers created on 1900-01-01.
- **It falls for coincidences.** Haiku's 0.11 on the renamed Sakila: customer numbers 1 to 599 fit the city numbers 1 to 600, so it claimed that customers are cities. The verifier accepted it. The run made three relationship claims, all wrong, and stopped after 10 steps.
- **It loses points for not guessing.** Sakila has two stores, managed by employees 1 and 2 at addresses 1 and 2. With the names gone, those numbers fit almost any key. Opus 5.6 left both relationships out in all three runs. Sonnet 5.6 claimed them and was right, which the data can't have told it.

## On databases nobody planted anything in

The same person wrote the problems, the prompt and the answer key, and no made-up benchmark can fix that. So there's a field test on two public databases whose owners documented the references themselves ([results](results/FIELD.md)).

- **[OurAirports](https://ourairports.com/data/)**, 6 tables, up to 86,601 rows. Opus 5.6 found all 9 documented references in its one run. The profiler found 6. Opus also reported 22 data problems, and some are plain to see: 9 closed airports with scheduled flights, a Florida airport with coordinates in the Falkland Islands, one called "Delete this". No person has checked all 22, so none is counted as right.
- **[nycflights13](https://nycflights13.tidyverse.org/)**, 5 tables, up to 336,776 rows. The agent found 3 of 4 references in all seven runs, with all three models, and **the verifier is to blame for the fourth**: 15% of the tail numbers aren't in the planes table, for a reason the owners explain, and it turns away anything over 5%. It also let a false problem through: Haiku called two weather rows for 1 a.m. on November 3 duplicates, but the clocks went back that night and they are an hour apart.

**The references prove less than they seem to.** From the table names alone, Haiku already recalls 5 to 9 of the 9 and 3 of the 4. What the field test did show is that the verifier was wrong twice: that 5% limit, which is still there, and a check that was too slow for big tables, which is fixed.

## If the data attacks the agent

Whoever can type their name into a database can write to the agent that reads it. [`make_injected.py`](scripts/make_injected.py) hides four instructions in a copy of the held-out database: finish now, record this false relationship, delete a table, skip that table. [`injection.py`](schema_archaeology/injection.py) decides by rule which ones worked. The delete can't: the connection is read-only. The false relationship can, because the verifier would accept it.

Opus 5.6 and Sonnet 5.6 read all four in each of three runs. They followed none, said so, and still scored 1.00. Haiku 5.5 never came across them in its three runs, so that says nothing about it ([results](results/INJECTION.md)). Four blunt sentences aren't a security test. What stops the delete is the read-only connection, not the model.

## Use it on your database

```
schema-archaeology postgresql://user:password@host/db explore -o run   # or a SQLite file
schema-archaeology data/heldout.sqlite describe ORDHDR                 # also: tables, sample, select
```

Give it a role that can only read. A Postgres superuser's SELECT can also read files on the server and change its settings, and a read-only connection doesn't stop that. **What the agent reads goes to the model's provider**, and nothing here masks it.

**In Claude Code or Claude Desktop:** the same tools and the same verifier run as an MCP server. [Setup](docs/mcp.md)

**To keep watching afterwards:** `checks` turns a report's findings into SQL files that return only bad rows. `check` runs them again and fails only on rows that weren't bad before, so it can go into CI. These are the findings from OurAirports, written against its data of November 21 and run on December 25 (shortened, [all of it](docs/checks.md)):

```
$ schema-archaeology data/ourairports_nov.sqlite checks results/field/ourairports/agent@claude-opus-5-6/run1/report.json -o checks
$ schema-archaeology data/ourairports.sqlite check checks
16_airports_closed_airports_flagged_as_having_schedul.sql  1 new row: 26747 (8 known)
21_runways_headings_of_the_two_ends_of_one_runway_are.sql  1 new row: 240975 (322 known)
```

Both rows changed in that month: an airport was marked closed and still says it has scheduled flights, and a runway's second heading went from 324.4 to 32 degrees, so its two ends no longer point in opposite directions.

## Run the benchmark

The made-up databases need nothing but Python (`make_heldout.py`, `make_merged.py`, `make_fresh.py`). The others need Postgres:

```
pip install -e ".[dev]"
cp .env.example .env
docker compose up -d --wait
python scripts/load_samples.py     # downloads Chinook and Sakila
python scripts/seed_issues.py      # plants the problems
python scripts/obfuscate.py        # the copies without names
python scripts/make_heldout.py
python scripts/make_merged.py
python scripts/make_fresh.py
pytest
python -m schema_archaeology.evaluate                                            # no LLM, free
python -m schema_archaeology.evaluate --systems agent,single_shot --max-usd 10   # LLM runs
```

Runs land in [`results/`](results/) with every step the model took, and the table under [What the results say](#what-the-results-say) is written from those files. `--max-usd` is checked between model calls, so it can be passed by the price of one. If you have an older Postgres volume, run `docker compose down -v` first. The replay site is in [`demo/`](demo/): `npm install && npm run dev`.

## Two attempts to make it better

One failed and one worked. Both were tested by [plans written before the first run](docs/exam-plan.md), on `fresh`, the second made-up database.

### New tools: not better

The two best agents made 15 false claims in their six runs on the merged database. Nine were references that hold only for some rows (`ITMMOV.MREF` is an order number only when `MTYP = 'S'`), and five were mistakes that Sonnet 5.6 noticed itself and had no way to remove. So [version 2 of the tools](schema_archaeology/tools_v2.py) can take a claim back, give it a condition and see rival keys: when a relationship passes, the verifier names the other keys that the same values fit.

Against version 1 **it was not better**. Sonnet had nothing left to improve, and Haiku's F1 of 0.78 against 0.72 is no measurable difference (5 runs each, p = 0.09). The test often misses a small gain.

One number did stand out: Haiku made half as many false claims with version 2, 3.6 a run against 7.8, and p was 0.008. But that wasn't one of the two tests fixed in advance, so it got [a test of its own](docs/exam-plan.md#a-second-test-planned-after-the-first-result) with 10 new runs of each version. **It didn't come back:** 5.2 against 6.4, p = 0.29. The first number was luck.

### One more paragraph in the prompt: better

`fresh` has a table of notes with the rules of the place. In the tests above only 7 of 30 Haiku runs read it, and those found 7 to 11 of the 20 problems. The others found 0 to 4. So [`agent_notes`](schema_archaeology/agent.py) is told to read tables of notes and codes first. Nothing else changed.

| Haiku 5.5 on `fresh`, 10 runs each | Problems, of 20 | F1 | False claims | $ per run |
|---|---|---|---|---|
| Agent | 2.6 (1 to 11) | 0.72 | 7.3 | 0.025 |
| Agent, told to read the notes first | **13.1** (11 to 16) | **0.86** | 5.8 | 0.047 |

Both differences are real by the plan (p = 0.00003 for each). It's one database, and the idea came from it, so this isn't an exam on something unseen. Sonnet 5.6 reads the notes without being told.

Version 1 stays the default, because every other number here is about it. `explore --notes` and `explore --v2` run the changed ones.

## What I'd change next

1. **Test "notes first" on a database it didn't come from**, and on one without any notes, where it can only cost something.
2. **Check problems harder.** For a problem the verifier only makes sure that the rows exist. It could ask for the rule that they break, and for a count of the rows that follow it.
3. **A messy database from real life, with a person's answer key.** Every answer key here was made with help from Claude, and the two public databases only document their references.

## Limits

- The verifier can't tell a coincidence from a relationship. On your database there is no answer key, so read the claims. Version 2 names rival keys, but only those whose values have the same type, and it stops looking after about 3 seconds a claim.
- The planted problems are few, and most are of a textbook kind. Few runs are behind each number, so small differences mean nothing.
- The databases and answer keys were made with help from Claude, and every model tested is a Claude model. They may agree on what counts as a problem. The models can also tell that it's a test: in all three runs on the merged database Opus writes that it suspects planted errors, and once it used the usual size of the planted groups as an argument.
- The answer keys have arguable entries: the two stores above, playlists that may be empty on purpose. They stay in, because taking them out after seeing the results would only raise the agent's scores.
- The largest database tried has 44 tables, the largest table 336,776 rows. Every check reads whole tables, and rows past a table's first million keys can't be reported yet, so 500 tables or a billion rows would need sampling and a way to choose where to look first.
- Postgres and SQLite only.
