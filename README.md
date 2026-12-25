# schema-archaeology-agent

Point it at a database nobody documented and it tells you how the tables relate and where the data is broken, with a query you can re-run behind every claim.

It's an LLM agent with read-only tools, plus the part that usually gets skipped: a benchmark with planted problems, baselines with no LLM in them, and a scorer that doesn't take the model's word for anything.

```
schema-archaeology data/heldout.sqlite profile            # no LLM, no key, runs in a second
schema-archaeology data/heldout.sqlite explore -o run     # the agent, needs a Claude API key
```

Both write `report.md`: a relationship diagram, a data dictionary, and every problem found with the SQL that proves it.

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

The model never touches the database. It asks for tool calls and the loop in [`agent.py`](schema_archaeology/agent.py) runs them. It's a plain loop on the Anthropic SDK, no agent framework, about 60 lines.

Three things keep it honest:

1. **Read-only, three layers deep.** A check that the query starts with SELECT (for a readable error, not for safety), read-only connections with a SQLite authorizer and a 5 second timeout, and in Postgres a `reader` role that can't write even if the first two fail. See [`db.py`](schema_archaeology/db.py).
2. **Claims only count through record tools.** Nothing is parsed out of prose. A relationship or an issue exists only if the model called `record_relationship` or `record_issue`.
3. **The verifier re-checks every claim** ([`verify.py`](schema_archaeology/verify.py)). For a relationship it ignores whatever the model saw and runs its own query: the parent column must be unique, the child must have values, and at most 5% of them may point nowhere. For an issue it re-runs the model's query, which must return rows, and those rows must be real primary keys of the table. Rejected claims go back to the model with the reason.

The run stops when the model calls `finish` or a budget runs out (steps, tokens, seconds or dollars). Findings are saved as they're accepted, so a run that hits its budget keeps what it found.

## The benchmark

Scoring an agent on Chinook and Sakila alone would prove very little, for three reasons. Each one has a fix in this repo.

**Models have memorized these databases.** Chinook and Sakila are in every model's training data. So besides the plain copies there are obfuscated ones ([`scripts/obfuscate.py`](scripts/obfuscate.py)): same rows, but tables are `t_01`, `t_02` and columns `c_001`, `c_002`, in shuffled order, with views, functions and types removed. And there's a held-out database that exists nowhere else ([`scripts/make_heldout.py`](scripts/make_heldout.py)): 13 tables of an imaginary parts distributor with names like `CUSTMAST.SLSREP` and `ORDHDR.ENTRD_BY`, generated from a fixed seed. Nothing is tuned on it. The `names_only` system measures memorization directly: one model call that sees only the table names.

**Names give the answer away.** `album.artist_id` points at `artist.artist_id`, and string matching finds that. The `name_heuristic` baseline does exactly this, and the results below show what it's worth once the names are gone.

**The planted problems are few.** There are 53 relationships and 35 planted issues across the three databases. LLM systems are run 3 times each and reported as a mean with the range, never as a single run.

| Database | Tables | Relationships | Issues | What it's for |
|---|---|---|---|---|
| `chinook_seeded`, `sakila_seeded` | 11, 21 | 11, 22 | 9, 11 | Real names. Easy mode, and what a memorizing model looks like. |
| `chinook_obf`, `sakila_obf` | 11, 15 | 11, 22 | 9, 11 | Same data, meaningless names. Development set. |
| `heldout` | 13 | 20 | 15 | Never seen by any model, never tuned on. The exam. |

The issues are orphaned references, duplicates, impossible values (negative lengths, dates in the future, emails without an @) and contradictions (a total that isn't the sum of its lines, an order entered by someone who had already left). Declared foreign keys are dropped everywhere, so relationships have to be found in the data.

### Scoring

[`score.py`](schema_archaeology/score.py) is deterministic. There is no LLM judge.

- A relationship is correct if it matches the ground truth exactly (from column, to column, direction).
- An issue is correct if the rows its query returns overlap the planted rows by at least half (Jaccard), on the same table. The wording of the description doesn't matter, and the query can be written any way.
- Everything else a system claims is a false claim, except a short list of true-but-not-planted findings per database (two actors who share a name, for example). Those count neither way. That list was decided by hand and is in the ground truth files under `[[allowed]]`.

**Verified F1** is the headline: relationships and issues in one pool, precision punishing false claims and recall punishing misses. Every system, including the baselines, submits its claims through the same record tools and the same verifier.

## Results

<!-- results:start -->
**chinook_seeded**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.62 | 1.00 | 0.45 | 82% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.83 | 0.94 | 0.75 | 91% | 56% | 1.0 | 0.0 | - | - |

**sakila_seeded**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.77 | 1.00 | 0.62 | 95% | 0% | 0.0 | 24.0 | - | - |
| profiler | - | 1 | 0.60 | 0.55 | 0.66 | 57% | 82% | 17.0 | 0.0 | - | - |

**chinook_obf**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.00 | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.83 | 0.94 | 0.75 | 91% | 56% | 1.0 | 0.0 | - | - |

**sakila_obf**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.00 | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.60 | 0.55 | 0.66 | 57% | 82% | 17.0 | 0.0 | - | - |

**heldout**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.54 | 1.00 | 0.37 | 65% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.71 | 0.77 | 0.66 | 80% | 47% | 7.0 | 0.0 | - | - |

<!-- results:end -->

The table is generated from the files in [`results/`](results/) by `python -m schema_archaeology.evaluate`, and CI fails if the no-LLM rows can't be reproduced.

**So far only the two systems with no LLM have been run.** The LLM systems (`names_only`, `single_shot`, `agent`, `hybrid`) are built and tested with a scripted fake model, but have not been run against a real one yet, so there are no numbers for them here.

What the no-LLM rows already show:

- **Name matching is worthless without names.** `name_heuristic` scores 0.62 and 0.77 on the plain databases and 0.00 on the obfuscated ones.
- **The profiler doesn't care about names.** It scores the same on the plain and obfuscated copies (0.83 and 0.60), because it only measures the data. On Chinook it's a strong baseline that an agent may not beat on relationships.
- **The profiler falls for coincidences.** On Sakila its precision is 0.55: `customer_id` values 1-599 fit `city_id` 1-600 better than they fit `customer`, and it can't tell two-row tables apart. On the held-out database it decides line numbers 1-5 refer to warehouses 1-6.
- **The profiler can't see meaning.** It finds orphans, duplicates and impossible values, and misses every problem that needs to know what a column is for: totals that don't add up, emails without an @, dates in the wrong format.

The last two are the space an LLM has to win in. Whether it does is what the missing rows will say.

## Demo site

[`demo/`](demo/) is a small React and TypeScript site that shows these results as a grid (every planted item against every system) and replays any run step by step: each tool call, the SQL, what came back, and which claims the verifier accepted or sent back. It reads the committed files in `results/` and computes nothing live.

```
cd demo
npm install
npm run dev
```

## The systems

| System | LLM calls | What it sees |
|---|---|---|
| `name_heuristic` | 0 | Column names only. `x_id` points at table `x`. |
| `profiler` | 0 | The data only, never a name. Tests every column against every key, plus generic checks. [`profiler.py`](schema_archaeology/profiler.py) |
| `names_only` | 1 | The table names and nothing else. Whatever it gets right is memory. |
| `single_shot` | 1 | Every table's columns and five rows. No queries. |
| `agent` | up to 60 | The tools. |
| `hybrid` | up to 60 | The tools, starting from the profiler's candidates. |

## Setup

The held-out database needs nothing but Python:

```
pip install -e ".[dev]"
python scripts/make_heldout.py
schema-archaeology data/heldout.sqlite profile -o out
pytest
```

On Windows use `py` instead of `python` if it isn't on your PATH. Tests that need Postgres are skipped when it isn't running.

For the full benchmark, start Postgres and build the other databases:

```
cp .env.example .env
docker compose up -d --wait
python scripts/load_samples.py     # downloads Chinook and Sakila
python scripts/seed_issues.py      # chinook_seeded, sakila_seeded
python scripts/obfuscate.py        # chinook_obf, sakila_obf
python -m schema_archaeology.evaluate
```

The tools log in as `reader`, a role that can only read. It's created the first time the container starts, so if you have an older volume run `docker compose down -v` first.

To run the agent you need a Claude API key:

```
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
schema-archaeology data/heldout.sqlite explore -o run --max-usd 2
python -m schema_archaeology.evaluate --systems agent,hybrid --runs 3 --max-usd 10
```

`--max-usd` is a hard stop. Costs are estimated from token counts and the prices in [`llm.py`](schema_archaeology/llm.py), so check them against your usage page. The same evaluation can be run from the Actions tab (workflow "eval") with the key stored as a repository secret.

## Other commands

```
schema-archaeology data/chinook.sqlite tables
schema-archaeology data/chinook.sqlite describe Album
schema-archaeology postgresql://reader:reader@localhost:5432/sakila sample film
schema-archaeology data/chinook.sqlite select "SELECT count(*) FROM Track"
python -m schema_archaeology.score report.json postgresql://reader:reader@localhost:5432/chinook_seeded chinook_seeded
```

## Layout

```
schema_archaeology/
  db.py         read-only access to SQLite and Postgres
  tools.py      the tools the model can call, and the notebook its findings go in
  verify.py     the checks every claim has to pass
  llm.py        the Claude client, and a fake one that replays a script
  agent.py      the loop, the budgets and the trace
  profiler.py   the no-LLM baseline
  baselines.py  name heuristic and the one-call baselines
  score.py      report + ground truth -> Verified F1
  evaluate.py   runs every system on every database, writes results/
  report.py     findings -> Markdown with a diagram
ground_truth/   relationships and planted issues for each database
scripts/        build the databases
tests/          276 tests, the agent ones run on a fake model with no network
demo/           the replay site
```

## Limits

- The verifier checks that a claim is consistent with the data. It can't know that a relationship is backwards or a coincidence. That's what the scorer and the ground truth are for.
- Renaming hides the schema, not the data. A model can still recognize "AC/DC" in an obfuscated Chinook and recall the rest. The held-out database is the answer to that.
- Row-overlap scoring can't tell two different problems on exactly the same rows apart, so the ground truth avoids planting those (a test checks it for the held-out database).
- Databases here have at most 21 tables and 16,000 rows per table. A 500-table production schema would need sampling and a way to choose which tables to look at first. The profiler-first hybrid is the starting point for that.
- Postgres and SQLite only.
