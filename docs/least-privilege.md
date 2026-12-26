# A Postgres role for this tool

The tool only sends SELECTs, in read-only transactions, with a time limit. That stops writes. It does not decide what a SELECT may read. The role does, and whatever a query returns goes to the model's provider and into `trace.jsonl` and `state.json` in the run's folder.

So "a role that can only read" is not enough. A member of `pg_read_all_data` can read `pg_authid`, where the password hashes of all roles are. A superuser's SELECT can read files on the server and end other sessions. `explore` and `mcp` print a warning for both. They don't refuse.

## The role

As the owner of the database. `mapper`, `crm` and `billing` are examples.

```sql
CREATE ROLE mapper LOGIN PASSWORD 'choose-one' CONNECTION LIMIT 2;

-- only the schemas and tables that should be on the map
GRANT USAGE ON SCHEMA crm, billing TO mapper;
GRANT SELECT ON ALL TABLES IN SCHEMA billing TO mapper;

-- a table with personal data: only the columns the map needs
GRANT SELECT (id, name, country) ON crm.customer TO mapper;

-- the tool sets both for every query. This holds for any other program that uses the role
ALTER ROLE mapper SET default_transaction_read_only = on;
ALTER ROLE mapper SET statement_timeout = '30s';
```

`GRANT ... ON ALL TABLES` covers the tables that are there now, not ones made later. If there is a replica, point the tool at it: the profiler counts every column of every table.

## What the tool does with such a role

- `list_tables` shows what the role can read. A partitioned table is listed once, not once more for each partition. Tables that inherit the old way, like sakila's `payment_p2007_01`, are still listed one by one.
- `describe_table` lists every column, because the catalog shows names and types to anyone. Columns the role may not read are named under `not_readable`.
- `sample_rows` returns the readable columns.
- The profiler counts the readable columns and leaves the others out of every check.
- `report.md` marks such a column as "not readable by this role".
- A query that names a withheld column is refused by the database, under any alias: `permission denied for table customer`. This is why the masking is left to the database. A filter in this code would be walked past by `SELECT email AS e`.

## What to know

- **Keep the key column readable.** A problem is recorded with the primary keys of its rows. If the key is withheld, no problem in that table can be recorded, and the profiler prints `left out` for each one it would have found.
- **Row level security is not noticed.** The role then sees part of the rows, and a true relationship can look as if it had orphans.
- **With `--v2`**, the search for other keys that fit reads whole tables. It skips a table with a withheld column and says that not all tables were compared.
- **The catalog stays readable.** Names and types of all tables, and the text of views and functions, can be read by every role of the server. Rows can't.
- **What is written to disk** holds data: `trace.jsonl` and `state.json` hold every row the model saw, `report.json` and `report.md` the queries and the keys of bad rows.

## The benchmark's own role

[`docker/init.sql`](../docker/init.sql) makes `reader` a member of `pg_read_all_data`. That is fine for a test server that holds two sample databases, and it stays as it is because every recorded run was made with it. It gets the warning. Don't copy it for your own database.

[`tests/test_roles.py`](../tests/test_roles.py) makes a role like `mapper` and checks each line of the list above. The SQL on this page was run on Postgres 16.
