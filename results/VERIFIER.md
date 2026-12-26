# What an accepted relationship proves

Written by `python scripts/verifier_limits.py`. No model is called.

## Every pair, tried

Every column against every single-column primary key. The verifier accepts a pair when the
values fit, so most of what it accepts is coincidence.

| Database | Pairs tried | Accepted by the verifier | Of those, true |
|---|---|---|---|
| heldout | 770 | 48 | 20 |
| chinook_obf | 630 | 116 | 11 |
| sakila_obf | 1,105 | 297 | 21 |
| merged | 8,058 | 2,222 | 66 |

## The claims the agent made

Every relationship that `agent` got accepted in its 72 runs on heldout, merged, fresh, chinook_obf and sakila_obf,
by the number of other unique columns that the same values fit as well
([`rivals.py`](../schema_archaeology/rivals.py)). False means that the pair isn't in the answer
key. A model's column has its false claims and all its claims. The same pair is claimed in
many runs, so the last two columns count each pair once.

| Other keys that fit | Accepted claims | False | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 | Different pairs | False pairs |
|---|---|---|---|---|---|---|---|
| none | 419 | 0 | 0 of 290 | 0 of 78 | 0 of 51 | 26 | 0 |
| 1 to 4 | 347 | 5 | 5 of 203 | 0 of 78 | 0 of 66 | 28 | 2 |
| 5 or more | 1,777 | 189 | 172 of 1,170 | 14 of 364 | 3 of 243 | 162 | 45 |

The fewer other keys fit, the more a pass says. With five or more, it is the model's judgement
that the table shows, not the verifier's.
