# Results

Written by `python -m schema_archaeology.evaluate` from the runs in this folder. Verified F1 is
the mean over the runs, with the lowest and highest. The other columns are means. What the
databases and systems are is in [benchmark.md](../docs/benchmark.md#the-systems). The README
calls `single_shot` "one call, no tools" and `name_heuristic` "column names only".

**merged**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run | Fell for traps |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.35 | 0.95 | 0.21 | 30% | 0% | 1.0 | 1.0 | - | - | 0.0 of 18 |
| profiler | - | 1 | 0.56 | 0.59 | 0.54 | 67% | 23% | 37.0 | 0.0 | - | - | 7.0 of 18 |
| names_only | claude-haiku-5-5 | 5 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.00 | 0.0 of 18 |
| single_shot | claude-haiku-5-5 | 5 | 0.66 (0.63-0.69) | 0.93 | 0.51 | 71% | 5% | 3.6 | 9.6 | 1 | 0.01 | 1.2 of 18 |
| single_shot | claude-opus-5-6 | 3 | 0.80 (0.78-0.81) | 0.91 | 0.71 | 94% | 18% | 7.0 | 5.3 | 1 | 0.35 | 5.0 of 18 |
| single_shot | claude-sonnet-5-6 | 3 | 0.80 (0.80-0.82) | 0.91 | 0.72 | 94% | 21% | 7.0 | 6.3 | 1 | 0.16 | 4.7 of 18 |
| agent | claude-haiku-5-5 | 5 | 0.75 (0.70-0.79) | 0.86 | 0.66 | 79% | 38% | 10.4 | 0.8 | 23 | 0.04 | 3.4 of 18 |
| agent | claude-opus-5-6 | 3 | 0.99 (0.98-0.99) | 0.99 | 0.99 | 100% | 97% | 1.0 | 0.7 | 9 | 1.64 | 1.0 of 18 |
| agent | claude-sonnet-5-6 | 3 | 0.97 (0.96-0.98) | 0.96 | 0.98 | 100% | 94% | 4.0 | 2.0 | 29 | 0.87 | 4.0 of 18 |
| agent_unverified | claude-haiku-5-5 | 5 | 0.77 (0.71-0.80) | 0.86 | 0.69 | 83% | 36% | 11.2 | 0.0 | 20 | 0.04 | 5.4 of 18 |
| hybrid | claude-haiku-5-5 | 5 | 0.77 (0.72-0.81) | 0.93 | 0.65 | 76% | 40% | 4.6 | 0.2 | 20 | 0.04 | 1.6 of 18 |

**fresh**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run | Fell for traps |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.45 | 1.00 | 0.29 | 42% | 0% | 0.0 | 0.0 | - | - | 0.0 of 10 |
| profiler | - | 1 | 0.42 | 0.55 | 0.34 | 44% | 10% | 19.0 | 0.0 | - | - | 1.0 of 10 |
| agent | claude-haiku-5-5 | 25 | 0.72 (0.67-0.87) | 0.86 | 0.62 | 82% | 14% | 7.0 | 0.3 | 19 | 0.02 | 0.9 of 10 |
| agent | claude-sonnet-5-6 | 3 | 1.00 (0.99-1.00) | 1.00 | 1.00 | 100% | 98% | 0.0 | 0.3 | 17 | 0.59 | 0.0 of 10 |
| agent_v2 | claude-haiku-5-5 | 15 | 0.74 (0.64-0.86) | 0.90 | 0.64 | 81% | 22% | 4.7 | 0.9 | 27 | 0.03 | 0.3 of 10 |
| agent_v2 | claude-sonnet-5-6 | 3 | 1.00 (1.00-1.00) | 1.00 | 1.00 | 100% | 100% | 0.0 | 0.0 | 16 | 0.60 | 0.0 of 10 |
| agent_notes | claude-haiku-5-5 | 10 | 0.86 (0.83-0.89) | 0.91 | 0.82 | 89% | 66% | 5.8 | 0.6 | 39 | 0.05 | 0.6 of 10 |

Haiku 5.5 ran on this one for three tests, each judged with its own runs only, in [exam-plan.md](../docs/exam-plan.md). The rows above hold all of them. Runs 1 to 5 of `agent` and `agent_v2` are the first test and 6 to 15 the second. Runs 16 to 25 of `agent` and 1 to 10 of `agent_notes` are the third.

**heldout**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.54 | 1.00 | 0.37 | 65% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.78 | 0.79 | 0.77 | 80% | 73% | 7.0 | 0.0 | - | - |
| names_only | claude-haiku-5-5 | 5 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.00 |
| names_only | claude-opus-5-6 | 3 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.02 |
| names_only | claude-sonnet-5-6 | 3 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.01 |
| single_shot | claude-haiku-5-5 | 5 | 0.83 (0.81-0.85) | 1.00 | 0.71 | 94% | 40% | 0.0 | 3.0 | 1 | 0.00 |
| single_shot | claude-opus-5-6 | 3 | 0.75 (0.75-0.75) | 1.00 | 0.60 | 100% | 7% | 0.0 | 0.0 | 1 | 0.08 |
| single_shot | claude-sonnet-5-6 | 3 | 0.88 (0.87-0.91) | 1.00 | 0.79 | 100% | 51% | 0.0 | 1.7 | 1 | 0.06 |
| agent | claude-haiku-5-5 | 5 | 0.91 (0.89-0.92) | 0.99 | 0.83 | 99% | 63% | 0.2 | 0.0 | 12 | 0.01 |
| agent | claude-opus-5-6 | 3 | 1.00 (1.00-1.00) | 1.00 | 1.00 | 100% | 100% | 0.0 | 0.0 | 6 | 0.49 |
| agent | claude-sonnet-5-6 | 3 | 1.00 (1.00-1.00) | 1.00 | 1.00 | 100% | 100% | 0.0 | 0.0 | 8 | 0.24 |
| agent_unverified | claude-haiku-5-5 | 5 | 0.91 (0.89-0.94) | 1.00 | 0.84 | 99% | 64% | 0.0 | 0.0 | 11 | 0.01 |
| hybrid | claude-haiku-5-5 | 5 | 0.95 (0.92-0.96) | 1.00 | 0.90 | 100% | 76% | 0.0 | 0.0 | 8 | 0.01 |

**chinook_obf**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.00 | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.89 | 0.94 | 0.85 | 91% | 78% | 1.0 | 0.0 | - | - |
| names_only | claude-haiku-5-5 | 5 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.00 |
| names_only | claude-opus-5-6 | 3 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.01 |
| names_only | claude-sonnet-5-6 | 3 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.00 |
| single_shot | claude-haiku-5-5 | 5 | 0.65 (0.60-0.71) | 0.85 | 0.53 | 75% | 27% | 2.0 | 6.6 | 1 | 0.00 |
| single_shot | claude-opus-5-6 | 3 | 0.74 (0.73-0.76) | 0.92 | 0.62 | 100% | 15% | 1.0 | 0.0 | 1 | 0.07 |
| single_shot | claude-sonnet-5-6 | 3 | 0.81 (0.79-0.82) | 1.00 | 0.68 | 100% | 30% | 0.0 | 0.7 | 1 | 0.04 |
| agent | claude-haiku-5-5 | 5 | 0.87 (0.74-0.92) | 0.97 | 0.78 | 96% | 56% | 0.4 | 0.4 | 16 | 0.01 |
| agent | claude-opus-5-6 | 3 | 0.97 (0.97-0.97) | 1.00 | 0.95 | 100% | 89% | 0.0 | 0.0 | 6 | 0.32 |
| agent | claude-sonnet-5-6 | 3 | 0.96 (0.92-0.97) | 0.98 | 0.93 | 100% | 85% | 0.3 | 0.3 | 7 | 0.14 |
| agent_unverified | claude-haiku-5-5 | 5 | 0.84 (0.71-0.89) | 0.97 | 0.74 | 93% | 51% | 0.4 | 0.0 | 14 | 0.01 |
| hybrid | claude-haiku-5-5 | 5 | 0.83 (0.80-0.86) | 0.95 | 0.74 | 78% | 69% | 0.8 | 0.0 | 9 | 0.01 |

**sakila_obf**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.00 | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.60 | 0.55 | 0.66 | 57% | 82% | 17.0 | 0.0 | - | - |
| names_only | claude-haiku-5-5 | 5 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.00 |
| names_only | claude-opus-5-6 | 3 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.01 |
| names_only | claude-sonnet-5-6 | 3 | 0.00 (0.00-0.00) | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | 1 | 0.00 |
| single_shot | claude-haiku-5-5 | 5 | 0.62 (0.57-0.69) | 0.80 | 0.51 | 68% | 20% | 4.2 | 8.0 | 1 | 0.00 |
| single_shot | claude-opus-5-6 | 3 | 0.85 (0.84-0.86) | 0.99 | 0.74 | 100% | 24% | 0.3 | 0.7 | 1 | 0.12 |
| single_shot | claude-sonnet-5-6 | 3 | 0.83 (0.81-0.86) | 1.00 | 0.71 | 100% | 15% | 0.0 | 0.0 | 1 | 0.05 |
| agent | claude-haiku-5-5 | 5 | 0.69 (0.11-0.90) | 0.77 | 0.64 | 72% | 49% | 3.6 | 2.2 | 13 | 0.01 |
| agent | claude-opus-5-6 | 3 | 0.92 (0.92-0.93) | 1.00 | 0.85 | 90% | 76% | 0.0 | 0.0 | 6 | 0.37 |
| agent | claude-sonnet-5-6 | 3 | 0.95 (0.94-0.95) | 0.99 | 0.91 | 100% | 73% | 0.3 | 0.3 | 8 | 0.18 |
| agent_unverified | claude-haiku-5-5 | 5 | 0.69 (0.48-0.89) | 0.87 | 0.59 | 68% | 42% | 2.6 | 0.0 | 14 | 0.02 |
| hybrid | claude-haiku-5-5 | 5 | 0.58 (0.54-0.62) | 0.68 | 0.51 | 46% | 60% | 8.0 | 0.2 | 10 | 0.01 |

**chinook_seeded**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.62 | 1.00 | 0.45 | 82% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.89 | 0.94 | 0.85 | 91% | 78% | 1.0 | 0.0 | - | - |
| names_only | claude-haiku-5-5 | 5 | 0.71 (0.71-0.71) | 1.00 | 0.55 | 100% | 0% | 0.0 | 0.0 | 1 | 0.00 |
| single_shot | claude-haiku-5-5 | 5 | 0.84 (0.79-0.89) | 1.00 | 0.72 | 100% | 38% | 0.0 | 3.4 | 1 | 0.00 |
| agent | claude-haiku-5-5 | 5 | 0.91 (0.89-0.92) | 1.00 | 0.84 | 100% | 64% | 0.0 | 0.0 | 11 | 0.01 |
| agent_unverified | claude-haiku-5-5 | 5 | 0.92 (0.89-0.95) | 1.00 | 0.85 | 100% | 67% | 0.0 | 0.0 | 9 | 0.01 |

**sakila_seeded**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.77 | 1.00 | 0.62 | 95% | 0% | 0.0 | 24.0 | - | - |
| profiler | - | 1 | 0.60 | 0.55 | 0.66 | 57% | 82% | 17.0 | 0.0 | - | - |
| names_only | claude-haiku-5-5 | 5 | 0.79 (0.79-0.79) | 1.00 | 0.66 | 100% | 0% | 0.0 | 8.2 | 1 | 0.00 |
| single_shot | claude-haiku-5-5 | 5 | 0.86 (0.84-0.90) | 1.00 | 0.76 | 100% | 31% | 0.0 | 2.2 | 1 | 0.00 |
| agent | claude-haiku-5-5 | 5 | 0.95 (0.95-0.95) | 1.00 | 0.91 | 100% | 73% | 0.0 | 1.0 | 12 | 0.01 |
| agent_unverified | claude-haiku-5-5 | 5 | 0.95 (0.94-0.97) | 1.00 | 0.90 | 100% | 69% | 0.0 | 0.0 | 10 | 0.01 |
