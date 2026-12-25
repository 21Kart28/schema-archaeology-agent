# Is version 2 better than version 1? The plan, written before any run

Written on Dec 25, 2026, 13:29 UTC, by a separate Claude session that reviewed both sides, and committed before the first run. No model had been run on `fresh` when this was written. What isn't in here before the runs can't be a reason after them.

Frozen:

- Version 2: commit f904cd5 plus the fixes of the review, made in the next commit on schema_archaeology/. Whoever wrote those fixes had already seen `fresh`. They were found and tested on `merged`. `cat agent.py tools.py tools_v2.py rivals.py verify.py score.py | sha256sum` in schema_archaeology/ starts with 99c2e82b035a60b5.
- The database: commit 8cc3f62. Compare the content, not the file (the file holds the SQLite version that wrote it): sha256 over `iterdump()` starts with eeb55da74c2cf73f (tests/test_fresh.py checks it).
- The answer key: ground_truth/fresh.toml of the same commit plus the four [[conditional]] entries for tRcpt.RefNo, nothing else. The sha256 of the file starts with e59d7cd55fb8350a.
- The scorer: score.py of the commit the runs are started from. After the first run none of this changes.

## What is run

| | |
|---|---|
| Database | `fresh`, 28 tables, 48 relationships, 20 planted problems, 10 traps |
| Systems | `agent` (version 1) and `agent_v2`, from the same commit |
| Models | Haiku 5.5, 5 runs of each version. Sonnet 5.6, 3 runs of each version |
| Settings | effort medium, 100 steps, $5 a run at most, the same for both |
| Order | Haiku, 5 runs of each. Sonnet, 1 run of each. Then Sonnet, 2 more of each. The versions run as separate jobs at the same time, each with its own cap, so a cap can't cut only one of them |

- Opus 5.6 is not part of the comparison. One run of each costs about $3.30 and one run proves nothing. If it is run anyway, it goes in the table and not in the verdict.
- A run that ended with an API error or because the shared money ran out isn't scored (the code already does that) and may be started again once. A run that ended for any other reason counts as it is, also with a bad score, also at the step limit. No run is repeated because of its score, and none is added after somebody has seen one.
- The first Sonnet start is there for its price only. After it: go on if the money left is more than 2.5 times what that pair cost. Otherwise stop, and Sonnet gives no verdict, only a table. Its scores don't enter that decision.
- If a cap cuts runs anyway, the same number is dropped from the other version, the highest run numbers first. With fewer than 5 + 5 for Haiku or 3 + 3 for Sonnet that model gives no verdict.
- About $6 are left for this. On `merged` (44 tables) a Sonnet run cost $0.83 to $0.91, a Haiku run $0.04 for version 1 and $0.09 for version 2. `fresh` has 28 tables, so all 16 runs should cost $3 to $6.

## What is compared

Computed by score.py at the frozen commit and again by a second scorer that shares no code with it. Both have to agree.

**Two main tests**, one for each model, chosen where version 1 has room to improve:

1. **Sonnet 5.6: false claims per run.** On `merged` version 1 made 6, 1 and 5.
2. **Haiku 5.5: Verified F1.** On `merged` version 1 had 0.70 to 0.79.

Everything else is shown and decides nothing by itself: F1 of Sonnet, false claims of Haiku, relationships found of 48, problems found of 20, traps, claims turned down, claims taken back (how many of them were right), claims with a condition (right and wrong), steps, dollars.

## When a difference counts as real

- **Sonnet, 3 against 3:** only if the three runs of one version are all better than all three of the other. If the versions were equal, that would happen by chance 1 time in 20. A tie between the worst of one and the best of the other is not a difference.
- **Haiku, 5 against 5:** only if an exact permutation test over all 252 ways to split the ten runs gives p <= 0.05, two-sided, and the means differ by at least 0.03.
- A higher mean without that is written as "no measurable difference". Not as "slightly better", "a trend" or "promising".

What these tests can see, simulated with the spread of version 1 on `merged` (standard deviation of F1 0.034 for Haiku and 0.015 for Sonnet, of false claims 2.65 for Sonnet):

| True gain | Chance that the test calls it real |
|---|---|
| Haiku F1 +0.03 / +0.05 / +0.07 / +0.10 | 24% / 53% / 79% / 98% |
| Sonnet F1 +0.02 / +0.03 / +0.04 | 37% / 61% / 82% |
| Sonnet 4 / 5 / 6 false claims fewer | 44% / 59% / 71% |

So this experiment finds a big improvement and will often miss a small one. "No measurable difference" doesn't mean "no difference", and the write-up has to say that too.

## The verdict

**Better**, only if all of these hold:

1. At least one main test is real, in favor of version 2. (With two tests, chance alone gives that about 1 time in 13, to be said next to the result.)
2. No harm: for neither model is F1 really lower by the rule above, and for neither is the mean F1 lower by more than 0.02, or the mean share of relationships or of problems found lower by more than 5 points.
3. The result is the same with the frozen key and after the check of the key described below.

**Not better**, if any of these holds:

- neither main test is real
- one is real and point 2 or 3 fails
- fewer false claims, but only because it claimed less: correct claims fell by at least as many as false claims did
- version 1 has nothing left to improve: if one of its three Sonnet runs has 0 false claims, test 1 can't be passed. That is then the finding ("version 1 was already good enough here"), and no other test takes its place

**Worse**, if F1 is really lower for a model, or false claims really higher.

Whichever it is, it goes in the README with the same prominence, and version 1's results stay.

## Where a gain comes from

If version 2 wins, two re-scores of the same reports say why. They change nothing in the verdict, but the sentence in the README has to fit them.

- **Conditions taken away:** each claim with a condition is scored as if it had been made for all rows. If the gain is gone, the right sentence is "makes fewer false claims because it can say for which rows a reference holds", not "finds more" or "understands better".
- **Retractions undone:** claims taken back are put back. This shows what retract_claim is worth, and how many right claims it cost.
- If version 2 used neither in a run, a gain in that run isn't theirs.

Fairness rule, fixed now: a right claim with a condition counts **neither way**, because version 1 can't make it. A wrong one is false. The four meanings of tRcpt.RefNo are in the key for that, under [[conditional]]. Version 1 can avoid a false claim there by claiming nothing.

Version 2 is three changes at once (retracting, conditions, rivals) plus a longer prompt. The result is about all of them together.

If version 2 costs more than 1.25 times as much per run, "better" is written with the price next to it.

## After the runs

- Every false claim of both versions is checked by hand against the database, from a list that doesn't say which version made it. If a claim is provably true and the key missed it, it goes under [[allowed]] for both. Both numbers are published. If the verdict changes with it, the verdict is "depends on the key", which counts as not better.
- The key isn't changed for any other reason. Neither is the scorer.

## What it can't show, whatever comes out

- One database, made by a Claude session, solved by Claude models. It was made to be hard in the same way as `merged` (numbers that start at 1 everywhere), and that is what version 2 was made for. A win says nothing about databases where few keys overlap.
- `merged` was used to develop version 2. Its run there is shown as a development run, never as evidence: one run each, Haiku F1 0.86 with 2 false claims, Sonnet F1 0.97 with 1. Of the six claims it took back four were wrong and two were right. The tools were changed after it.
- Haiku and Sonnet only.

# The result of the first test: not better

Written on Dec 25, 2026, 13:57 UTC, by the session that wrote the plan. Neither main test is real.

1. **Sonnet, false claims per run: no measurable difference.** 0, 0, 0 for version 1 and 0, 0, 0 for version 2. This is the case from the plan where version 1 has nothing left to improve.
2. **Haiku, F1: no measurable difference.** 0.717 and 0.782, p = 0.087 over all 252 splits, and 0.05 was needed. Two of the five version 2 runs are inside version 1's range.

It isn't "worse" either. "No measurable difference" doesn't mean "no difference": version 2's runs vary three times as much as version 1's, and with that spread the test sees a gain of 0.07 only about half of the time, not 79% as the plan says.

| | Runs | F1 (lowest to highest) | Relationships, of 48 | Problems, of 20 | False claims | $ per run |
|---|---|---|---|---|---|---|
| Sonnet 5.6, version 1 | 3 | 0.998 (0.993-1.000) | 48 | 19.7 | 0 | 0.595 |
| Sonnet 5.6, version 2 | 3 | 1.000 | 48 | 20 | 0 | 0.600 |
| Haiku 5.5, version 1 | 5 | 0.717 (0.690-0.748) | 40.2 | 2.2 | 7.8 | 0.022 |
| Haiku 5.5, version 2 | 5 | 0.782 (0.714-0.864) | 39.8 | 6.4 | 3.6 | 0.034 |

**Checks.** A second scorer that shares no code with score.py agrees on all 16 runs. It isn't in this repo. `python scripts/exam.py` works out the numbers of all three tests again from the committed runs. All 57 false claims, 19 different ones, were checked against the data without knowing which version made them. All are false, so the key stays as it is.

**Where it didn't go by the plan.** Haiku's two versions ran in one job with one cap instead of two jobs, and the cap wasn't reached. The last Sonnet runs were started before Haiku was done, with only the costs known. Sonnet's scores were read before the check of Haiku's claims. And the judge isn't neutral: one session wrote the plan, five of version 2's fixes, the second scorer and this result.

# A second test, planned after the first result

Written on Dec 25, 2026, 13:58 UTC. The first exam is over and its verdict stands: version 2 is not better. It left one question open. Haiku 5.5 made 3.6 false claims a run with version 2 and 7.8 with version 1, and all five runs were below all five. That wasn't one of the two tests fixed in advance, so it could be one lucky number among many. New runs can settle it.

- **What runs:** Haiku 5.5, 10 new runs of `agent` and 10 new runs of `agent_v2` on `fresh`. The same frozen code, key, database and settings as above. They run as four jobs of 5 at the same time.
- **What counts:** only these 20 runs. The first ten are shown next to them and not mixed in.
- **Test 1:** false claims per run. **Test 2:** Verified F1, with a difference of at least 0.03. Both use a two-sided permutation test over all splits of the 20 runs. With two tests, the smaller p has to be at most 0.025 and the other at most 0.05 (Holm's rule).
- **If test 1 is real:** "with version 2, Haiku makes fewer false claims on this database". If its correct claims also fall by as much as the false ones, the sentence has to say that it claims less.
- **If test 2 is real:** "Haiku scores higher with version 2 on this database".
- **If neither is:** the first number was luck, and the README says so.
- The price per run goes next to any of these sentences.
- Nothing is run again because of its score. A run that ends in an API error may be started again once.
- **What it can't show:** anything about another database or another model. `fresh` isn't unseen any more either: its results were read before this was written. Nothing in version 2 has changed since.

# The result of the second test: the first number was luck

Written on Dec 25, 2026, after the 20 runs were in. Neither test is real, so by the plan the big difference in false claims from the first test was luck.

| Haiku 5.5, 10 runs each | Version 1 | Version 2 | p, over all 184,756 splits |
|---|---|---|---|
| **Test 1:** false claims per run | 6.4 (3 to 9) | 5.2 (2 to 10) | 0.29, needed was 0.025 |
| **Test 2:** Verified F1 | 0.719 (0.667-0.868) | 0.725 (0.642-0.839) | 0.78 |
| Relationships, of 48 | 38.6 | 38.4 | |
| Problems, of 20 | 3.3 | 3.4 | |
| $ per run | 0.025 | 0.029 | |

Run by run, false claims: 6, 8, 9, 8, 6, 6, 5, 7, 3, 6 against 4, 4, 3, 10, 8, 2, 4, 4, 4, 9. In the first test all five runs of version 2 were below all five of version 1. In this one two of the three worst runs are version 2's.

This doesn't show that the two are the same. By a t interval, version 2 could make anything from 3.4 false claims fewer to 1 more. It does make a halving, which the first test seemed to show, unlikely.

**Checks.** The runs went as planned: four jobs, the frozen code, no error, no cap reached, nothing run twice. The analysis was written before the results came in. The second scorer agrees on all 20 runs. The false claims were not checked by hand this time, and the plan didn't ask for it.

**Something neither test was about.** `fresh` has a table, `memo`, where the rules of the place are written down. Of the 30 Haiku runs in the two tests, 7 read it. They found 7 to 11 of the 20 problems. The 23 others found 0 to 4. That was noticed afterwards, like the false claims were, so it's a reason for the next test and not a result.

# A third test, of one paragraph: read the notes first

Written on Dec 25, 2026, 14:18 UTC, before any run. No model has been given this prompt yet.

The 7 of 30 Haiku runs that read the notes table of `fresh` found more problems. That can have two reasons: reading helps, or the runs that are more thorough anyway also read more. So `agent_notes` is told to read. It is version 1 with one more paragraph in its prompt:

> First read what the database says about itself. Look for tables of notes, codes, settings or comments and read them in full. A row that breaks a rule written there is an issue, and a reason written there can explain a row that only looks wrong.

- **What runs:** Haiku 5.5 on `fresh`, 10 new runs of `agent` and 10 of `agent_notes`, 100 steps, effort medium. Four jobs of 5 at the same time. The prompt and tools of `agent` are the ones that were measured before (tests/test_frozen.py), and so are the answer key, the database and the scorer.
- **What counts:** only these 20 runs.
- **Test 1:** problems found per run, of 20. **Test 2:** Verified F1, with a difference of at least 0.03. A two-sided permutation test over all splits for both, and Holm's rule: 0.025 for the smaller p, 0.05 for the other.
- **If test 1 is real:** "told to read the notes first, Haiku finds more problems on a database that has notes", with both means and the price per run.
- **If test 2 is real too:** "and it scores higher". If only test 1 is, the sentence has to say that the score didn't measurably change. If F1 or problems are really lower, that is the sentence.
- **Shown next to them, and deciding nothing:** how many runs read the table, relationships found, false claims, traps.
- A run that ends in an API error may be started again once. One that the cap cuts off is left out, and that is said.

**What it can't show.** The paragraph was written after seeing what reading does on this very database, so this isn't an exam on something unseen. It can only say whether the instruction causes the gain here. Every agent run on `merged` read the notes there without being told, so there was nothing to test on it. A database without notes gains nothing, and whether the paragraph costs something there isn't measured.

# The result of the third test: told to read the notes, Haiku finds more

Written on Dec 25, 2026, after the 20 runs were in. By the plan's rule both differences are real. The 20 runs cost $0.72.

**Told to read the notes first, Haiku finds more problems on a database that has notes, and it scores higher:** 13.1 of 20 problems a run instead of 2.6, and F1 0.86 instead of 0.72, for $0.047 a run instead of $0.025.

| Haiku 5.5, 10 runs each | `agent` | `agent_notes` | p, over all 184,756 splits |
|---|---|---|---|
| **Test 1:** problems found, of 20 | 2.6 (1 to 11) | 13.1 (11 to 16) | 0.00003 |
| **Test 2:** Verified F1 | 0.721 (0.667-0.848) | 0.860 (0.828-0.891) | 0.00003 |
| Runs that read the table of notes | 1 | 10 | |
| Relationships, of 48 | 39.9 | 42.6 | |
| False claims per run | 7.3 | 5.8 | |
| Fell for traps, of 10 | 1.0 | 0.6 | |
| Steps | 18 | 39 | |
| $ per run | 0.025 | 0.047 | |

Run by run, problems found: 1, 11, 2, 1, 1, 3, 2, 2, 1, 2 against 14, 12, 14, 11, 16, 13, 13, 12, 11, 15.

**Where it didn't go by the plan.** The four jobs didn't start together. The two `agent` jobs first did nothing, because the runner skips runs that are already there, and started again 2 minutes later. One `agent_notes` job stopped twice before its first model call, because a download that `fresh` doesn't need failed, and ran 8 minutes after the others. None of these four starts made a run or cost anything. A second scorer agrees on all 20 runs. The false claims were not checked by hand.

**Not planned, only noticed.** The gain isn't limited to the 8 problems whose rule is in the notes. Those went from 6 finds in 80 chances to 67, and the 12 others from 20 in 120 to 64. The runs that read the notes also take twice as many steps.

**How far this goes.** It is one database, the paragraph was written with it in mind, and its notes spell out the rules behind at least 8 of the 20 planted problems (the list is by hand). A database without notes gives the paragraph nothing to work with. Sonnet 5.6 reads them without being told, in all six of its runs. So the paragraph makes the small model do what the bigger one does by itself. The next test has to be on a database that had no part in this.

# What changed after the first two tests

The text at the top of verify.py, which claimed more than the file does, and the paragraph of `agent_notes` in agent.py. What `agent` and `agent_v2` send and how claims are checked is the same, but the sha256 of the six files is a different one now. The first two tests were made with the one at the top of this page, which commit b363f02 gives.

The commits were also written again on that day to correct their author lines. Contents and dates are the same, the hashes are new, and the ones on this page are the new ones. The logs in Actions show the old ones.
