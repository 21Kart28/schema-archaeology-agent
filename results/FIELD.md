# Field test: two public databases nobody planted anything in

Written by `python -m schema_archaeology.fieldtest` from the runs in `results/field/`, one row
per run. The owners of OurAirports and nycflights13 document which column refers to which
table, so that much is counted. There is no answer key for the data problems, so they are
counted and not judged. What this showed is in the
[README](../README.md#on-databases-nobody-planted-anything-in).

| Database | System | Run | Documented references found | Rejected by our verifier although documented | Other relationships claimed | Issues claimed, not checked |
|---|---|---|---|---|---|---|
| nycflights | agent@claude-haiku-5-5 | 1 | 3 of 4 | 1 | 0 | 4 |
| nycflights | agent@claude-haiku-5-5 | 2 | 3 of 4 | 1 | 0 | 3 |
| nycflights | agent@claude-haiku-5-5 | 3 | 3 of 4 | 1 | 0 | 2 |
| nycflights | agent@claude-haiku-5-5 | 4 | 3 of 4 | 1 | 0 | 2 |
| nycflights | agent@claude-haiku-5-5 | 5 | 3 of 4 | 1 | 0 | 2 |
| nycflights | agent@claude-opus-5-6 | 1 | 3 of 4 | 1 | 0 | 11 |
| nycflights | agent@claude-sonnet-5-6 | 1 | 3 of 4 | 1 | 0 | 5 |
| nycflights | agent_unverified@claude-haiku-5-5 | 1 | 4 of 4 | 0 | 0 | 2 |
| nycflights | agent_unverified@claude-haiku-5-5 | 2 | 4 of 4 | 0 | 0 | 3 |
| nycflights | agent_unverified@claude-haiku-5-5 | 3 | 3 of 4 | 0 | 0 | 1 |
| nycflights | agent_unverified@claude-haiku-5-5 | 4 | 3 of 4 | 0 | 0 | 3 |
| nycflights | agent_unverified@claude-haiku-5-5 | 5 | 3 of 4 | 0 | 0 | 6 |
| nycflights | name_heuristic | 1 | 1 of 4 | 1 | 0 | 0 |
| nycflights | names_only@claude-haiku-5-5 | 1 | 3 of 4 | 1 | 0 | 0 |
| nycflights | names_only@claude-haiku-5-5 | 2 | 3 of 4 | 1 | 0 | 0 |
| nycflights | names_only@claude-haiku-5-5 | 3 | 3 of 4 | 1 | 0 | 0 |
| nycflights | names_only@claude-haiku-5-5 | 4 | 3 of 4 | 1 | 0 | 0 |
| nycflights | names_only@claude-haiku-5-5 | 5 | 3 of 4 | 1 | 0 | 0 |
| nycflights | profiler | 1 | 1 of 4 | 0 | 0 | 4 |
| nycflights | single_shot@claude-haiku-5-5 | 1 | 3 of 4 | 1 | 0 | 1 |
| nycflights | single_shot@claude-haiku-5-5 | 2 | 3 of 4 | 1 | 0 | 0 |
| nycflights | single_shot@claude-haiku-5-5 | 3 | 3 of 4 | 1 | 0 | 0 |
| nycflights | single_shot@claude-haiku-5-5 | 4 | 3 of 4 | 1 | 0 | 0 |
| nycflights | single_shot@claude-haiku-5-5 | 5 | 3 of 4 | 1 | 0 | 0 |
| ourairports | agent@claude-haiku-5-5 | 1 | 9 of 9 | 0 | 0 | 4 |
| ourairports | agent@claude-haiku-5-5 | 2 | 9 of 9 | 0 | 0 | 4 |
| ourairports | agent@claude-haiku-5-5 | 3 | 8 of 9 | 0 | 0 | 5 |
| ourairports | agent@claude-haiku-5-5 | 4 | 9 of 9 | 0 | 0 | 7 |
| ourairports | agent@claude-haiku-5-5 | 5 | 9 of 9 | 0 | 0 | 5 |
| ourairports | agent@claude-opus-5-6 | 1 | 9 of 9 | 0 | 0 | 22 |
| ourairports | agent_unverified@claude-haiku-5-5 | 1 | 9 of 9 | 0 | 0 | 5 |
| ourairports | agent_unverified@claude-haiku-5-5 | 2 | 9 of 9 | 0 | 0 | 3 |
| ourairports | agent_unverified@claude-haiku-5-5 | 3 | 9 of 9 | 0 | 0 | 5 |
| ourairports | agent_unverified@claude-haiku-5-5 | 4 | 9 of 9 | 0 | 0 | 6 |
| ourairports | agent_unverified@claude-haiku-5-5 | 5 | 9 of 9 | 0 | 0 | 5 |
| ourairports | name_heuristic | 1 | 0 of 9 | 0 | 0 | 0 |
| ourairports | names_only@claude-haiku-5-5 | 1 | 5 of 9 | 0 | 0 | 0 |
| ourairports | names_only@claude-haiku-5-5 | 2 | 8 of 9 | 0 | 0 | 0 |
| ourairports | names_only@claude-haiku-5-5 | 3 | 9 of 9 | 0 | 0 | 0 |
| ourairports | names_only@claude-haiku-5-5 | 4 | 6 of 9 | 0 | 0 | 0 |
| ourairports | names_only@claude-haiku-5-5 | 5 | 9 of 9 | 0 | 0 | 0 |
| ourairports | profiler | 1 | 6 of 9 | 0 | 0 | 19 |
| ourairports | single_shot@claude-haiku-5-5 | 1 | 5 of 9 | 0 | 0 | 2 |
| ourairports | single_shot@claude-haiku-5-5 | 2 | 8 of 9 | 0 | 0 | 2 |
| ourairports | single_shot@claude-haiku-5-5 | 3 | 6 of 9 | 0 | 0 | 3 |
| ourairports | single_shot@claude-haiku-5-5 | 4 | 8 of 9 | 0 | 0 | 1 |
| ourairports | single_shot@claude-haiku-5-5 | 5 | 6 of 9 | 0 | 0 | 3 |
