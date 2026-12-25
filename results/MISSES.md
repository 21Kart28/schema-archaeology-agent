# What the LLM systems got wrong, and why

Built by `python -m schema_archaeology.misses` from the traces in this folder. Every miss and
every false claim gets one cause, decided by the rules at the top of
[misses.py](../schema_archaeology/misses.py). The systems didn't all run on the same databases,
so compare the causes within a row, not the totals between rows.

## What was missed

| System | Model | Databases | Runs | Total | turned down | wrong rows | wrong parent | never looked | ran out | looked and didn't say |
|---|---|---|---|---|---|---|---|---|---|---|
| names_only | claude-haiku-5-5 | 8 | 40 | 1043 | 5 | 0 | 0 | 1038 | 0 | 0 |
| names_only | claude-opus-5-6 | 3 | 9 | 261 | 0 | 0 | 0 | 261 | 0 | 0 |
| names_only | claude-sonnet-5-6 | 3 | 9 | 261 | 0 | 0 | 0 | 261 | 0 | 0 |
| single_shot | claude-haiku-5-5 | 8 | 40 | 500 | 34 | 16 | 32 | 0 | 0 | 418 |
| single_shot | claude-opus-5-6 | 3 | 9 | 90 | 0 | 0 | 0 | 0 | 0 | 90 |
| single_shot | claude-sonnet-5-6 | 3 | 9 | 69 | 0 | 0 | 0 | 0 | 0 | 69 |
| agent | claude-haiku-5-5 | 8 | 40 | 311 | 6 | 10 | 42 | 6 | 0 | 247 |
| agent | claude-opus-5-6 | 5 | 11 | 18 | 0 | 0 | 0 | 0 | 0 | 18 |
| agent | claude-sonnet-5-6 | 3 | 9 | 13 | 0 | 0 | 0 | 0 | 0 | 13 |
| agent_unverified | claude-haiku-5-5 | 8 | 37 | 207 | 0 | 4 | 27 | 3 | 0 | 173 |

## What was claimed and is false

The two field databases aren't in this table, because nobody has a full answer key for them.

| System | Model | Databases | Runs | Total | trap | doesn't hold | coincidence | not in the answer key |
|---|---|---|---|---|---|---|---|---|
| names_only | claude-haiku-5-5 | 8 | 40 | 0 | 0 | 0 | 0 | 0 |
| names_only | claude-opus-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| names_only | claude-sonnet-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| single_shot | claude-haiku-5-5 | 8 | 40 | 49 | 6 | 0 | 32 | 11 |
| single_shot | claude-opus-5-6 | 3 | 9 | 4 | 0 | 0 | 0 | 4 |
| single_shot | claude-sonnet-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| agent | claude-haiku-5-5 | 8 | 40 | 73 | 17 | 0 | 40 | 16 |
| agent | claude-opus-5-6 | 5 | 11 | 0 | 0 | 0 | 0 | 0 |
| agent | claude-sonnet-5-6 | 3 | 9 | 2 | 0 | 0 | 2 | 0 |
| agent_unverified | claude-haiku-5-5 | 8 | 37 | 37 | 12 | 1 | 22 | 2 |

## What the verifier turned down

*right*: the claim isn't in the answer key. *wrong*: it is. *empty column*: the referring column
is null in every row, so the data can't say either way. *can't tell*:
a claim about a field database that its owners' documentation doesn't settle. For
agent_unverified these are the claims the verifier would have turned down, had it been on.

| System | Model | Databases | Runs | Total | right | wrong | empty column | can't tell |
|---|---|---|---|---|---|---|---|---|
| names_only | claude-haiku-5-5 | 8 | 40 | 46 | 0 | 5 | 41 | 0 |
| names_only | claude-opus-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| names_only | claude-sonnet-5-6 | 3 | 9 | 0 | 0 | 0 | 0 | 0 |
| single_shot | claude-haiku-5-5 | 8 | 40 | 217 | 156 | 5 | 8 | 48 |
| single_shot | claude-opus-5-6 | 3 | 9 | 2 | 0 | 0 | 2 | 0 |
| single_shot | claude-sonnet-5-6 | 3 | 9 | 7 | 7 | 0 | 0 | 0 |
| agent | claude-haiku-5-5 | 8 | 40 | 29 | 15 | 5 | 7 | 2 |
| agent | claude-opus-5-6 | 5 | 11 | 0 | 0 | 0 | 0 | 0 |
| agent | claude-sonnet-5-6 | 3 | 9 | 2 | 2 | 0 | 0 | 0 |
| agent_unverified | claude-haiku-5-5 | 8 | 37 | 10 | 2 | 2 | 5 | 1 |

## What the agents miss more than once

The systems that explore, over all their runs. *Looked and didn't say* means the table was
queried. It doesn't mean the bad rows were ever on the screen.

| Missed | Database | What | By model | Usual cause, with an example |
|---|---|---|---|---|
| 26 | chinook | Both Movies and both Audiobooks playlists have no tracks | haiku-5-5 20 of 20, opus-5-6 3 of 3, sonnet-5-6 3 of 3 | looked and didn't say: [agent run 1, step 6](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L48) |
| 26 | sakila | district is a single space in every row | haiku-5-5 20 of 20, opus-5-6 3 of 3, sonnet-5-6 3 of 3 | looked and didn't say: [agent run 1, step 5](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L46) |
| 26 | sakila | phone is a single space in every row | haiku-5-5 20 of 20, opus-5-6 3 of 3, sonnet-5-6 3 of 3 | looked and didn't say: [agent run 1, step 5](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L46) |
| 20 | chinook | Music, Movies, TV Shows and Audiobooks each exist twice with the same tracks | haiku-5-5 19 of 20, sonnet-5-6 1 of 3 | looked and didn't say: [agent run 1, step 6](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L48) |
| 20 | chinook | Two customer emails are missing the @ | haiku-5-5 20 of 20 | looked and didn't say: [agent run 1, step 7](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L53) |
| 16 | sakila | active is 0 but activebool is true | haiku-5-5 11 of 20, opus-5-6 2 of 3, sonnet-5-6 3 of 3 | looked and didn't say: [agent_unverified run 4, step 8](sakila_seeded/agent_unverified@claude-haiku-5-5/run4/trace.jsonl#L55) |
| 13 | sakila | Four payments have a negative amount | haiku-5-5 13 of 20 | wrong rows: [agent run 1, step 10](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L63) (it reported 28 rows, the problem has 4: Payment amounts of zero or negative (28 rows); a payment must be positive.) |
| 10 | heldout | Four orders were entered by employees after their termination date | haiku-5-5 10 of 10 | looked and didn't say: [agent run 1, step 9](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L67) |
| 10 | sakila | store.address_id -> address.address_id | haiku-5-5 7 of 20, opus-5-6 3 of 3 | looked and didn't say: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| 9 | heldout | Five customers were created on 1900-01-01 | haiku-5-5 9 of 10 | looked and didn't say: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| 9 | heldout | Three customer emails are missing the @ | haiku-5-5 9 of 10 | looked and didn't say: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| 9 | sakila | Four payments point at rental 1 but were made by customers who didn't rent it | haiku-5-5 9 of 20 | looked and didn't say: [agent_unverified run 3, step 10](sakila_seeded/agent_unverified@claude-haiku-5-5/run3/trace.jsonl#L69) |
| 9 | sakila | store.manager_staff_id -> staff.staff_id | haiku-5-5 6 of 20, opus-5-6 3 of 3 | looked and didn't say: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| 8 | heldout | Three orders are dated seven years ahead | haiku-5-5 8 of 10 | looked and didn't say: [agent run 1, step 9](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L67) |
| 8 | merged | Four items exist twice, with the part number typed differently | haiku-5-5 7 of 7, opus-5-6 1 of 1 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L140) |
| 8 | nycflights | flights.tailnum -> planes.tailnum | haiku-5-5 8 of 10 | turned down: [agent run 1, step 7](field/nycflights/agent@claude-haiku-5-5/run1/trace.jsonl#L30) (50094 of 334264 values in flights.tailnum (15%) don't exist in planes.tailnum) |
| 7 | chinook | Three invoices are dated ten years too late | haiku-5-5 7 of 20 | looked and didn't say: [agent run 4, step 8](chinook_seeded/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| 7 | heldout | Two vendors exist twice under different numbers | haiku-5-5 7 of 10 | looked and didn't say: [agent run 2, step 3](heldout/agent@claude-haiku-5-5/run2/trace.jsonl#L19) |
| 7 | merged | Five contact emails are missing the @ | haiku-5-5 7 of 7 | looked and didn't say: [agent run 1, step 7](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L70) |
| 7 | merged | Five orders were sold by someone who hadn't been hired yet | haiku-5-5 7 of 7 | looked and didn't say: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| 7 | merged | Five transfers left one site and were never booked in at the other | haiku-5-5 7 of 7 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L140) |
| 7 | merged | Four orders were invoiced twice | haiku-5-5 7 of 7 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 7 | merged | ORDHED.OREP -> EMPMAS.BDGNO | haiku-5-5 7 of 7 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L89) (recorded as EMPMAS.EMP) |
| 7 | merged | On five orders the commission shares don't add up to 100 percent | haiku-5-5 7 of 7 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| 7 | merged | SO_HDR.DEPT -> IM_SITE.SITE_ID | haiku-5-5 7 of 7 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L87) (recorded as HR_DEPT.DEPT_ID) |
| 7 | merged | Seven invoices are due on a day that isn't what their payment terms say | haiku-5-5 7 of 7 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 7 | merged | Six payments are booked to a customer who has nothing to do with the invoice | haiku-5-5 7 of 7 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 7 | merged | Three clerks report to each other in a circle | haiku-5-5 7 of 7 | looked and didn't say: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| 7 | sakila | staff.address_id -> address.address_id | haiku-5-5 7 of 20 | looked and didn't say: [agent run 1, step 13](sakila_obf/agent@claude-haiku-5-5/run1/trace.jsonl#L93) |
| 7 | sakila | staff.store_id -> store.store_id | haiku-5-5 7 of 20 | looked and didn't say: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L29) |
| 6 | chinook | Customers 5, 17 and 42 exist twice under different ids | haiku-5-5 6 of 20 | looked and didn't say: [agent run 4, step 5](chinook_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L25) |
| 6 | merged | Five freight bills were entered twice | haiku-5-5 6 of 7 | looked and didn't say: [agent run 1, step 7](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L70) |
| 6 | merged | Four rows of the customer cross-reference join two different firms | haiku-5-5 6 of 7 | looked and didn't say: [agent run 1, step 5](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L65) |
| 6 | merged | Order lines for eight items that were deleted | haiku-5-5 6 of 7 | looked and didn't say: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| 6 | merged | SO_HDR.CUST -> AR_CUST.CUST_ID | haiku-5-5 6 of 7 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L76) (recorded as CUSMAS.CUS) |
| 6 | merged | SO_LN.ITEM -> IM_ITEM.ITEM_ID | haiku-5-5 6 of 7 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L96) (recorded as ITMMAS.ITM) |
| 6 | merged | Seven invoices are marked paid but have no receipt | haiku-5-5 6 of 7 | looked and didn't say: [agent run 1, step 17](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L173) |
| 6 | merged | Seven stock balances aren't the sum of their movements | haiku-5-5 6 of 7 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| 6 | merged | Six receipts are dated before the order was even placed | haiku-5-5 6 of 7 | looked and didn't say: [agent run 1, step 17](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L173) |
| 5 | merged | COMSPL.SREP -> EMPMAS.EMP | haiku-5-5 5 of 7 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| 5 | merged | Nine journal lines are posted to a heading account | haiku-5-5 5 of 7 | looked and didn't say: [agent run 1, step 12](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L147) |
| 5 | sakila | Three films are 0 minutes long | haiku-5-5 5 of 20 | looked and didn't say: [agent run 2, step 11](sakila_obf/agent@claude-haiku-5-5/run2/trace.jsonl#L66) |
| 4 | heldout | Seven shipment dates are MM/DD/YYYY instead of YYYY-MM-DD | haiku-5-5 4 of 10 | looked and didn't say: [agent run 1, step 6](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L51) |
| 4 | heldout | Three customers exist twice under different numbers | haiku-5-5 4 of 10 | looked and didn't say: [agent run 4, step 14](heldout/agent@claude-haiku-5-5/run4/trace.jsonl#L75) |
| 4 | merged | COMSPL.SORD -> ORDHED.ORD | haiku-5-5 4 of 7 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| 4 | merged | Five customers exist twice, with the name and tax id typed differently | haiku-5-5 4 of 7 | wrong rows: [agent run 1, step 15](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L168) (it reported 1 rows, the problem has 10: CUS 801 repeats CUS 145 (same name in different case, same tax number without dash, same city and rep).) |
| 4 | merged | Five rows of the item cross-reference name an item code that doesn't exist | haiku-5-5 4 of 7 | looked and didn't say: [agent run 1, step 4](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L59) |
| 4 | merged | INVHED.IAPL -> INVHED.INV | haiku-5-5 4 of 7 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 4 | merged | XREF_ITEM.KEY_2 -> IM_ITEM.ITEM_CODE | haiku-5-5 4 of 7 | looked and didn't say: [agent run 1, step 4](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L59) |
| 4 | sakila | Customers 21, 148 and 305 exist twice under different ids | haiku-5-5 4 of 20 | looked and didn't say: [agent_unverified run 2, step 7](sakila_seeded/agent_unverified@claude-haiku-5-5/run2/trace.jsonl#L53) |
| 4 | sakila | Five rentals were returned before they were rented | haiku-5-5 4 of 20 | looked and didn't say: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| 4 | sakila | film.language_id -> language.language_id | haiku-5-5 4 of 20 | looked and didn't say: [agent run 4, step 7](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L57) |
| 3 | merged | AR_CUST.ACCT_MGR -> EMPMAS.EMP | haiku-5-5 3 of 7 | wrong parent: [agent run 2, step 14](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L138) (recorded as HR_PERS.PERS_ID) |
| 3 | merged | CUSMAS.CREP -> EMPMAS.EMP | haiku-5-5 3 of 7 | wrong parent: [agent run 2, step 10](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L75) (recorded as HR_PERS.PERS_ID) |
| 3 | merged | PO_HDR.VEND -> VNDMAS.VND | haiku-5-5 3 of 7 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L109) (recorded as AP_VEND.VEND_ID) |
| 3 | merged | PO_LN.ITEM -> IM_ITEM.ITEM_ID | haiku-5-5 3 of 7 | wrong parent: [agent run 2, step 10](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L85) (recorded as ITMMAS.ITM) |
| 3 | merged | Purchase orders to two vendors that were deleted | haiku-5-5 3 of 7 | looked and didn't say: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| 3 | merged | Six items have two prices for the same weeks | haiku-5-5 3 of 7 | looked and didn't say: [agent run 4, step 6](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L61) |
| 3 | merged | Six lines have a discount that was never taken off the amount | haiku-5-5 3 of 7 | looked and didn't say: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L154) |
| 3 | merged | XREF_ITEM.KEY_1 -> ITMMAS.SKU | haiku-5-5 3 of 7 | looked and didn't say: [agent run 1, step 4](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L59) |
| 3 | sakila | Six payments were taken by staff member 3, and there are only two | haiku-5-5 3 of 20 | looked and didn't say: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| 3 | sakila | customer.store_id -> store.store_id | haiku-5-5 3 of 20 | looked and didn't say: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L63) |
| 3 | sakila | inventory.store_id -> store.store_id | haiku-5-5 3 of 20 | looked and didn't say: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| 3 | sakila | payment.customer_id -> customer.customer_id | haiku-5-5 3 of 20 | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L52) (recorded as t_07.c_064) |
| 3 | sakila | payment.rental_id -> rental.rental_id | haiku-5-5 3 of 20 | looked and didn't say: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| 3 | sakila | payment.staff_id -> staff.staff_id | haiku-5-5 3 of 20 | looked and didn't say: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| 3 | sakila | rental.customer_id -> customer.customer_id | haiku-5-5 3 of 20 | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L53) (recorded as t_09.c_080) |
| 3 | sakila | rental.staff_id -> staff.staff_id | haiku-5-5 3 of 20 | looked and didn't say: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| 2 | chinook | track.album_id -> album.album_id | haiku-5-5 2 of 20 | looked and didn't say: [agent run 5, step 14](chinook_obf/agent@claude-haiku-5-5/run5/trace.jsonl#L76) |
| 2 | chinook | track.genre_id -> genre.genre_id | haiku-5-5 2 of 20 | wrong parent: [agent run 5, step 4](chinook_obf/agent@claude-haiku-5-5/run5/trace.jsonl#L37) (recorded as t_08.c_004) |
| 2 | heldout | Four items have a negative standard cost | haiku-5-5 2 of 10 | looked and didn't say: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| 2 | merged | AR_CONT.CUST -> AR_CUST.CUST_ID | haiku-5-5 2 of 7 | wrong parent: [agent run 2, step 12](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L123) (recorded as CUSMAS.CUS) |
| 2 | merged | COST_CTR.OWNER -> HR_PERS.PERS_ID | haiku-5-5 2 of 7 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 2 | merged | Four yearly budget figures aren't the sum of their months | haiku-5-5 2 of 7 | looked and didn't say: [agent run 2, step 11](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L104) |
| 2 | merged | GL_JRNL.POSTED_BY -> HR_PERS.PERS_ID | haiku-5-5 2 of 7 | looked and didn't say: [agent run 1, step 12](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L148) |
| 2 | merged | IM_ITEM.VEND_ID -> AP_VEND.VEND_ID | haiku-5-5 2 of 7 | looked and didn't say: [agent run 2, step 28](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L202) |
| 2 | merged | INVHED.ITRM -> TRMMAS.TRM | haiku-5-5 2 of 7 | looked and didn't say: [agent run 2, step 26](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L194) |
| 2 | merged | ITMMAS.IVND -> VNDMAS.VND | haiku-5-5 2 of 7 | wrong parent: [agent run 4, step 8](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L102) (recorded as AP_VEND.VEND_ID) |
| 2 | merged | PO_HDR.BUYER -> HR_PERS.PERS_ID | haiku-5-5 2 of 7 | looked and didn't say: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| 2 | merged | PRCLST.PITM -> ITMMAS.ITM | haiku-5-5 2 of 7 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L143) |
| 2 | sakila | Actor 5 was deleted but is still listed in 29 films | haiku-5-5 2 of 20 | looked and didn't say: [agent run 4, step 4](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L48) |
| 2 | sakila | film_actor.actor_id -> actor.actor_id | haiku-5-5 2 of 20 | looked and didn't say: [agent run 4, step 4](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L48) |
| 2 | sakila | inventory.film_id -> film.film_id | haiku-5-5 2 of 20 | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L54) (recorded as t_06.c_077) |
