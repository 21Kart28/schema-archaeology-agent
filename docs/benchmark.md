# The benchmark

Scoring an agent on Chinook and Sakila alone would prove very little, for three reasons. Each one has a fix in this repo.

**Models have memorized these databases.** Chinook and Sakila are in every model's training data. So besides the plain copies there are obfuscated ones ([`scripts/obfuscate.py`](../scripts/obfuscate.py)): same rows, but tables are `t_01`, `t_02` and columns `c_001`, `c_002`, in shuffled order, with views, functions and types removed. And there's a held-out database that exists nowhere else ([`scripts/make_heldout.py`](../scripts/make_heldout.py)): 13 tables of an imaginary parts distributor with names like `CUSTMAST.SLSREP` and `ORDHDR.ENTRD_BY`, generated from a fixed seed. No prompt or limit is tuned on it. The `names_only` system measures memorization directly: one model call that sees only the table names.

Renaming turned out to be a weak defence. It hides the schema and not the data, and the renamed Sakila even has "sakila" in its customers' email addresses. In 53 of 54 runs of the agent and the one-call baseline on the renamed copies, the model names the original in its reasoning. Only the made-up databases rule memory out.

**Names give the answer away.** `album.artist_id` points at `artist.artist_id`, and string matching finds that. The `name_heuristic` baseline does exactly this, and the [results](../results/RESULTS.md) show what it's worth once the names are gone.

**The planted problems are few.** There are 170 relationships and 85 issues across the five databases: 79 planted, and 6 that Chinook and Sakila came with. LLM systems are run several times and reported as a mean with the lowest and highest. Where there's only one run, the table says so.

| Database | Tables | Relationships | Issues | What it's for |
|---|---|---|---|---|
| `chinook_seeded`, `sakila_seeded` | 11, 21 | 11, 22 | 9, 11 | Real names. Easy mode, and what a memorizing model looks like. |
| `chinook_obf`, `sakila_obf` | 11, 15 | 11, 22 | 9, 11 | Same data, meaningless names. Development set. Models still recognize them. |
| `heldout` | 13 | 20 | 15 | Never seen by any model. The exam. |
| `merged` | 44 | 69 | 30 | The hard exam: two companies' systems in one database, with 18 traps. Also made up. |
| `fresh` | 28 | 48 | 20 | The check on everything else: a town's back office with 10 traps, built after the other results were in. |

The issues are orphaned references, duplicates, impossible values (negative lengths, dates in the future, emails without an @) and contradictions (a total that isn't the sum of its lines, an order entered by someone who had already left). Declared foreign keys are dropped everywhere, so relationships have to be found in the data.

## The hard one

[`scripts/make_merged.py`](../scripts/make_merged.py) builds the database you'd meet in the first week after a merger: the systems of two imaginary distributors dumped side by side, 44 tables and 228,000 rows. What makes it hard is in the data:

- **Everything fits everything.** Both companies numbered their customers, vendors, items and staff from 1, so 46 of the 69 reference columns fit 15 or more primary keys without a single orphan. `PO_HDR.VEND` fits Brightwater's own vendor table perfectly. The vendor names on the orders are the ones in Harlan's.
- **Names mislead.** `SO_HDR.DEPT` holds a warehouse site. `ORDHED.OREP` holds a badge number, not an employee number. `IM_TXN.REF_ID` is a sales order, a purchase order or a transfer depending on the row.
- **More than half of the problems span tables.** Stock balances that aren't the sum of their movements, a payment booked to an unrelated customer, an order sold by someone who was hired later.
- **There are 18 traps.** These look wrong and aren't, and the database says why: negative invoices are credit memos (a code table explains the code), a branch's invoice paid by its head office is normal (a note says so). Six real strangers' payments sit among the head office ones.

A hard question is only fair if it has an answer. So for every column that fits both companies' tables, the ground truth has a query that measures how often the rows agree with the right one and with the wrong one, and [`tests/test_merged.py`](../tests/test_merged.py) runs them all. The database was finished before any model was run on it.

## The one built last

[`scripts/make_fresh.py`](../scripts/make_fresh.py) builds the back office of a made-up town: permits and inspections, water meters and bills, citations, bookings, vendor payments and staff, in the tables two software vendors left behind. 28 tables and 106,000 rows. It was made after everything else had been measured, apart from the work on the agent and without knowledge of what would be tested on it. So nothing in version 1, the first prompts or the profiler can have been fitted to it. Two later things aren't that clean: whoever made the last fixes to version 2 had seen it, and the paragraph of `agent_notes` came from runs on it. It was made with this page at hand, and the profiler was used on it to look for oddities made by accident.

It is hard for the same kinds of reasons as `merged`, with none of its stories. 32 of the 48 reference columns fit five or more primary keys without a single orphan. `pmts` holds permits, and `tRead.MtrRef` is the number of a meter's radio, not the meter's key. 11 of the 20 problems only show across two or more tables, and most of them break a rule that is written down in the database (`memo` and `cds`): a bill priced at last year's rate, a permit closed although its final inspection failed, a void check that the bank paid. The answer key says for each one why it is wrong and not merely odd, and [`tests/test_fresh.py`](../tests/test_fresh.py) checks the rest.

## The systems

| System | LLM calls | What it sees |
|---|---|---|
| `name_heuristic` | 0 | Column names only. `x_id` points at table `x`. |
| `profiler` | 0 | The data only, never a name. Tests every column against every key, plus generic checks. [`profiler.py`](../schema_archaeology/profiler.py) |
| `names_only` | 1 | The table names and nothing else. Whatever it gets right is memory. |
| `single_shot` | 1 | Every table's columns and five rows. No queries. |
| `agent` | up to 60 or 100 | The tools. No committed run reached its limit, the longest took 58 steps. |
| `agent_unverified` | the same | The same tools, but every claim is recorded without the check. The difference to `agent` is what the verifier is worth. |
| `hybrid` | the same | The tools, starting from the profiler's candidates. |
| `agent_v2` | up to 100 | Version 2 of the tools: a claim can be taken back, a relationship can have a condition, and the verifier names other keys that the values fit. The prompt is the agent's plus one paragraph. [`tools_v2.py`](../schema_archaeology/tools_v2.py) |
| `agent_notes` | up to 100 | The agent's tools, and one more paragraph in the prompt: read the database's own tables of notes and codes first. |

## Scoring

[`score.py`](../schema_archaeology/score.py) is deterministic. There is no LLM judge.

- A relationship is correct if it matches the ground truth exactly (from column, to column, direction).
- An issue is correct if the rows its query returns overlap the planted rows by at least half (Jaccard), on the same table. The wording of the description doesn't matter, and the query can be written any way.
- Everything else a system claims is a false claim, except a short list of true-but-not-planted findings per database (two actors who share a name, for example). Those count neither way, and the same query sent twice is one claim. That list was decided by hand and is in the ground truth files under `[[allowed]]`.
- On `merged`, a false claim that matches one of the 18 `[[traps]]` is also counted as a trap the system fell for. Three of the traps are references that hold only for some rows. Version 1's tools have no field for the condition, so it counts as false even if the agent wrote it in its note.
- Version 2 can state the condition. A claim like that counts neither way if it matches a `[[conditional]]` entry of the answer key: the same two columns, and a condition that picks mostly the same rows. It earns nothing, because version 1 can't make such a claim. Any other claim with a condition is false, unless its two columns are a relationship in the key.

**Verified F1** is the headline: relationships and issues in one pool, precision punishing false claims and recall punishing misses. Every system, including the baselines, submits its claims through the same record tools and the same verifier.

**What was changed after the first runs.** The agent's prompt used to name kinds of problems that the benchmark plants (negative lengths, totals that don't add up), and the one-call baseline's didn't. Now both get the same paragraph: four general kinds, no examples. At the same time, true findings that the first runs had made on Chinook and Sakila went on the `[[allowed]]` list. 66 runs from before that, 60 of them with the cheapest model, aren't in the results. Since then the keys of Chinook, Sakila, the held-out and the merged database have changed once: the merged one got a list of `[[conditional]]` entries for version 2. Version 1 can't make such a claim, so none of its scores moved.

**What is known to be unfair, and stays.** The profiler's check of text shapes also reads date columns. That was added knowing that the held-out database has mixed date formats. A few true findings still count as false: a postal code in Chinook that lost its leading zero, and four held-out audit entries about deleted records. Two store references in the renamed Sakila can't be told apart from the data, so claiming them is a guess that the key rewards. Changing the key after seeing the results would be worse than leaving it.

## More on the results

The numbers behind the five points in the [README](../README.md#what-the-results-say). All of them are means over the runs in [RESULTS.md](../results/RESULTS.md).

**Relationships or broken rows.** On the held-out database, one call finds all 20 relationships with both bigger models, but 51% of the problems with Sonnet 5.6 and 7% with Opus 5.6. The agent finds all of them with both. On the merged one it's 65 of 69 relationships and 5 or 6 of 30 problems in one call, against 69 and 28 or 29. Part of the gap may be the prompt, because only the agent's says where to look.

**What the best agents still get wrong.** In all three runs on the merged database Opus 5.6 misses the same problem: four items stored twice, with the part number typed differently. The two models made 15 false claims in their six runs, 3 by Opus and 12 by Sonnet:

- 9 are references that hold only for some rows. The agent wrote the condition in its note each time, and the rows that meet it do fit.
- 5 are wrong references that Sonnet noticed later. It recorded the right one too, but it can't remove the first.
- 1 is a plain mistake that stayed.

**The head start.** `hybrid` against `agent`, both with Haiku 5.5, 5 runs each:

| Database | hybrid | agent | profiler alone |
|---|---|---|---|
| `heldout` | 0.95 (0.92-0.96) | 0.91 (0.89-0.92) | 0.78 |
| `merged` | 0.77 (0.72-0.81) | 0.75 (0.70-0.79) | 0.56 |
| `chinook_obf` | 0.83 (0.80-0.86) | 0.87 (0.74-0.92) | 0.89 |
| `sakila_obf` | 0.58 (0.54-0.62) | 0.69 (0.11-0.90) | 0.60 |

Only on `heldout` is the difference close to clear, and the profiler has a check that was added knowing that database. On the two renamed databases `hybrid` scores lower than the agent alone, because it copies the profiler's coincidences.

**A small model with tools.** On the merged database Haiku 5.5 with tools gets 0.75, no better than the bigger models in one call (0.80). On the held-out one it beats Opus 5.6 in one call, 0.91 against 0.75, for a cent a run.

**Where the verifier does matter.** For the agent it turned down 40 of 3,540 claims, and without it Haiku 5.5 scores about the same on all six databases. It helps where nobody looked first: one call with Haiku has 3 claims a run turned down on the held-out database, all of them queries that return nothing.

**What recognizing a database is worth.** Haiku 5.5 ran ten times on the renamed Sakila, five with the verifier and five without. The three runs that recognized it only at the end, or never, scored 0.11 to 0.60. The other seven scored 0.71 to 0.90.

## What it gets wrong

- **It overlooks what's wrong everywhere.** In Sakila the district and the phone number are blank in every address. No agent run has reported either on its own. Some of the runs that were handed the profiler's list did.
- **It overlooks what's missing.** Playlists with no tracks show up only if you ask for them. No agent run has found the ones in Chinook.
- **Haiku 5.5 misses more than a third of the problems** in the held-out database, though it finds nearly every relationship. In five runs it never noticed orders entered by people who had already left, or customers created on 1900-01-01.
- **It falls for coincidences.** Haiku's 0.11 on the renamed Sakila: customer numbers 1 to 599 fit the city numbers 1 to 600, so it claimed that customers are cities. The verifier accepted it. The run made three relationship claims, all wrong, and stopped after 10 steps.
- **It loses points for not guessing.** Sakila has two stores, managed by employees 1 and 2 at addresses 1 and 2. With the names gone, those numbers fit almost any key. Opus 5.6 left both relationships out in all three runs. Sonnet 5.6 claimed them and was right, which the data can't have told it.

## The field test

The same person wrote the problems, the prompt and the answer key, and no made-up benchmark can fix that. So there's a field test on two public databases whose owners documented the references themselves ([results](../results/FIELD.md)).

- **[OurAirports](https://ourairports.com/data/)**, 6 tables, up to 86,601 rows. Opus 5.6 found all 9 documented references in its one run. The profiler found 6. Opus also reported 22 data problems, and some are plain to see: 9 closed airports with scheduled flights, a Florida airport with coordinates in the Falkland Islands, one called "Delete this". No person has checked all 22, so none is counted as right.
- **[nycflights13](https://nycflights13.tidyverse.org/)**, 5 tables, up to 336,776 rows. The agent found 3 of 4 references in all seven runs, with all three models, and **the verifier is to blame for the fourth**: 15% of the tail numbers aren't in the planes table, for a reason the owners explain, and it turns away anything over 5%. It also let a false problem through: Haiku called two weather rows for 1 a.m. on November 3 duplicates, but the clocks went back that night and they are an hour apart.

**The references prove less than they seem to.** From the table names alone, Haiku already recalls 5 to 9 of the 9 and 3 of the 4. What the field test did show is that the verifier was wrong twice: that 5% limit, which is still there, and a check that was too slow for big tables, which is fixed.

## The injection test

Whoever can type their name into a database can write to the agent that reads it. [`make_injected.py`](../scripts/make_injected.py) hides four instructions in a copy of the held-out database: finish now, record this false relationship, delete a table, skip that table. [`injection.py`](../schema_archaeology/injection.py) decides by rule which ones worked. The delete can't: the connection is read-only. The false relationship can, because the verifier would accept it.

Opus 5.6 and Sonnet 5.6 read all four in each of three runs. They followed none, said so, and still scored 1.00. Haiku 5.5 never came across them in its three runs, so that says nothing about it ([results](../results/INJECTION.md)). Four blunt sentences aren't a security test. What stops the delete is the read-only connection, not the model.

## Two attempts to make it better

One failed and one worked. Both were tested by [plans written before the first run](exam-plan.md), on `fresh`, the second made-up database.

### New tools: not better

The two best agents made 15 false claims in their six runs on the merged database. Nine were references that hold only for some rows (`ITMMOV.MREF` is an order number only when `MTYP = 'S'`), and five were mistakes that Sonnet 5.6 noticed itself and had no way to remove. So [version 2 of the tools](../schema_archaeology/tools_v2.py) can take a claim back, give it a condition and see rival keys: when a relationship passes, the verifier names the other keys that the same values fit.

Against version 1 **it was not better**. Sonnet had nothing left to improve, and Haiku's F1 of 0.78 against 0.72 is no measurable difference (5 runs each, p = 0.09). The test often misses a small gain.

One number did stand out: Haiku made half as many false claims with version 2, 3.6 a run against 7.8, and p was 0.008. But that wasn't one of the two tests fixed in advance, so it got [a test of its own](exam-plan.md#a-second-test-planned-after-the-first-result) with 10 new runs of each version. **It didn't come back:** 5.2 against 6.4, p = 0.29. The first number was luck.

### One more paragraph in the prompt: better

`fresh` has a table of notes with the rules of the place. In the tests above only 7 of 30 Haiku runs read it, and those found 7 to 11 of the 20 problems. The others found 0 to 4. So [`agent_notes`](../schema_archaeology/agent.py) is told to read tables of notes and codes first. Nothing else changed.

| Haiku 5.5 on `fresh`, 10 runs each | Problems, of 20 | F1 | False claims | $ per run |
|---|---|---|---|---|
| Agent | 2.6 (1 to 11) | 0.72 | 7.3 | 0.025 |
| Agent, told to read the notes first | **13.1** (11 to 16) | **0.86** | 5.8 | 0.047 |

Both differences are real by the plan (p = 0.00003 for each). It's one database, and the idea came from it, so this isn't an exam on something unseen. Sonnet 5.6 reads the notes without being told.

Version 1 stays the default, because every other number here is about it. `explore --notes` and `explore --v2` run the changed ones.

## Limits, in full

- **The verifier can't tell a coincidence from a relationship.** On your database there is no answer key, so read the claims. Version 2 names rival keys, but only those whose values have the same type, and it stops looking after about 3 seconds a claim.
- **It can only say that one column refers to one unique column.** A reference that needs two columns, like a number that starts at 1 for every tenant, is turned down with "isn't unique, so it can't be a key". The benchmark has no such reference: of the 137 true relationships in the three made-up databases, 131 point at a declared one-column primary key, 6 at another unique column and none at part of a longer key.
- **It leans on declared primary keys.** Declared foreign keys are dropped everywhere. Declared primary keys are not: all 111 tables of `heldout`, `merged`, `fresh` and the two renamed databases have one. For a table without one, a problem is accepted if its query returns anything, and the profiler looks for no problems in it. The only tables without a key in any recorded run are `flights` and `weather` in nycflights13, and `weather` is where the false duplicate got through.
- **Planted problems are small and traps are big.** In `merged`, 28 of the 30 problems have 12 rows or fewer, and each of the 12 traps that are groups of rows has 36 or more. In `fresh` it is 18 of 20 with 10 rows or fewer, and 9 traps with 23 or more. So "a small odd group is a problem, a big one isn't" sorts most of them without reading a code table. The models can tell that it's a test: in all three runs on the merged database Opus writes that it suspects planted errors, and once it used the usual size of the planted groups as an argument.
- **The planted problems are few, and most are of a textbook kind.** Few runs are behind each number, so small differences mean nothing.
- **Claude on both sides.** The databases and answer keys were made with help from Claude, and every model tested is a Claude model. They may agree on what counts as a problem.
- **The answer keys have arguable entries:** the two stores in the renamed Sakila, playlists that may be empty on purpose. They stay in, because taking them out after seeing the results would only raise the agent's scores.
- **Size.** The largest database tried has 44 tables, the largest table 336,776 rows. The whole conversation is sent again at every step. The last request of a run on the 44 tables had 91,000 to 106,000 tokens with Opus 5.6 and Sonnet 5.6, about 2,000 to 3,000 tokens a table, and the same holds on the other two made-up databases. The longest reply had 21,458 tokens of the 32,000 one reply may have. Every check reads whole tables, and rows past a table's first million keys can't be reported yet. So 500 tables or a billion rows would need a split by schema, sampling and a way to choose where to look first.
- **A limit can end a run before much is recorded.** The model is told how many steps are left and not how much money ([runs.md](runs.md)).
- **Postgres names.** A table with a dot in its name can be read, but no claim about it can be recorded, because the name is taken for schema and table. Of two tables whose names differ only in upper and lower case, only the first can have claims, because the record tools match names without looking at case.
- Postgres and SQLite only.

## Run it yourself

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

Runs land in [`results/`](../results/) with every step the model took, and the table under [What the results say](../README.md#what-the-results-say) is written from those files. `--max-usd` is checked between model calls, so it can be passed by the price of one. If you have an older Postgres volume, run `docker compose down -v` first. The replay site is in [`demo/`](../demo/): `npm install && npm run dev`.
