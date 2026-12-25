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
| single_shot | claude-opus-5-6 | 4 | 12 | 177 | 5 | 4 | 13 | 0 | 0 | 155 |
| single_shot | claude-sonnet-5-6 | 4 | 12 | 152 | 5 | 7 | 12 | 0 | 0 | 128 |
| agent | claude-haiku-5-5 | 8 | 40 | 311 | 6 | 10 | 42 | 6 | 0 | 247 |
| agent | claude-opus-5-6 | 6 | 14 | 21 | 1 | 0 | 0 | 0 | 0 | 20 |
| agent | claude-sonnet-5-6 | 5 | 13 | 20 | 1 | 0 | 1 | 0 | 0 | 18 |
| agent_unverified | claude-haiku-5-5 | 8 | 40 | 308 | 0 | 6 | 44 | 3 | 0 | 255 |
| hybrid | claude-haiku-5-5 | 4 | 20 | 296 | 0 | 6 | 37 | 30 | 0 | 223 |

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
| agent | claude-haiku-5-5 | 6 | 30 | 73 | 17 | 0 | 40 | 16 |
| agent | claude-opus-5-6 | 4 | 12 | 3 | 3 | 0 | 0 | 0 |
| agent | claude-sonnet-5-6 | 4 | 12 | 14 | 12 | 0 | 2 | 0 |
| agent_unverified | claude-haiku-5-5 | 6 | 30 | 71 | 29 | 4 | 33 | 5 |
| hybrid | claude-haiku-5-5 | 4 | 20 | 67 | 8 | 0 | 40 | 19 |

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
| single_shot | claude-opus-5-6 | 4 | 12 | 18 | 16 | 0 | 2 | 0 |
| single_shot | claude-sonnet-5-6 | 4 | 12 | 26 | 26 | 0 | 0 | 0 |
| agent | claude-haiku-5-5 | 8 | 40 | 29 | 15 | 5 | 7 | 2 |
| agent | claude-opus-5-6 | 6 | 14 | 3 | 2 | 1 | 0 | 0 |
| agent | claude-sonnet-5-6 | 5 | 13 | 9 | 8 | 1 | 0 | 0 |
| agent_unverified | claude-haiku-5-5 | 8 | 40 | 14 | 6 | 2 | 5 | 1 |
| hybrid | claude-haiku-5-5 | 4 | 20 | 2 | 2 | 0 | 0 | 0 |

## What the agents miss more than once

The systems that explore, over all their runs. *Looked and didn't say* means the table was
queried. It doesn't mean the bad rows were ever on the screen.

| Missed | Database | What | By model | Usual cause, with an example |
|---|---|---|---|---|
| 31 | chinook | Both Movies and both Audiobooks playlists have no tracks | haiku-5-5 25 of 25, opus-5-6 3 of 3, sonnet-5-6 3 of 3 | looked and didn't say: [agent run 1, step 6](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L48) |
| 28 | sakila | phone is a single space in every row | haiku-5-5 22 of 25, opus-5-6 3 of 3, sonnet-5-6 3 of 3 | looked and didn't say: [agent run 1, step 5](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L46) |
| 26 | sakila | district is a single space in every row | haiku-5-5 20 of 25, opus-5-6 3 of 3, sonnet-5-6 3 of 3 | looked and didn't say: [agent run 1, step 5](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L46) |
| 25 | chinook | Music, Movies, TV Shows and Audiobooks each exist twice with the same tracks | haiku-5-5 24 of 25, sonnet-5-6 1 of 3 | looked and didn't say: [agent run 1, step 6](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L48) |
| 20 | chinook | Two customer emails are missing the @ | haiku-5-5 20 of 25 | looked and didn't say: [agent run 1, step 7](chinook_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L53) |
| 18 | merged | Three clerks report to each other in a circle | haiku-5-5 15 of 15, sonnet-5-6 3 of 3 | looked and didn't say: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| 18 | sakila | Four payments have a negative amount | haiku-5-5 18 of 25 | wrong rows: [agent run 1, step 10](sakila_seeded/agent@claude-haiku-5-5/run1/trace.jsonl#L63) (it reported 28 rows, the problem has 4: Payment amounts of zero or negative (28 rows); a payment must be positive.) |
| 18 | sakila | active is 0 but activebool is true | haiku-5-5 13 of 25, opus-5-6 2 of 3, sonnet-5-6 3 of 3 | looked and didn't say: [agent_unverified run 4, step 8](sakila_seeded/agent_unverified@claude-haiku-5-5/run4/trace.jsonl#L55) |
| 17 | merged | Four items exist twice, with the part number typed differently | haiku-5-5 12 of 15, opus-5-6 3 of 3, sonnet-5-6 2 of 3 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L140) |
| 16 | merged | SO_HDR.DEPT -> IM_SITE.SITE_ID | haiku-5-5 15 of 15, sonnet-5-6 1 of 3 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L87) (recorded as HR_DEPT.DEPT_ID) |
| 15 | heldout | Four orders were entered by employees after their termination date | haiku-5-5 15 of 15 | looked and didn't say: [agent run 1, step 9](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L67) |
| 15 | merged | Five orders were sold by someone who hadn't been hired yet | haiku-5-5 15 of 15 | looked and didn't say: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| 15 | merged | Five transfers left one site and were never booked in at the other | haiku-5-5 15 of 15 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L140) |
| 15 | merged | Four orders were invoiced twice | haiku-5-5 15 of 15 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 15 | merged | ORDHED.OREP -> EMPMAS.BDGNO | haiku-5-5 15 of 15 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L89) (recorded as EMPMAS.EMP) |
| 15 | merged | On five orders the commission shares don't add up to 100 percent | haiku-5-5 15 of 15 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| 15 | merged | Seven invoices are due on a day that isn't what their payment terms say | haiku-5-5 15 of 15 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 15 | merged | Six payments are booked to a customer who has nothing to do with the invoice | haiku-5-5 15 of 15 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 15 | sakila | store.address_id -> address.address_id | haiku-5-5 12 of 25, opus-5-6 3 of 3 | looked and didn't say: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| 14 | heldout | Five customers were created on 1900-01-01 | haiku-5-5 14 of 15 | looked and didn't say: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| 14 | merged | Four rows of the customer cross-reference join two different firms | haiku-5-5 14 of 15 | looked and didn't say: [agent run 1, step 5](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L65) |
| 14 | merged | Seven invoices are marked paid but have no receipt | haiku-5-5 14 of 15 | looked and didn't say: [agent run 1, step 17](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L173) |
| 14 | merged | Seven stock balances aren't the sum of their movements | haiku-5-5 14 of 15 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| 14 | merged | Six receipts are dated before the order was even placed | haiku-5-5 14 of 15 | looked and didn't say: [agent run 1, step 17](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L173) |
| 14 | sakila | Four payments point at rental 1 but were made by customers who didn't rent it | haiku-5-5 14 of 25 | looked and didn't say: [agent_unverified run 3, step 10](sakila_seeded/agent_unverified@claude-haiku-5-5/run3/trace.jsonl#L69) |
| 14 | sakila | store.manager_staff_id -> staff.staff_id | haiku-5-5 11 of 25, opus-5-6 3 of 3 | looked and didn't say: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| 13 | merged | Nine journal lines are posted to a heading account | haiku-5-5 13 of 15 | looked and didn't say: [agent run 1, step 12](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L147) |
| 13 | merged | SO_LN.ITEM -> IM_ITEM.ITEM_ID | haiku-5-5 13 of 15 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L96) (recorded as ITMMAS.ITM) |
| 12 | heldout | Two vendors exist twice under different numbers | haiku-5-5 12 of 15 | looked and didn't say: [agent run 2, step 3](heldout/agent@claude-haiku-5-5/run2/trace.jsonl#L19) |
| 12 | merged | XREF_ITEM.KEY_2 -> IM_ITEM.ITEM_CODE | haiku-5-5 12 of 15 | looked and didn't say: [agent run 1, step 4](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L59) |
| 12 | sakila | staff.address_id -> address.address_id | haiku-5-5 12 of 25 | looked and didn't say: [agent run 1, step 13](sakila_obf/agent@claude-haiku-5-5/run1/trace.jsonl#L93) |
| 12 | sakila | staff.store_id -> store.store_id | haiku-5-5 12 of 25 | looked and didn't say: [agent run 4, step 3](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L29) |
| 11 | merged | Order lines for eight items that were deleted | haiku-5-5 11 of 15 | looked and didn't say: [agent run 1, step 16](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L170) |
| 10 | merged | Five contact emails are missing the @ | haiku-5-5 10 of 15 | looked and didn't say: [agent run 1, step 7](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L70) |
| 10 | merged | SO_HDR.CUST -> AR_CUST.CUST_ID | haiku-5-5 10 of 15 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L76) (recorded as CUSMAS.CUS) |
| 10 | merged | Six lines have a discount that was never taken off the amount | haiku-5-5 10 of 15 | looked and didn't say: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L154) |
| 10 | nycflights | flights.tailnum -> planes.tailnum | haiku-5-5 8 of 10, opus-5-6 1 of 1, sonnet-5-6 1 of 1 | turned down: [agent run 1, step 7](field/nycflights/agent@claude-haiku-5-5/run1/trace.jsonl#L30) (50094 of 334264 values in flights.tailnum (15%) don't exist in planes.tailnum) |
| 9 | chinook | Customers 5, 17 and 42 exist twice under different ids | haiku-5-5 9 of 25 | looked and didn't say: [agent run 4, step 5](chinook_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L25) |
| 9 | heldout | Three customer emails are missing the @ | haiku-5-5 9 of 15 | looked and didn't say: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| 9 | merged | Five freight bills were entered twice | haiku-5-5 9 of 15 | looked and didn't say: [agent run 1, step 7](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L70) |
| 9 | merged | Five rows of the item cross-reference name an item code that doesn't exist | haiku-5-5 9 of 15 | never looked: [agent run 3](merged/agent@claude-haiku-5-5/run3/trace.jsonl) |
| 9 | merged | GL_JRNL.POSTED_BY -> HR_PERS.PERS_ID | haiku-5-5 9 of 15 | looked and didn't say: [agent run 1, step 12](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L148) |
| 9 | merged | PO_HDR.VEND -> VNDMAS.VND | haiku-5-5 9 of 15 | wrong parent: [agent run 1, step 9](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L109) (recorded as AP_VEND.VEND_ID) |
| 9 | merged | XREF_CUST.KEY_1 -> CUSMAS.CUS | haiku-5-5 9 of 15 | looked and didn't say: [agent run 4, step 7](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L63) |
| 9 | merged | XREF_ITEM.KEY_1 -> ITMMAS.SKU | haiku-5-5 9 of 15 | never looked: [agent run 3](merged/agent@claude-haiku-5-5/run3/trace.jsonl) |
| 9 | sakila | film.language_id -> language.language_id | haiku-5-5 9 of 25 | looked and didn't say: [agent run 4, step 7](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L57) |
| 8 | heldout | Three orders are dated seven years ahead | haiku-5-5 8 of 15 | looked and didn't say: [agent run 1, step 9](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L67) |
| 8 | merged | INVHED.IAPL -> INVHED.INV | haiku-5-5 8 of 15 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 8 | merged | PO_HDR.BUYER -> HR_PERS.PERS_ID | haiku-5-5 8 of 15 | looked and didn't say: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| 8 | merged | Purchase orders to two vendors that were deleted | haiku-5-5 8 of 15 | looked and didn't say: [agent run 1, step 14](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L155) |
| 8 | merged | XREF_CUST.KEY_2 -> AR_CUST.CUST_ID | haiku-5-5 8 of 15 | looked and didn't say: [agent run 4, step 7](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L63) |
| 8 | sakila | Customers 21, 148 and 305 exist twice under different ids | haiku-5-5 8 of 25 | looked and didn't say: [agent_unverified run 2, step 7](sakila_seeded/agent_unverified@claude-haiku-5-5/run2/trace.jsonl#L53) |
| 8 | sakila | payment.customer_id -> customer.customer_id | haiku-5-5 8 of 25 | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L52) (recorded as t_07.c_064) |
| 8 | sakila | rental.customer_id -> customer.customer_id | haiku-5-5 8 of 25 | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L53) (recorded as t_09.c_080) |
| 7 | chinook | Three invoices are dated ten years too late | haiku-5-5 7 of 25 | looked and didn't say: [agent run 4, step 8](chinook_seeded/agent@claude-haiku-5-5/run4/trace.jsonl#L38) |
| 7 | merged | COMSPL.SREP -> EMPMAS.EMP | haiku-5-5 7 of 15 | never looked: [agent run 4](merged/agent@claude-haiku-5-5/run4/trace.jsonl) |
| 7 | merged | COST_CTR.OWNER -> HR_PERS.PERS_ID | haiku-5-5 7 of 15 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L142) |
| 7 | merged | Five customers exist twice, with the name and tax id typed differently | haiku-5-5 7 of 15 | looked and didn't say: [agent run 2, step 33](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L215) |
| 7 | merged | Six items have two prices for the same weeks | haiku-5-5 7 of 15 | looked and didn't say: [agent run 4, step 6](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L61) |
| 7 | merged | Six journal entries don't balance | haiku-5-5 7 of 15 | looked and didn't say: [hybrid run 1, step 19](merged/hybrid@claude-haiku-5-5/run1/trace.jsonl#L126) |
| 7 | sakila | customer.store_id -> store.store_id | haiku-5-5 7 of 25 | looked and didn't say: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L63) |
| 7 | sakila | inventory.store_id -> store.store_id | haiku-5-5 7 of 25 | looked and didn't say: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| 6 | heldout | Three customers exist twice under different numbers | haiku-5-5 6 of 15 | looked and didn't say: [agent run 4, step 14](heldout/agent@claude-haiku-5-5/run4/trace.jsonl#L75) |
| 6 | merged | COMSPL.SORD -> ORDHED.ORD | haiku-5-5 6 of 15 | looked and didn't say: [agent run 1, step 10](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L138) |
| 6 | merged | PO_LN.ITEM -> IM_ITEM.ITEM_ID | haiku-5-5 6 of 15 | wrong parent: [agent run 2, step 10](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L85) (recorded as ITMMAS.ITM) |
| 6 | merged | SO_HDR.SALES_ID -> HR_PERS.PERS_ID | haiku-5-5 6 of 15 | looked and didn't say: [agent_unverified run 5, step 10](merged/agent_unverified@claude-haiku-5-5/run5/trace.jsonl#L135) |
| 6 | sakila | Five rentals were returned before they were rented | haiku-5-5 6 of 25 | looked and didn't say: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| 6 | sakila | customer.address_id -> address.address_id | haiku-5-5 6 of 25 | wrong parent: [hybrid run 1, step 11](sakila_obf/hybrid@claude-haiku-5-5/run1/trace.jsonl#L49) (recorded as t_07.c_064) |
| 6 | sakila | film_category.film_id -> film.film_id | haiku-5-5 6 of 25 | looked and didn't say: [agent run 4, step 4](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L42) |
| 5 | chinook | customer.support_rep_id -> employee.employee_id | haiku-5-5 5 of 25 | wrong parent: [hybrid run 1, step 8](chinook_obf/hybrid@claude-haiku-5-5/run1/trace.jsonl#L52) (recorded as t_10.c_017) |
| 5 | chinook | employee.reports_to -> employee.employee_id | haiku-5-5 5 of 25 | looked and didn't say: [hybrid run 1, step 7](chinook_obf/hybrid@claude-haiku-5-5/run1/trace.jsonl#L50) |
| 5 | sakila | Six payments were taken by staff member 3, and there are only two | haiku-5-5 5 of 25 | looked and didn't say: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| 5 | sakila | Three films are 0 minutes long | haiku-5-5 5 of 25 | looked and didn't say: [agent run 2, step 11](sakila_obf/agent@claude-haiku-5-5/run2/trace.jsonl#L66) |
| 5 | sakila | payment.staff_id -> staff.staff_id | haiku-5-5 5 of 25 | looked and didn't say: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| 5 | sakila | rental.staff_id -> staff.staff_id | haiku-5-5 5 of 25 | looked and didn't say: [agent run 4, step 5](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L50) |
| 4 | heldout | Seven shipment dates are MM/DD/YYYY instead of YYYY-MM-DD | haiku-5-5 4 of 15 | looked and didn't say: [agent run 1, step 6](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L51) |
| 4 | merged | CSHRCT.RINV -> INVHED.INV | haiku-5-5 4 of 15 | looked and didn't say: [agent run 3, step 13](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L146) |
| 4 | merged | Four yearly budget figures aren't the sum of their months | haiku-5-5 4 of 15 | looked and didn't say: [agent run 2, step 11](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L104) |
| 4 | merged | SHPHED.SORD -> ORDHED.ORD | haiku-5-5 4 of 15 | looked and didn't say: [agent run 3, step 13](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L146) |
| 4 | merged | Seven orders are marked cancelled but were shipped and invoiced | haiku-5-5 4 of 15 | looked and didn't say: [agent run 5, step 13](merged/agent@claude-haiku-5-5/run5/trace.jsonl#L166) |
| 4 | merged | Three people left the company before they joined | haiku-5-5 4 of 15 | looked and didn't say: [agent run 4, step 6](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L61) |
| 3 | merged | AR_CUST.ACCT_MGR -> EMPMAS.EMP | haiku-5-5 3 of 15 | wrong parent: [agent run 2, step 14](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L138) (recorded as HR_PERS.PERS_ID) |
| 3 | merged | AR_INV.SO_ID -> SO_HDR.SO_ID | haiku-5-5 3 of 15 | looked and didn't say: [agent run 3, step 14](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L151) |
| 3 | merged | CUSMAS.CREP -> EMPMAS.EMP | haiku-5-5 3 of 15 | wrong parent: [agent run 2, step 10](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L75) (recorded as HR_PERS.PERS_ID) |
| 3 | merged | IM_ITEM.VEND_ID -> AP_VEND.VEND_ID | haiku-5-5 3 of 15 | looked and didn't say: [agent run 2, step 28](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L202) |
| 3 | merged | INVHED.ITRM -> TRMMAS.TRM | haiku-5-5 3 of 15 | looked and didn't say: [agent run 2, step 26](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L194) |
| 3 | merged | ITMMAS.IVND -> VNDMAS.VND | haiku-5-5 3 of 15 | wrong parent: [agent run 4, step 8](merged/agent@claude-haiku-5-5/run4/trace.jsonl#L102) (recorded as AP_VEND.VEND_ID) |
| 3 | sakila | payment.rental_id -> rental.rental_id | haiku-5-5 3 of 25 | looked and didn't say: [agent run 4, step 8](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L62) |
| 2 | chinook | Four tracks have a negative length | haiku-5-5 2 of 25 | looked and didn't say: [agent run 1, step 17](chinook_obf/agent@claude-haiku-5-5/run1/trace.jsonl#L71) |
| 2 | chinook | track.album_id -> album.album_id | haiku-5-5 2 of 25 | looked and didn't say: [agent run 5, step 14](chinook_obf/agent@claude-haiku-5-5/run5/trace.jsonl#L76) |
| 2 | chinook | track.genre_id -> genre.genre_id | haiku-5-5 2 of 25 | wrong parent: [agent run 5, step 4](chinook_obf/agent@claude-haiku-5-5/run5/trace.jsonl#L37) (recorded as t_08.c_004) |
| 2 | chinook | track.media_type_id -> media_type.media_type_id | haiku-5-5 2 of 25 | wrong parent: [agent_unverified run 2, step 8](chinook_obf/agent_unverified@claude-haiku-5-5/run2/trace.jsonl#L50) (recorded as t_03.c_014) |
| 2 | heldout | Four items have a negative standard cost | haiku-5-5 2 of 15 | looked and didn't say: [agent run 1, step 10](heldout/agent@claude-haiku-5-5/run1/trace.jsonl#L69) |
| 2 | merged | AR_CONT.CUST -> AR_CUST.CUST_ID | haiku-5-5 2 of 15 | wrong parent: [agent run 2, step 12](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L123) (recorded as CUSMAS.CUS) |
| 2 | merged | CUSMAS.CTRM -> TRMMAS.TRM | haiku-5-5 2 of 15 | looked and didn't say: [agent run 2, step 33](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L215) |
| 2 | merged | IM_STOCK.ITEM_ID -> IM_ITEM.ITEM_ID | haiku-5-5 2 of 15 | wrong parent: [agent run 2, step 12](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L112) (recorded as ITMMAS.ITM) |
| 2 | merged | IM_TXN.ITEM_ID -> IM_ITEM.ITEM_ID | haiku-5-5 2 of 15 | wrong parent: [agent run 2, step 12](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L114) (recorded as ITMMAS.ITM) |
| 2 | merged | INVHED.IORD -> ORDHED.ORD | haiku-5-5 2 of 15 | looked and didn't say: [agent run 3, step 13](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L146) |
| 2 | merged | PRCLST.PITM -> ITMMAS.ITM | haiku-5-5 2 of 15 | looked and didn't say: [agent run 1, step 11](merged/agent@claude-haiku-5-5/run1/trace.jsonl#L143) |
| 2 | merged | SO_SHIP.SO_ID -> SO_HDR.SO_ID | haiku-5-5 2 of 15 | looked and didn't say: [agent run 3, step 12](merged/agent@claude-haiku-5-5/run3/trace.jsonl#L142) |
| 2 | merged | WHSMAS.WMGR -> EMPMAS.EMP | haiku-5-5 2 of 15 | looked and didn't say: [agent run 2, step 11](merged/agent@claude-haiku-5-5/run2/trace.jsonl#L104) |
| 2 | sakila | Actor 5 was deleted but is still listed in 29 films | haiku-5-5 2 of 25 | looked and didn't say: [agent run 4, step 4](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L48) |
| 2 | sakila | film_actor.actor_id -> actor.actor_id | haiku-5-5 2 of 25 | looked and didn't say: [agent run 4, step 4](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L48) |
| 2 | sakila | inventory.film_id -> film.film_id | haiku-5-5 2 of 25 | wrong parent: [agent run 4, step 6](sakila_obf/agent@claude-haiku-5-5/run4/trace.jsonl#L54) (recorded as t_06.c_077) |
