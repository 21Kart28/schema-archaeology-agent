# What the LLM systems got wrong, and why

- In 95 runs the agent missed 663 data problems and 334 relationships. Haiku 5.5 missed 955 of the 997, in 65 runs. The most common cause, for 797, is *table read, not reported*: the run read the table and left this out of its report.
- The verifier turned down 49 claims by the agent, 9 of them on the field databases. 7 of the 49 were true.
- With Haiku 5.5 (153 of 249) its false claims are most often *coincidence*: the values fit, but the column belongs to another key. With Opus 5.6 (3 of 3) and Sonnet 5.6 (12 of 14) its false claims are most often *trap*: it looks wrong and the database says why it isn't.
- Of the things in the last table, 3 were missed in every run of the agent, with the verifier or without it, like "phone is a single space in every row" (sakila, 26 runs). `hybrid`, which starts from the profiler's list, found 2 of those at least once.
- `agent_v2` can take a claim back. In 18 runs it missed 371 things, 0 of them because it took back a claim that was right.

Built by `python -m schema_archaeology.misses` from the traces in this folder, the lines above
too. Every miss and every false claim gets one cause, by the rules in
[misses.py](../schema_archaeology/misses.py). The systems didn't all run on the same databases,
so compare the causes within a row, not the totals between rows. A cause that never came up has
no column.

## What was missed

`names_only` isn't in this table. It gets the table names and can't look at anything, so 1,560
of its 1,565 misses would only say *never looked*.

| System | Model | Databases | Runs | Total | turned down | wrong rows | wrong parent | never looked | table read, not reported |
|---|---|---|---|---|---|---|---|---|---|
| single_shot | claude-haiku-5-5 | 8 | 40 | 500 | 34 | 16 | 32 | 0 | 418 |
| single_shot | claude-opus-5-6 | 4 | 12 | 177 | 5 | 4 | 13 | 0 | 155 |
| single_shot | claude-sonnet-5-6 | 4 | 12 | 152 | 5 | 7 | 12 | 0 | 128 |
| agent | claude-haiku-5-5 | 9 | 65 | 955 | 6 | 30 | 155 | 6 | 758 |
| agent | claude-opus-5-6 | 6 | 14 | 21 | 1 | 0 | 0 | 0 | 20 |
| agent | claude-sonnet-5-6 | 6 | 16 | 21 | 1 | 0 | 1 | 0 | 19 |
| agent_unverified | claude-haiku-5-5 | 8 | 40 | 308 | 0 | 6 | 44 | 3 | 255 |
| hybrid | claude-haiku-5-5 | 4 | 20 | 296 | 0 | 6 | 37 | 30 | 223 |
| agent_v2 | claude-haiku-5-5 | 1 | 15 | 371 | 0 | 6 | 42 | 0 | 323 |
| agent_v2 | claude-sonnet-5-6 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| agent_notes | claude-haiku-5-5 | 1 | 10 | 123 | 1 | 4 | 37 | 0 | 81 |

- *turned down*: it was claimed and the verifier said no
- *wrong rows*: it was claimed, but less than half of the rows agree
- *wrong parent*: the column was recorded as pointing somewhere else
- *never looked*: no query or sample touched its table
- *table read, not reported*: the run read the table and left this out of its report

*Read* is one query or one sample. It doesn't mean that the bad rows were ever on the screen.

## What was claimed and is false

The two field databases aren't in this table, because nobody has a full answer key for them.

| System | Model | Databases | Runs | Total | trap | doesn't hold | coincidence | not in the answer key |
|---|---|---|---|---|---|---|---|---|
| names_only | claude-haiku-5-5 | 6 | 30 | 0 | 0 | 0 | 0 | 0 |
| names_only | claude-opus-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| names_only | claude-sonnet-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| single_shot | claude-haiku-5-5 | 6 | 30 | 49 | 6 | 0 | 32 | 11 |
| single_shot | claude-opus-5-6 | 4 | 12 | 25 | 15 | 0 | 5 | 5 |
| single_shot | claude-sonnet-5-6 | 4 | 12 | 21 | 14 | 0 | 3 | 4 |
| agent | claude-haiku-5-5 | 7 | 55 | 249 | 40 | 0 | 153 | 56 |
| agent | claude-opus-5-6 | 4 | 12 | 3 | 3 | 0 | 0 | 0 |
| agent | claude-sonnet-5-6 | 5 | 15 | 14 | 12 | 0 | 2 | 0 |
| agent_unverified | claude-haiku-5-5 | 6 | 30 | 71 | 29 | 4 | 33 | 5 |
| hybrid | claude-haiku-5-5 | 4 | 20 | 67 | 8 | 0 | 40 | 19 |
| agent_v2 | claude-haiku-5-5 | 1 | 15 | 70 | 4 | 0 | 44 | 22 |
| agent_v2 | claude-sonnet-5-6 | 1 | 3 | 0 | 0 | 0 | 0 | 0 |
| agent_notes | claude-haiku-5-5 | 1 | 10 | 58 | 6 | 0 | 37 | 15 |

- *trap*: it looks wrong and the database says why it isn't
- *doesn't hold*: the verifier's check fails (only without the verifier)
- *coincidence*: the values fit, but the column belongs to another key
- *not in the answer key*: it holds, but nobody planted or allowed it

## What the verifier turned down

| System | Model | Databases | Runs | Total | right | wrong | empty column | can't tell |
|---|---|---|---|---|---|---|---|---|
| names_only | claude-haiku-5-5 | 8 | 40 | 46 | 0 | 5 | 41 | 0 |
| names_only | claude-opus-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| names_only | claude-sonnet-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| single_shot | claude-haiku-5-5 | 8 | 40 | 217 | 156 | 5 | 8 | 48 |
| single_shot | claude-opus-5-6 | 4 | 12 | 18 | 16 | 0 | 2 | 0 |
| single_shot | claude-sonnet-5-6 | 4 | 12 | 26 | 26 | 0 | 0 | 0 |
| agent | claude-haiku-5-5 | 9 | 65 | 36 | 22 | 5 | 7 | 2 |
| agent | claude-opus-5-6 | 6 | 14 | 3 | 2 | 1 | 0 | 0 |
| agent | claude-sonnet-5-6 | 6 | 16 | 10 | 9 | 1 | 0 | 0 |
| agent_unverified | claude-haiku-5-5 | 8 | 40 | 14 | 6 | 2 | 5 | 1 |
| hybrid | claude-haiku-5-5 | 4 | 20 | 2 | 2 | 0 | 0 | 0 |
| agent_v2 | claude-haiku-5-5 | 1 | 15 | 13 | 13 | 0 | 0 | 0 |
| agent_v2 | claude-sonnet-5-6 | 1 | 3 | 0 | 0 | 0 | 0 | 0 |
| agent_notes | claude-haiku-5-5 | 1 | 10 | 6 | 6 | 0 | 0 | 0 |

- *right*: the claim isn't in the answer key, or its condition can't be used
- *wrong*: it is in the answer key
- *empty column*: the referring column is null in every row, so the data can't say either way
- *can't tell*: it's about a field database, and its owners' documentation doesn't settle it

For agent_unverified these are the claims the verifier would have turned down, had it been on.

## What the agents miss more than once

How many of its runs on that database missed it, for each model. `agent` counts the runs without
the verifier too. `hybrid` is apart because it starts from the profiler's list, so what it finds
it didn't always find by itself. The cause is the one that most of the agent's misses have, or
the others' if the agent never missed it.

| Database | What | agent | hybrid | agent_v2 | agent_notes | Usual cause, with an example |
|---|---|---|---|---|---|---|
| fresh | Four void checks have a date on which the bank paid them | Haiku 5.5 25 of 25, Sonnet 5.6 1 of 3 | - | Haiku 5.5 15 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 4 of 10 | table read, not reported: [agent run 1, step 6](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L144) |
| chinook | Both Movies and both Audiobooks playlists have no tracks | Haiku 5.5 20 of 20, Opus 5.6 3 of 3, Sonnet 5.6 3 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 6](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L48) |
| sakila | phone is a single space in every row | Haiku 5.5 20 of 20, Opus 5.6 3 of 3, Sonnet 5.6 3 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 1, step 5](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L46) |
| sakila | district is a single space in every row | Haiku 5.5 20 of 20, Opus 5.6 3 of 3, Sonnet 5.6 3 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 5](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L46) |
| fresh | Four vendor invoices were entered and paid twice, once with the dash and once without | Haiku 5.5 25 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 15 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 10 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L156) |
| fresh | Since 2023 two neighbors have been billed for each other's meter | Haiku 5.5 25 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 15 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 9 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| fresh | tCite.LocNo -> parcl.pid | Haiku 5.5 25 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 14 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 10 of 10 | wrong parent: [agent run 1, step 5](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L130) (recorded as tSvcLoc.LocKey) |
| fresh | Seven plan review fees aren't 75% of the building fee | Haiku 5.5 25 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 15 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 7 of 10 | table read, not reported: [agent run 1, step 3](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L48) |
| fresh | Six readings are lower than the one before on the same meter, without a rollover | Haiku 5.5 25 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 14 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 8 of 10 | table read, not reported: [agent run 1, step 4](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L91) |
| fresh | tAcct.BillToRef -> names.nid | Haiku 5.5 24 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 15 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 10 of 10 | wrong parent: [agent run 1, step 5](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L119) (recorded as tCust.CustKey) |
| fresh | Four bills were reissued with a corrected reading, but the wrong one was never cancelled | Haiku 5.5 24 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 15 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 6 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| fresh | tCite.ViolKey -> tCust.CustKey | Haiku 5.5 24 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 13 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 8 of 10 | table read, not reported: [agent run 1, step 8](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L159) |
| fresh | Two radio numbers send readings but belong to no meter | Haiku 5.5 24 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 11 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 9 of 10 | table read, not reported: [agent run 1, step 4](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L91) |
| fresh | tRead.MtrRef -> tMtr.RadioNo | Haiku 5.5 24 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 11 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 9 of 10 | wrong parent: [agent run 1, step 5](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L124) (recorded as tMtr.MtrKey) |
| fresh | pmts.appl -> names.nid | Haiku 5.5 24 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 15 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 10, step 10](fresh/agent@claude-haiku-5-5/run10/trace.jsonl#L95) |
| fresh | Five times two groups have a confirmed booking for the same room at the same time | Haiku 5.5 24 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 13 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 10 | table read, not reported: [agent run 1, step 6](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L143) |
| fresh | Five repeat inspections name a failed inspection of another permit | Haiku 5.5 24 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 11 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 1, step 4](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L84) |
| fresh | pmts.ctr -> names.nid | Haiku 5.5 23 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 13 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 7 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L154) |
| fresh | Eight bills start from a lower reading than the account's last bill ended with | Haiku 5.5 23 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 12 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| fresh | tCite.Officer -> pers.eno | Haiku 5.5 22 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 9 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 6 of 10 | wrong parent: [agent run 1, step 5](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L131) (recorded as tUser.UserKey) |
| fresh | Six closed accounts got another regular bill after their final one | Haiku 5.5 22 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 12 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| fresh | Five checks aren't written for what their voucher says | Haiku 5.5 22 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 12 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 1, step 6](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L144) |
| fresh | Five permits were issued on parcels that had already been split up | Haiku 5.5 22 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 11 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L154) |
| fresh | Five vouchers were approved by someone who may not sign for that much | Haiku 5.5 22 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 10 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L156) |
| fresh | Seven bills were priced at a rate that was no longer in force | Haiku 5.5 22 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 11 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| fresh | Six permits were finalled although their final inspection never passed | Haiku 5.5 22 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 10 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 1, step 7](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L154) |
| fresh | Five card payments for one bill were recorded twice | Haiku 5.5 20 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 13 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 1, step 6](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L146) |
| chinook | Music, Movies, TV Shows and Audiobooks each exist twice with the same tracks | Haiku 5.5 19 of 20, Opus 5.6 0 of 3, Sonnet 5.6 1 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 6](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L48) |
| chinook | Two customer emails are missing the @ | Haiku 5.5 20 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 7](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L53) |
| fresh | Five parcels have a year of construction that can't be one | Haiku 5.5 19 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 9 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 10 | wrong rows: [agent run 10, step 13](fresh/agent@claude-haiku-5-5/run10/trace.jsonl#L105) (it reported 166 rows, the problem has 5: Year built is 0 (a placeholder), which is not a real year (166 parcels).) |
| sakila | active is 0 but activebool is true | Haiku 5.5 11 of 20, Opus 5.6 2 of 3, Sonnet 5.6 3 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent_unverified run 4, step 8](sakila_seeded/agent_unverified@claude-haiku-5-5/run4/trace.jsonl#L55) |
| fresh | Five first offences were charged double | Haiku 5.5 15 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 8 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 10, step 12](fresh/agent@claude-haiku-5-5/run10/trace.jsonl#L101) |
| merged | Four items exist twice, with the part number typed differently | Haiku 5.5 10 of 10, Opus 5.6 3 of 3, Sonnet 5.6 2 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L140) |
| merged | Three clerks report to each other in a circle | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 3 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| sakila | Four payments have a negative amount | Haiku 5.5 13 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | wrong rows: [agent run 1, step 10](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L63) (it reported 28 rows, the problem has 4: Payment amounts of zero or negative (28 rows); a payment must be positive.) |
| merged | SO_HDR.DEPT -> IM_SITE.SITE_ID | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 1 of 3 | Haiku 5.5 5 of 5 | - | - | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L87) (recorded as HR_DEPT.DEPT_ID) |
| fresh | vchr.apprv -> pers.eno | Haiku 5.5 10 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 6 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 11, step 18](fresh/agent@claude-haiku-5-5/run11/trace.jsonl#L162) |
| heldout | Four orders were entered by employees after their termination date | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 9](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L67) |
| merged | Five orders were sold by someone who hadn't been hired yet | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| merged | Five transfers left one site and were never booked in at the other | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L140) |
| merged | Four orders were invoiced twice | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| merged | ORDHED.OREP -> EMPMAS.BDGNO | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L89) (recorded as EMPMAS.EMP) |
| merged | On five orders the commission shares don't add up to 100 percent | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| merged | Seven invoices are due on a day that isn't what their payment terms say | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| merged | Six payments are booked to a customer who has nothing to do with the invoice | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| sakila | store.address_id -> address.address_id | Haiku 5.5 7 of 20, Opus 5.6 3 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| merged | Five contact emails are missing the @ | Haiku 5.5 10 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 7](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L70) |
| nycflights | flights.tailnum -> planes.tailnum | Haiku 5.5 8 of 10, Opus 5.6 1 of 1, Sonnet 5.6 1 of 1 | - | - | - | turned down: [agent run 1, step 7](field/nycflights/agent@claude-haiku-5-5/run1/trace.jsonl#L30) (50094 of 334264 values in flights.tailnum (15%) don't exist in planes.tailnum) |
| heldout | Five customers were created on 1900-01-01 | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| merged | Four rows of the customer cross-reference join two different firms | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 5](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L65) |
| merged | Seven invoices are marked paid but have no receipt | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 17](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L173) |
| merged | Seven stock balances aren't the sum of their movements | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| merged | Six receipts are dated before the order was even placed | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 17](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L173) |
| sakila | Four payments point at rental 1 but were made by customers who didn't rent it | Haiku 5.5 9 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent_unverified run 3, step 10](sakila_seeded/agent_unverified@claude-haiku-5-5/run3/trace.jsonl#L69) |
| sakila | store.manager_staff_id -> staff.staff_id | Haiku 5.5 6 of 20, Opus 5.6 3 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| merged | SO_LN.ITEM -> IM_ITEM.ITEM_ID | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 4 of 5 | - | - | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L96) (recorded as ITMMAS.ITM) |
| merged | Order lines for eight items that were deleted | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| heldout | Three customer emails are missing the @ | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| merged | Five freight bills were entered twice | Haiku 5.5 9 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 7](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L70) |
| merged | Nine journal lines are posted to a heading account | Haiku 5.5 8 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 12](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L147) |
| merged | SO_HDR.CUST -> AR_CUST.CUST_ID | Haiku 5.5 8 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L76) (recorded as CUSMAS.CUS) |
| heldout | Three orders are dated seven years ahead | Haiku 5.5 8 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 9](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L67) |
| heldout | Two vendors exist twice under different numbers | Haiku 5.5 7 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 2, step 3](heldout/agent@claude-haiku-5-5/run2/trace.jsonl#L19) |
| merged | XREF_ITEM.KEY_2 -> IM_ITEM.ITEM_CODE | Haiku 5.5 7 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 4](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L59) |
| sakila | staff.address_id -> address.address_id | Haiku 5.5 7 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 13](sakila_obf/agent@claude-haiku-5-5/run1/trace.jsonl#L93) |
| sakila | staff.store_id -> store.store_id | Haiku 5.5 7 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L29) |
| chinook | Three invoices are dated ten years too late | Haiku 5.5 7 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 4, step 8](chinook_seeded/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| fresh | tBkg.ApprBy -> tUser.UserKey | Haiku 5.5 6 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 9 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | wrong parent: [agent run 1, step 5](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L127) (recorded as pers.eno) |
| merged | Six lines have a discount that was never taken off the amount | Haiku 5.5 6 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 4 of 5 | - | - | table read, not reported: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L154) |
| chinook | Customers 5, 17 and 42 exist twice under different ids | Haiku 5.5 6 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 3 of 5 | - | - | table read, not reported: [agent run 4, step 5](chinook_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L25) |
| fresh | parcl.split -> parcl.pid | Haiku 5.5 6 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 3 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 11, step 20](fresh/agent@claude-haiku-5-5/run11/trace.jsonl#L169) |
| merged | PO_HDR.VEND -> VNDMAS.VND | Haiku 5.5 6 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 3 of 5 | - | - | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L109) (recorded as AP_VEND.VEND_ID) |
| merged | INVHED.IAPL -> INVHED.INV | Haiku 5.5 6 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| merged | Purchase orders to two vendors that were deleted | Haiku 5.5 6 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| merged | COMSPL.SREP -> EMPMAS.EMP | Haiku 5.5 6 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | table read, not reported: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| merged | Five customers exist twice, with the name and tax id typed differently | Haiku 5.5 5 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 2, step 33](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L215) |
| merged | Six items have two prices for the same weeks | Haiku 5.5 5 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 4, step 6](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L61) |
| merged | COMSPL.SORD -> ORDHED.ORD | Haiku 5.5 5 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | table read, not reported: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| merged | PO_LN.ITEM -> IM_ITEM.ITEM_ID | Haiku 5.5 5 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | wrong parent: [agent run 2, step 10](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L85) (recorded as ITMMAS.ITM) |
| sakila | Three films are 0 minutes long | Haiku 5.5 5 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 2, step 11](sakila_obf/agent@claude-haiku-5-5/run2/trace.jsonl#L66) |
| fresh | tFac.ParcelNo -> parcl.apn | Haiku 5.5 4 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 4 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 1, step 3](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L70) |
| merged | Five rows of the item cross-reference name an item code that doesn't exist | Haiku 5.5 4 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 4](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L59) |
| merged | GL_JRNL.POSTED_BY -> HR_PERS.PERS_ID | Haiku 5.5 4 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 12](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L148) |
| merged | XREF_CUST.KEY_1 -> CUSMAS.CUS | Haiku 5.5 4 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 4, step 7](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L63) |
| merged | XREF_ITEM.KEY_1 -> ITMMAS.SKU | Haiku 5.5 4 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 4](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L59) |
| sakila | film.language_id -> language.language_id | Haiku 5.5 4 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 4, step 7](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L57) |
| sakila | Customers 21, 148 and 305 exist twice under different ids | Haiku 5.5 4 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 4 of 5 | - | - | table read, not reported: [agent_unverified run 2, step 7](sakila_seeded/agent_unverified@claude-haiku-5-5/run2/trace.jsonl#L53) |
| merged | COST_CTR.OWNER -> HR_PERS.PERS_ID | Haiku 5.5 4 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 3 of 5 | - | - | table read, not reported: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| heldout | Three customers exist twice under different numbers | Haiku 5.5 4 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 4, step 14](heldout/agent@claude-haiku-5-5/run4/trace.jsonl#L75) |
| sakila | Five rentals were returned before they were rented | Haiku 5.5 4 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| heldout | Seven shipment dates are MM/DD/YYYY instead of YYYY-MM-DD | Haiku 5.5 4 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 6](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L51) |
| merged | PO_HDR.BUYER -> HR_PERS.PERS_ID | Haiku 5.5 3 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| merged | XREF_CUST.KEY_2 -> AR_CUST.CUST_ID | Haiku 5.5 3 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 4, step 7](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L63) |
| sakila | payment.customer_id -> customer.customer_id | Haiku 5.5 3 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L52) (recorded as t_07.c_064) |
| sakila | rental.customer_id -> customer.customer_id | Haiku 5.5 3 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L53) (recorded as t_09.c_080) |
| merged | Six journal entries don't balance | Haiku 5.5 3 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 4 of 5 | - | - | wrong rows: [agent run 5, step 11](merged/agent@claude-haiku-5-5/run5/trace.jsonl#L152) (it reported 105 rows, the problem has 6: Journal entry does not balance: total debits differ from total credits across its GL_LINE rows.) |
| sakila | customer.store_id -> store.store_id | Haiku 5.5 3 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 4 of 5 | - | - | table read, not reported: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L63) |
| sakila | inventory.store_id -> store.store_id | Haiku 5.5 3 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 4 of 5 | - | - | table read, not reported: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| fresh | insp.insr -> pers.eno | Haiku 5.5 3 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 2 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 10, step 7](fresh/agent@claude-haiku-5-5/run10/trace.jsonl#L73) |
| sakila | Six payments were taken by staff member 3, and there are only two | Haiku 5.5 3 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| sakila | payment.staff_id -> staff.staff_id | Haiku 5.5 3 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| sakila | rental.staff_id -> staff.staff_id | Haiku 5.5 3 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| merged | Seven orders are marked cancelled but were shipped and invoiced | Haiku 5.5 3 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | table read, not reported: [agent run 5, step 13](merged/agent@claude-haiku-5-5/run5/trace.jsonl#L166) |
| merged | AR_CUST.ACCT_MGR -> EMPMAS.EMP | Haiku 5.5 3 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | wrong parent: [agent run 2, step 14](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L138) (recorded as HR_PERS.PERS_ID) |
| merged | CUSMAS.CREP -> EMPMAS.EMP | Haiku 5.5 3 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | wrong parent: [agent run 2, step 10](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L75) (recorded as HR_PERS.PERS_ID) |
| merged | INVHED.ITRM -> TRMMAS.TRM | Haiku 5.5 3 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 2, step 26](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L194) |
| sakila | payment.rental_id -> rental.rental_id | Haiku 5.5 3 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| fresh | pmts.issby -> pers.eno | Haiku 5.5 2 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 6 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 14, step 47](fresh/agent@claude-haiku-5-5/run14/trace.jsonl#L251) |
| fresh | glac.hdr -> glac.gl | Haiku 5.5 2 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 3 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 14, step 11](fresh/agent@claude-haiku-5-5/run14/trace.jsonl#L108) |
| fresh | pmts.pid -> parcl.pid | Haiku 5.5 2 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 1 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 10 | table read, not reported: [agent run 10, step 10](fresh/agent@claude-haiku-5-5/run10/trace.jsonl#L95) |
| merged | CSHRCT.RINV -> INVHED.INV | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 3, step 13](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L146) |
| merged | Four yearly budget figures aren't the sum of their months | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 2, step 11](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L104) |
| merged | SHPHED.SORD -> ORDHED.ORD | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 3, step 13](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L146) |
| merged | Three people left the company before they joined | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 4, step 6](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L61) |
| merged | IM_ITEM.VEND_ID -> AP_VEND.VEND_ID | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | table read, not reported: [agent run 2, step 28](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L202) |
| merged | ITMMAS.IVND -> VNDMAS.VND | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | wrong parent: [agent run 4, step 8](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L102) (recorded as AP_VEND.VEND_ID) |
| chinook | track.album_id -> album.album_id | Haiku 5.5 2 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 5, step 14](chinook_obf/agent@claude-haiku-5-5/run5/trace.jsonl#L76) |
| chinook | track.genre_id -> genre.genre_id | Haiku 5.5 2 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | wrong parent: [agent run 5, step 4](chinook_obf/agent@claude-haiku-5-5/run5/trace.jsonl#L37) (recorded as t_08.c_004) |
| fresh | chk.vch -> vchr.vch | Haiku 5.5 2 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 0 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 14, step 35](fresh/agent@claude-haiku-5-5/run14/trace.jsonl#L218) |
| heldout | Four items have a negative standard cost | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| merged | AR_CONT.CUST -> AR_CUST.CUST_ID | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | wrong parent: [agent run 2, step 12](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L123) (recorded as CUSMAS.CUS) |
| merged | CUSMAS.CTRM -> TRMMAS.TRM | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 2, step 33](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L215) |
| merged | PRCLST.PITM -> ITMMAS.ITM | Haiku 5.5 2 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L143) |
| sakila | Actor 5 was deleted but is still listed in 29 films | Haiku 5.5 2 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 4, step 4](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L48) |
| sakila | film_actor.actor_id -> actor.actor_id | Haiku 5.5 2 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | table read, not reported: [agent run 4, step 4](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L48) |
| sakila | inventory.film_id -> film.film_id | Haiku 5.5 2 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 5 | - | - | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L54) (recorded as t_06.c_077) |
| merged | SO_HDR.SALES_ID -> HR_PERS.PERS_ID | Haiku 5.5 1 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent_unverified run 5, step 10](merged/agent_unverified@claude-haiku-5-5/run5/trace.jsonl#L135) |
| sakila | customer.address_id -> address.address_id | Haiku 5.5 1 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L63) |
| sakila | film_category.film_id -> film.film_id | Haiku 5.5 1 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [agent run 4, step 4](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L42) |
| fresh | feesch.dno -> dept.dno | Haiku 5.5 1 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 2 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 14, step 11](fresh/agent@claude-haiku-5-5/run14/trace.jsonl#L106) |
| fresh | insp.pno -> pmts.pno | Haiku 5.5 1 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 2 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 20, step 11](fresh/agent@claude-haiku-5-5/run20/trace.jsonl#L105) |
| fresh | tFac.MgrUser -> tUser.UserKey | Haiku 5.5 1 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 2 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 14, step 47](fresh/agent@claude-haiku-5-5/run14/trace.jsonl#L251) |
| merged | AR_INV.SO_ID -> SO_HDR.SO_ID | Haiku 5.5 1 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 2 of 5 | - | - | table read, not reported: [agent run 3, step 14](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L151) |
| chinook | Four tracks have a negative length | Haiku 5.5 1 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | table read, not reported: [agent run 1, step 17](chinook_obf/agent@claude-haiku-5-5/run1/trace.jsonl#L71) |
| chinook | track.media_type_id -> media_type.media_type_id | Haiku 5.5 1 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | wrong parent: [agent_unverified run 2, step 8](chinook_obf/agent_unverified@claude-haiku-5-5/run2/trace.jsonl#L50) (recorded as t_03.c_014) |
| fresh | insp.prev -> insp.ino | Haiku 5.5 1 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 1 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 6, step 7](fresh/agent@claude-haiku-5-5/run6/trace.jsonl#L87) |
| fresh | tBkg.SeriesOf -> tBkg.BkgNo | Haiku 5.5 1 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 1 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 6, step 18](fresh/agent@claude-haiku-5-5/run6/trace.jsonl#L114) |
| fresh | tSvcLoc.ParcelNo -> parcl.apn | Haiku 5.5 1 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 1 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent run 1, step 4](fresh/agent@claude-haiku-5-5/run1/trace.jsonl#L92) |
| merged | IM_STOCK.ITEM_ID -> IM_ITEM.ITEM_ID | Haiku 5.5 1 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | wrong parent: [agent run 2, step 12](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L112) (recorded as ITMMAS.ITM) |
| merged | IM_TXN.ITEM_ID -> IM_ITEM.ITEM_ID | Haiku 5.5 1 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | wrong parent: [agent run 2, step 12](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L114) (recorded as ITMMAS.ITM) |
| merged | INVHED.IORD -> ORDHED.ORD | Haiku 5.5 1 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | table read, not reported: [agent run 3, step 13](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L146) |
| merged | SO_SHIP.SO_ID -> SO_HDR.SO_ID | Haiku 5.5 1 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | table read, not reported: [agent run 3, step 12](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L142) |
| merged | WHSMAS.WMGR -> EMPMAS.EMP | Haiku 5.5 1 of 10, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 1 of 5 | - | - | table read, not reported: [agent run 2, step 11](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L104) |
| chinook | customer.support_rep_id -> employee.employee_id | Haiku 5.5 0 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | wrong parent: [hybrid run 1, step 8](chinook_obf/hybrid@claude-haiku-5-5/run1/trace.jsonl#L52) (recorded as t_10.c_017) |
| chinook | employee.reports_to -> employee.employee_id | Haiku 5.5 0 of 20, Opus 5.6 0 of 3, Sonnet 5.6 0 of 3 | Haiku 5.5 5 of 5 | - | - | table read, not reported: [hybrid run 1, step 7](chinook_obf/hybrid@claude-haiku-5-5/run1/trace.jsonl#L50) |
| fresh | Nine permits are for three parcels that don't exist | Haiku 5.5 0 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 2 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | table read, not reported: [agent_v2 run 11, step 21](fresh/agent_v2@claude-haiku-5-5/run11/trace.jsonl#L119) |
| fresh | tRcpt.Cashier -> tUser.UserKey | Haiku 5.5 0 of 25, Sonnet 5.6 0 of 3 | - | Haiku 5.5 2 of 15, Sonnet 5.6 0 of 3 | Haiku 5.5 0 of 10 | wrong parent: [agent_v2 run 10, step 8](fresh/agent_v2@claude-haiku-5-5/run10/trace.jsonl#L97) (recorded as pers.eno) |
