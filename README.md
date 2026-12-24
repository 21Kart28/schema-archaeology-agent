# schema-archaeology-agent

An agent that gets dropped into a Postgres or SQLite database it has never seen and has to figure out what's in there: how the tables relate, what the columns mean, and where the data is broken (orphaned foreign keys, duplicates, values that make no sense).

The rule is that every claim has to be backed by a query the agent ran. No guessing from column names.

## Plan

The agent only gets four read-only tools:

- `list_tables`
- `describe_table`
- `sample_rows`
- `run_select` (SELECT only, single statement, row limit, timeout)

I'm testing against Sakila and Chinook, plus one messy real-world dataset later. Each one gets a hand-written ground truth file and some problems I seed on purpose, so I can score:

- relationship precision / recall
- how many seeded issues it finds
- claims it made that aren't true
- queries per confirmed fact

Build order is databases and tools first, then ground truth, then scoring, and the agent loop last. Otherwise there's nothing to measure the agent against.

## Setup

```
cp .env.example .env
docker compose up -d --wait
python scripts/load_samples.py
python scripts/seed_issues.py
```

On Windows use `py` instead of `python` if it isn't on your PATH.

This starts Postgres and loads Chinook and Sakila as two databases. It also saves a SQLite copy of Chinook in `data/`.

`seed_issues.py` makes a second copy of each, `chinook_seeded` and `sakila_seeded`, with known problems planted and the declared foreign keys removed. Otherwise the agent could read the relationships straight from the schema.

The tools log in as `reader`, a role that can only read. It gets created the first time the container starts, so if you have an older volume run `docker compose down -v` first.

## Usage

```
pip install -e ".[dev]"
schema-archaeology data/chinook.sqlite tables
schema-archaeology data/chinook.sqlite describe Album
schema-archaeology postgresql://reader:reader@localhost:5432/sakila sample film
schema-archaeology data/chinook.sqlite select "SELECT count(*) FROM Track"
```

To score a report from the agent:

```
python -m schema_archaeology.score report.json postgresql://reader:reader@localhost:5432/chinook_seeded chinook_seeded
```

The report format is at the top of `schema_archaeology/score.py`. An issue counts as found when its query returns at least half of the same rows as the ground truth query, so the wording of the description doesn't matter. Relationships need to cite a query that touches both tables.

Run the tests with `pytest`. The Postgres tests are skipped if the container isn't up.

## Status

All four tools work on both databases and can be called from the command line. The ground truth for both, and the seeded problems, are in `ground_truth/`, and reports can be scored against them. No agent yet.
