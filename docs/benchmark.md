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

[`scripts/make_fresh.py`](../scripts/make_fresh.py) builds the back office of a made-up town: permits and inspections, water meters and bills, citations, bookings, vendor payments and staff, in the tables two software vendors left behind. 28 tables and 106,000 rows. It was made after everything else had been measured, by a separate Claude session that was not told what would be tested on it. So nothing in version 1, the first prompts or the profiler can have been fitted to it. Two later things aren't that clean: whoever made the last fixes to version 2 had seen it, and the paragraph of `agent_notes` came from runs on it. The session that made it had read this page, and it used the profiler to look for oddities it had made by accident.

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

Only on `heldout` is the difference close to clear, and the profiler has a check that was added knowing that database.

**What recognizing a database is worth.** Haiku 5.5 ran ten times on the renamed Sakila, five with the verifier and five without. The three runs that recognized it only at the end, or never, scored 0.11 to 0.60. The other seven scored 0.71 to 0.90.
