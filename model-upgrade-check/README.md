# What do you have to check before moving a working AI agent to a new model?

Claude Sonnet 5.6 and Opus 5.6 came out on December 21, 2026. Anthropic's
[release notes](https://platform.claude.com/docs/en/release-notes/overview) say code written for the 5.5 models can
break on them. This spike moves one of our own working agents, [`agent-report-audit/`](../agent-report-audit/), from
Claude Sonnet 5.5 to the 5.6 models. That agent makes two typed Pydantic AI calls through OpenRouter to label our
research workers' finish reports and the manager reviews that follow them. We reran the 45 answers that have hand
labels (180 yes/no labels) and recorded agreement, cost, failures and every line we changed.

**Short answer:** the new models label as well as the old one. The plain swap ran with no errors, because our route
(OpenRouter) silently drops the setting the new models refuse. It had been dropping that same setting on Sonnet 5.5
too, so the agent never ran the way its code said. What changed is thinking and cost.

## Run it

```bash
./run.sh
```

It needs [uv](https://docs.astral.sh/uv/) and the `agent-report-audit/` folder next to this one. It reuses the saved
answers in `answers/`, so it runs in a few seconds with no key and no cost, and prints every number below to
`results/run_output.txt`. A model call is made only for an answer that isn't saved, which needs `OPENROUTER_API_KEY`.
Everything is in one marimo notebook, `upgrade.py` (`uv run marimo edit upgrade.py`).

## How it works

1. **The agent, as it is.** The notebook loads `agent-report-audit/audit.py` and runs it (no model calls, since all its
   answers are saved) to get its prompts, output schemas, model settings and the reports. The new models get exactly
   the requests Sonnet 5.5 got. Running it rewrites that folder's `results/` CSVs with identical content.
2. **The answer key.** That audit's hand labels: 30 reports on 4 fields and 15 reviews on 4 fields
   (`agent-report-audit/data/hand_labels_*.csv`). The labeller was a Claude session, not a person.
3. **Six runs of the same 45 calls.** Sonnet 5.5's original December answers. A **Sonnet 5.5 rerun** to show
   run-to-run noise. A **plain swap** to Sonnet 5.6 and to Opus 5.6, with only the model name changed. **Sonnet 5.6
   migrated** as the migration guide says, at `low` and `high` effort.
4. **What each call did.** Each try's error, every response's stop reason, input, output and thinking tokens, and
   OpenRouter's reported cost.
5. **A route check.** One request per model with `temperature=0` and OpenRouter's `require_parameters`, which fails
   instead of dropping a setting the model doesn't take.
6. **The change.** `migration.diff` moves `agent-report-audit/` to Sonnet 5.6. `git apply` takes it, and the
   notebook counts its lines.

## Expected result, written before the run

Posted on issue #392 before any 5.6 call. The plain swap runs without errors. 0 to 3 of 45 answers fail or get cut
off. Both 5.6 models agree with 168 to 176 of 180 labels. Cost per call rises 1.5× to 3× on Sonnet 5.6 and 2× to 5×
on Opus 5.6 from thinking tokens. 2 to 10 lines change.

## Results

| | Sonnet 5.5 original | Sonnet 5.5 rerun | Sonnet 5.6 plain swap | Opus 5.6 plain swap | Sonnet 5.6 low | Sonnet 5.6 high |
|---|---|---|---|---|---|---|
| hand labels matched (of 180) | 172 | 169 | 172 | 171 | 170 | 172 |
| same answer as Sonnet 5.5 original (of 180) | 180 | 177 | 174 | 175 | 176 | 174 |
| cost per call | $0.0105 | $0.0102 | $0.0130 | $0.0206 | $0.0110 | $0.0177 |
| seconds per call | 4.1 | 4.8 | 5.7 | 4.8 | 4.7 | 8.5 |
| thinking tokens per response | not saved | 0 | 352 | 16 | 165 | 804 |
| most output tokens (limit 3,000) | not saved | 1,070 | 1,397 | 911 | 1,164 | 1,855 |
| failed, cut off, schema stop | 0, not saved, not saved | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |

Ratios below compare with the Sonnet 5.5 rerun, made the same day through the same route.

- **Agreement: no change worth the name.** Every run matches 169 to 172 of the 180 labels. Two runs of Sonnet 5.5
  give different answers on 3 labels. The 5.6 runs differ from the original on 4 to 6. 5 labels are wrong in every
  run. 4 of them are reports where every model counts a method's stated limit as "something it didn't check".
- **The route hid the breaking change.** The 5.6 models refuse `temperature` with a 400 error, and so does Sonnet 5.5
  on the current API version. The audit sends `temperature=0`. With `require_parameters`, all three models return
  404 "No endpoints found that can handle the requested parameters". So OpenRouter had been dropping `temperature`
  without a word, as [its docs](https://openrouter.ai/docs/guides/routing/provider-selection) say it does by default.
  The audit's README says "temperature 0". That was never true, and it explains why the 5.5 rerun differs from the
  original.
- **What changed is thinking.** On this route Sonnet 5.5 never thought before answering. Sonnet 5.6 always does.
  At its default (medium) effort a call costs 1.28× as much and takes 1.2× as long. At `low` effort it costs 1.08×,
  and at `high` 1.74× and 1.8× as long, with no better agreement. Opus 5.6 hardly thought (16 tokens per response).
  It costs 2× because its tokens cost 2× Sonnet's.
- **Lines changed: 1 to make it run. The proper migration removes 4 lines and adds 9.** The plain swap is one line
  (the model name). `migration.diff` is the migration the guide asks for: 2 lines of code become 7 (model name, no `temperature`, effort
  set to `low`, `require_parameters` on), plus 1 line in the notebook text and 1 in the README. No error-handling code
  changed. The audit already retries any answer that fails its schema, up to four tries.
- **Spend:** $3.26 for the 225 saved calls (the route check's 404s cost nothing), against an $8 cap.

**Against the expected result:** Sonnet 5.6's cost rose 1.28×, below the predicted 1.5× to 3×. Opus 5.6's 2× came
from its price per token, not from thinking. The rest held: no errors, no cut-offs, agreement in range, and a small
change. But the reason nothing broke wasn't the one we expected: the route dropped the setting that should have
failed.

## What it shows

For an agent like this one, the model swap itself is the easy part. The checks that mattered:

1. **A saved, labelled set of answers, rerun twice on the old model.** Without the 5.5 rerun, the 3-label wobble would
   look like a difference between models.
2. **Whether your settings reach the model.** A gateway or framework that drops settings it can't pass on makes a
   swap look clean and hides that the old setup wasn't what the code said either. Turn on the strict option
   (`require_parameters` here) and see what fails.
3. **Thinking and cost per call, at an effort level you choose.** The default effort changed. Measure a few levels on
   your own set and pick one, instead of inheriting a default.

## What it doesn't show

- **Error handling for the new stop reason is untested.** No answer failed, got cut off or stopped with
  `schema_enforcement_failed` in 225 calls, so we never saw the audit's retry loop handle one.
- **Only through OpenRouter**, as the audit runs. Called directly, the plain swap's `temperature=0` would fail with a
  400 error, per the migration guide. We had no direct API key to show it.
- **A small, easy answer key.** 45 calls and 180 labels, made by a Claude session. It can't separate close models, and
  it can't show gains on hard cases. The audit's other 336 calls weren't rerun (sub-issue #395).
- **One task.** Short single-turn extraction with a schema. The release notes' other breaking changes (editing
  earlier turns, forced tool use, prefill, thinking budgets) don't apply to it. An agent that uses tools or long
  conversations has more to check. Pydantic AI sends a JSON schema `response_format` here, not a forced tool call.
- **Which provider served each call** is recorded only for the migrated runs (Anthropic, Azure and Google served
  them about equally).

## Looked at first

Anthropic's [release notes](https://platform.claude.com/docs/en/release-notes/overview) and the
[Sonnet 5.6](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide) and
[Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/migration-guide) migration guides,
[effort](https://platform.claude.com/docs/en/build-with-claude/effort), OpenRouter's
[provider routing](https://openrouter.ai/docs/guides/routing/provider-selection) and
[reasoning](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens) docs, and its model list (the
`supported_parameters` and `reasoning` defaults for each model). The agent, its prompts and its labels are reused from
`agent-report-audit/` unchanged.

## Files

- `upgrade.py`: the notebook. `run.sh`: one command.
- `answers/<run>/`: every saved answer with stop reasons, tokens, cost and errors. `answers/route_check.json`.
- `migration.diff`: the change to `agent-report-audit/`.
- `results/runs.csv`, `results/run_output.txt`: the numbers from the last run.
