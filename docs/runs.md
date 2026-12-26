# When a run stops early, and how to go on

`explore` ends when the model calls `finish`. It also ends at a limit (`--steps`, `--max-usd`, an hour, ten million tokens), when the API fails after the SDK's own retries, when a reply is cut off, and on Ctrl-C. Whatever was recorded by then is written to `report.md` and `report.json`.

## A limit can leave very little

The model is told how many steps are left. It is not told about money, and a limit is checked between model calls, so a run can pass `--max-usd` by the price of one call.

The bigger models record late. They read first and then make most of their claims in one or two steps. This is the share of a run's cost that was spent when the first claim was accepted, for the three runs of the agent on each database (from the `trace.jsonl` of each run):

| | Held-out, 13 tables | Two companies merged, 44 tables |
|---|---|---|
| Opus 5.6 | 91%, 45%, 90% | 56%, 92%, 42% |
| Sonnet 5.6 | 34%, 24%, 20% | 30%, 29%, 26% |

So a limit is a cliff for Opus. Its second run on the merged database cost $1.52. Played back under a limit of $0.76, it stops after six steps and $0.95 with an empty report ([`tests/test_replay.py`](../tests/test_replay.py) does this). The default of `explore` is `--max-usd 2`, and 44 tables cost $1.52 to $1.71, so a database half as big again would be cut by default.

## Going on

After every whole step, `explore` writes `state.json` into the run's folder: the conversation, the notebook of claims and the bill. `--resume` starts from that file instead of from the beginning.

```
schema-archaeology data/heldout.sqlite explore -o run --max-usd 0.30
schema-archaeology data/heldout.sqlite explore -o run --resume --max-usd 2
```

- **Limits count for the whole run.** Raise the one that stopped it, or the resumed run stops again before its first call. The last line of a stopped run says which.
- **It has to be the same agent.** Give `--model`, `--v2` and `--notes` as before. With another model, prompt or set of tools the run is refused.
- **The step that was cut is asked again.** State is only written after a whole step, so Ctrl-C in the middle of a model call costs that call a second time. A reply that was cut off for its length is asked for again and can be cut off again.
- **The first call after a pause is dearer.** A running agent pays a tenth of the input price or less for the part of the conversation that the request before it already sent. After a few minutes the provider has forgotten that part, and the whole conversation is paid for in full.
- **The data may have moved on.** Results in the saved conversation are as old as the first part. New claims are checked against the data as it is now.
- **`state.json` holds every row the model has seen**, like `trace.jsonl`. It is removed when the model calls `finish`.
- Without `--resume`, `explore` doesn't write into a folder that already holds a run. `--force` writes over it.

The benchmark never resumes a run. A run that was cut there is not a result ([`evaluate.py`](../schema_archaeology/evaluate.py)).

## What was tested, and what was not

Tested without a model: a committed run is played back from its trace, cut by a lower limit and resumed with a new connection and a new notebook. Both parts together ask the model exactly what the uncut run asked, and end with the committed report and the same bill. One of the two runs takes claims back before the cut, and the ids go on where they were.

**No resumed run has reached the API yet.** The model's replies go back to the API as the SDK's own objects, thinking blocks included. A resumed run sends them as they were saved in a file. With the SDK (anthropic 2.25) and a transport that sends nothing, both give the same request body, and a test keeps the saved form equal to what the API sent. That the API takes a conversation which went through a file is expected and not shown. One Haiku run on the held-out database, cut after three steps and resumed, would show it for about two cents.
