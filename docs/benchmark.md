# The benchmark

Scoring an agent on Chinook and Sakila alone would prove very little, for three reasons. Each one has a fix in this repo.

**Models have memorized these databases.** Chinook and Sakila are in every model's training data. So besides the plain copies there are obfuscated ones ([`scripts/obfuscate.py`](../scripts/obfuscate.py)): same rows, but tables are `t_01`, `t_02` and columns `c_001`, `c_002`, in shuffled order, with views, functions and types removed. And there's a held-out database that exists nowhere else ([`scripts/make_heldout.py`](../scripts/make_heldout.py)): 13 tables of an imaginary parts distributor with names like `CUSTMAST.SLSREP` and `ORDHDR.ENTRD_BY`, generated from a fixed seed. No prompt or limit is tuned on it. The `names_only` system measures memorization directly: one model call that sees only the table names.

Renaming turned out to be a weak defence. It hides the schema and not the data, and the renamed Sakila even has "sakila" in its customers' email addresses. In 53 of 54 runs of the agent and the one-call baseline on the renamed copies, the model names the original in its reasoning. Only the made-up databases rule memory out.

**Names give the answer away.** `album.artist_id` points at `artist.artist_id`, and string matching finds that. The `name_heuristic` baseline does exactly this, and the [results](../results/RESULTS.md) show what it's worth once the names are gone.

**The planted problems are few.** There are 122 relationships and 65 issues across the four databases: 59 planted, and 6 that Chinook and Sakila came with. LLM systems are run several times and reported as a mean with the lowest and highest. Where there's only one run, the table says so.

| Database | Tables | Relationships | Issues | What it's for |
|---|---|---|---|---|
| `chinook_seeded`, `sakila_seeded` | 11, 21 | 11, 22 | 9, 11 | Real names. Easy mode, and what a memorizing model looks like. |
| `chinook_obf`, `sakila_obf` | 11, 15 | 11, 22 | 9, 11 | Same data, meaningless names. Development set. Models still recognize them. |
| `heldout` | 13 | 20 | 15 | Never seen by any model. The exam. |
| `merged` | 44 | 69 | 30 | The hard exam: two companies' systems in one database, with 18 traps. Also made up. |

The issues are orphaned references, duplicates, impossible values (negative lengths, dates in the future, emails without an @) and contradictions (a total that isn't the sum of its lines, an order entered by someone who had already left). Declared foreign keys are dropped everywhere, so relationships have to be found in the data.

## The hard one

[`scripts/make_merged.py`](../scripts/make_merged.py) builds the database you'd meet in the first week after a merger: the systems of two imaginary distributors dumped side by side, 44 tables and 228,000 rows. What makes it hard is in the data:

- **Everything fits everything.** Both companies numbered their customers, vendors, items and staff from 1, so 46 of the 69 reference columns fit 15 or more primary keys without a single orphan. `PO_HDR.VEND` fits Brightwater's own vendor table perfectly. The vendor names on the orders are the ones in Harlan's.
- **Names mislead.** `SO_HDR.DEPT` holds a warehouse site. `ORDHED.OREP` holds a badge number, not an employee number. `IM_TXN.REF_ID` is a sales order, a purchase order or a transfer depending on the row.
- **More than half of the problems span tables.** Stock balances that aren't the sum of their movements, a payment booked to an unrelated customer, an order sold by someone who was hired later.
- **There are 18 traps.** These look wrong and aren't, and the database says why: negative invoices are credit memos (a code table explains the code), a branch's invoice paid by its head office is normal (a note says so). Six real strangers' payments sit among the head office ones.

A hard question is only fair if it has an answer. So for every column that fits both companies' tables, the ground truth has a query that measures how often the rows agree with the right one and with the wrong one, and [`tests/test_merged.py`](../tests/test_merged.py) runs them all. The database was finished before any model was run on it.

## The systems

| System | LLM calls | What it sees |
|---|---|---|
| `name_heuristic` | 0 | Column names only. `x_id` points at table `x`. |
| `profiler` | 0 | The data only, never a name. Tests every column against every key, plus generic checks. [`profiler.py`](../schema_archaeology/profiler.py) |
| `names_only` | 1 | The table names and nothing else. Whatever it gets right is memory. |
| `single_shot` | 1 | Every table's columns and five rows. No queries. |
| `agent` | up to 60 | The tools. |
| `agent_unverified` | up to 60 | The same tools, but every claim is recorded without the check. The difference to `agent` is what the verifier is worth. |
| `hybrid` | up to 60 | The tools, starting from the profiler's candidates. |

## Scoring

[`score.py`](../schema_archaeology/score.py) is deterministic. There is no LLM judge.

- A relationship is correct if it matches the ground truth exactly (from column, to column, direction).
- An issue is correct if the rows its query returns overlap the planted rows by at least half (Jaccard), on the same table. The wording of the description doesn't matter, and the query can be written any way.
- Everything else a system claims is a false claim, except a short list of true-but-not-planted findings per database (two actors who share a name, for example). Those count neither way, and the same query sent twice is one claim. That list was decided by hand and is in the ground truth files under `[[allowed]]`.
- On `merged`, a false claim that matches one of the 18 `[[traps]]` is also counted as a trap the system fell for. Three of the traps are references that hold only for some rows. A claim that states the condition still counts as false, because the tools have no field for it.

**Verified F1** is the headline: relationships and issues in one pool, precision punishing false claims and recall punishing misses. Every system, including the baselines, submits its claims through the same record tools and the same verifier.

**What was changed after the first runs.** The agent's prompt used to name kinds of problems that the benchmark plants (negative lengths, totals that don't add up), and the one-call baseline's didn't. Now both get the same paragraph: four general kinds, no examples. At the same time, true findings that the first runs had made on Chinook and Sakila went on the `[[allowed]]` list. 66 runs from before that, 60 of them with the cheapest model, aren't in the results. The answer keys haven't changed since.

**What is known to be unfair, and stays.** The profiler's check of text shapes also reads date columns. That was added knowing that the held-out database has mixed date formats. A few true findings still count as false: a postal code in Chinook that lost its leading zero, and four held-out audit entries about deleted records. Two store references in the renamed Sakila can't be told apart from the data, so claiming them is a guess that the key rewards. Changing the key after seeing the results would be worse than leaving it.
