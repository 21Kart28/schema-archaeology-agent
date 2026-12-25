# Results

Written by `python -m schema_archaeology.evaluate` from the runs in this folder. Verified F1 is
the mean over the runs, with the lowest and highest. The other columns are means. What the
databases and systems are is in the [README](../README.md).

**chinook_seeded**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.62 | 1.00 | 0.45 | 82% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.89 | 0.94 | 0.85 | 91% | 78% | 1.0 | 0.0 | - | - |

**sakila_seeded**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.77 | 1.00 | 0.62 | 95% | 0% | 0.0 | 24.0 | - | - |
| profiler | - | 1 | 0.60 | 0.55 | 0.66 | 57% | 82% | 17.0 | 0.0 | - | - |

**chinook_obf**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.00 | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.89 | 0.94 | 0.85 | 91% | 78% | 1.0 | 0.0 | - | - |

**sakila_obf**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.00 | 0.00 | 0.00 | 0% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.60 | 0.55 | 0.66 | 57% | 82% | 17.0 | 0.0 | - | - |

**heldout**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.54 | 1.00 | 0.37 | 65% | 0% | 0.0 | 0.0 | - | - |
| profiler | - | 1 | 0.78 | 0.79 | 0.77 | 80% | 73% | 7.0 | 0.0 | - | - |

**merged**

| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | Relationships found | Issues found | False claims | Rejected by verifier | Steps | $ per run | Fell for traps |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| name_heuristic | - | 1 | 0.35 | 0.95 | 0.21 | 30% | 0% | 1.0 | 1.0 | - | - | 0.0 of 18 |
| profiler | - | 1 | 0.56 | 0.59 | 0.54 | 67% | 23% | 37.0 | 0.0 | - | - | 7.0 of 18 |
