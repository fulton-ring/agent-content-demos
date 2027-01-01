import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")

with app.setup:
    import asyncio
    import contextlib
    import importlib.util
    import io
    import json
    import os
    import time
    from pathlib import Path
    from typing import Any, Literal

    import marimo as mo
    import pandas as pd
    from pydantic import BaseModel
    from pydantic_ai import Agent
    from pydantic_ai.messages import ModelResponse
    from pydantic_ai.models.openrouter import OpenRouterModelSettings

    HERE = Path(__file__).parent
    AUDIT_DIR = HERE.parent / "agent-report-audit"  # the agent we move to the new models, reused as it is
    ANSWERS = HERE / "answers"  # committed model answers, so a rerun costs nothing
    RESULTS = HERE / "results"


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    # What do you have to check before moving a working agent to a new model?

    Claude Sonnet 5.6 and Opus 5.6 came out on December 21, 2026. Anthropic's release notes say code written for
    the 5.5 models can break on them: thinking is always on, Sonnet's default effort drops from high to medium,
    `temperature` returns an error, and a structured answer can stop with a new reason, `schema_enforcement_failed`.

    We test that on a working agent of our own: `agent-report-audit/`, which reads our research workers' finish
    reports and the manager's reviews with two typed Pydantic AI calls to Claude Sonnet 5.5 on OpenRouter. It has
    **hand labels for 45 of its answers** (30 reports on 4 fields, 15 reviews on 4 fields: 180 labels). We rerun
    those 45 on the new models and record agreement with the hand labels, cost, failed and cut-off answers, and
    every line of code we had to change.

    **Expected result, written before the run** (issue #392): the plain swap runs without errors, 0 to 3 of 45
    answers fail or get cut off, both 5.6 models agree with 168 to 176 of the 180 labels (Sonnet 5.5: 172), cost per
    call rises 1.5× to 3× on Sonnet 5.6 and 2× to 5× on Opus 5.6 from thinking tokens, and 2 to 10 lines change.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## The agent and its answer key

    We load `agent-report-audit/audit.py` as it is and run it. With every answer saved it makes no model calls and
    takes about a second. That gives us its prompts, its output schemas, its model settings and the finish comments,
    so the new models get exactly the requests Sonnet 5.5 got. (Running it rewrites that folder's `results/` CSVs with
    the same content.)
    """)
    return


@app.cell
def _():
    _spec = importlib.util.spec_from_file_location("audit_notebook", AUDIT_DIR / "audit.py")
    assert _spec and _spec.loader, "agent-report-audit/audit.py not found"
    _module = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_module)
    _key = os.environ.pop("OPENROUTER_API_KEY", None)  # so the audit can't make calls of its own
    with contextlib.redirect_stdout(io.StringIO()):  # the audit prints its own results; we don't need them
        _, audit = _module.app.run()
    if _key:
        os.environ["OPENROUTER_API_KEY"] = _key

    hand_reports = pd.read_csv(AUDIT_DIR / "data/hand_labels_reports.csv")
    hand_reviews = pd.read_csv(AUDIT_DIR / "data/hand_labels_reviews.csv")
    _finishes = audit["finishes"].set_index("id")
    _issues = audit["issues"]

    # The same prompt text the audit builds for each call
    items = []  # (kind, saved-answer name, prompt)
    for _cid in hand_reports["comment_id"]:
        _row = _finishes.loc[_cid]
        _issue = f"ISSUE #{_row['number']}: {_issues[_row['number']]['title']}"
        items.append(("report", f"{_cid}", f"{_issue}\n\nREPORT:\n{_row['body']}"))
    for _cid in hand_reviews["comment_id"]:
        _row = _finishes.loc[_cid]
        _issue = f"ISSUE #{_row['number']}: {_issues[_row['number']]['title']}"
        _text = f"{_issue}\n\nWORKER REPORT:\n{_row['body']}\n\nMANAGER REVIEW:\n{_row['review']}"
        items.append(("review", f"{_cid}-{int(_row['review_id'])}", _text))
    print(f"{len(items)} calls: {len(hand_reports)} reports and {len(hand_reviews)} reviews with hand labels")
    print(f"The audit's model: {audit['MODEL']}, settings: {dict(audit['SETTINGS'])}")
    return audit, hand_reports, hand_reviews, items


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## The runs

    Each run sends the same 45 prompts with one model and one set of settings.

    - **sonnet-5.5 rerun:** the audit as it is, run again. Two runs of the same model differ a little, so this shows
      how big a gap between models has to be before it means anything.
    - **plain swap:** only the model name changed, everything else as in the audit (`temperature=0`,
      `max_tokens=3000`, no effort set, the audit's retry loop).
    """)
    return


@app.cell
def _(audit):
    AUDIT_SETTINGS = audit["SETTINGS"]
    RUNS = {
        "sonnet-5.5 rerun": ("anthropic/claude-sonnet-5.5", AUDIT_SETTINGS),
        "sonnet-5.6 plain swap": ("anthropic/claude-sonnet-5.6", AUDIT_SETTINGS),
        "opus-5.6 plain swap": ("anthropic/claude-opus-5.6", AUDIT_SETTINGS),
    }

    def migrated(effort: Literal["low", "high"]) -> OpenRouterModelSettings:
        return OpenRouterModelSettings(
            max_tokens=3000,
            openrouter_usage={"include": True},
            openrouter_reasoning={"effort": effort},  # was unset; Sonnet 5.6's default is medium, 5.5's was high
            openrouter_provider={"require_parameters": True},  # fail, don't drop, a setting the model doesn't take
        )

    RUNS |= {f"sonnet-5.6 migrated, effort {e}": ("anthropic/claude-sonnet-5.6", migrated(e)) for e in ["low", "high"]}
    return (RUNS,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## One call, with everything that can go wrong recorded

    This is the audit's own retry loop (four tries, a pause, any exception counts as a failed try), with more
    recorded: each try's error, the provider's stop reason for every response, tokens in, out and spent thinking,
    and cost. Pydantic AI also re-asks the model up to twice when the output doesn't fit the schema; those count as
    extra responses. Answers are saved under `answers/<run>/` and reused on the next run.
    """)
    return


@app.cell
async def _(RUNS, audit, items):
    async def ask(run: str, kind: str, name: str, text: str, slots: asyncio.Semaphore) -> None:
        saved = ANSWERS / run / kind / f"{name}.json"
        if saved.exists():
            return
        model, settings = RUNS[run]
        output_type = audit["ReportClaims"] if kind == "report" else audit["ReviewFindings"]
        instructions = audit["REPORT_INSTRUCTIONS"] if kind == "report" else audit["REVIEW_INSTRUCTIONS"]
        agent = Agent(f"openrouter:{model}", output_type=output_type, instructions=instructions, retries=2)
        answer: dict[str, Any] = {"output": None, "usd": 0.0, "seconds": 0.0, "errors": [], "stops": [], "tokens": []}
        async with slots:
            for attempt in range(4):
                t0 = time.time()
                try:
                    result = await agent.run(text, model_settings=settings)
                except Exception as e:  # rate limits, network errors, request rejected, output that failed the schema
                    answer["seconds"] += time.time() - t0
                    answer["errors"].append(f"{type(e).__name__}: {e!s:.300}")
                    await asyncio.sleep(5 * (attempt + 1))
                    continue
                answer["seconds"] += time.time() - t0
                for m in result.new_messages():
                    if isinstance(m, ModelResponse):
                        details = m.provider_details or {}
                        answer["usd"] += float(details.get("cost") or 0)
                        answer["stops"].append(details.get("finish_reason") or m.finish_reason)
                        answer.setdefault("providers", []).append(details.get("downstream_provider"))
                        answer["tokens"].append(
                            {
                                "in": m.usage.input_tokens,
                                "out": m.usage.output_tokens,
                                "thinking": m.usage.details.get("reasoning_tokens", 0),
                            }
                        )
                assert isinstance(result.output, BaseModel), "the model answered with text, not the schema"
                answer["output"] = result.output.model_dump()
                break
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(answer, indent=1, ensure_ascii=False))

    _todo = [(r, k, n, t) for r in RUNS for k, n, t in items if not (ANSWERS / r / k / f"{n}.json").exists()]
    print(f"{len(RUNS) * len(items)} answers needed, {len(_todo)} not saved yet")
    if _todo and os.environ.get("OPENROUTER_API_KEY"):
        _slots = asyncio.Semaphore(8)
        _t0 = time.time()
        await asyncio.gather(*(ask(*c, _slots) for c in _todo))
        print(f"asked {len(_todo)} in {time.time() - _t0:.0f} s")
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Agreement with the hand labels

    Each answer is turned into the audit's 8 yes/no fields the same way the audit does it: a report field is yes
    if its list has anything in it; a review has a claim problem if it lists one of the four claim kinds, and an
    undisclosed one if any of those isn't marked disclosed. `sonnet-5.5 original` is the audit's own saved answers
    from December, the run its published numbers come from.
    """)
    return


@app.cell
def _(RUNS, audit, hand_reports, hand_reviews, items):
    REPORT_FIELDS = ["checks", "clean_rerun", "unchecked", "failures"]
    REVIEW_FIELDS = ["outcome", "reran", "claim_problem", "undisclosed_claim_problem"]
    _claim_kinds = audit["CLAIM_KINDS"]
    _folders = {"sonnet-5.5 original": AUDIT_DIR / "answers"} | {r: ANSWERS / r for r in RUNS}

    def fields(kind: str, output: dict | None) -> dict:
        if output is None:
            return {}
        if kind == "report":
            return {f: bool(output[f]) for f in REPORT_FIELDS}
        claims = [p for p in output["problems"] if p["kind"] in _claim_kinds]
        return {
            "outcome": output["outcome"],
            "reran": output["reran"],
            "claim_problem": bool(claims),
            "undisclosed_claim_problem": any(not p["disclosed"] for p in claims),
        }

    _hand = {str(r["comment_id"]): {f: bool(r[f]) for f in REPORT_FIELDS} for _, r in hand_reports.iterrows()}
    for _, _r in hand_reviews.iterrows():
        _name = next(n for k, n, _ in items if k == "review" and n.startswith(f"{_r['comment_id']}-"))
        _hand[_name] = {f: _r[f] if f == "outcome" else bool(_r[f]) for f in REVIEW_FIELDS}

    _rows = []  # one row per run, item and field
    for _run, _folder in _folders.items():
        for _kind, _name, _ in items:
            _saved = json.loads((_folder / _kind / f"{_name}.json").read_text())
            _got = fields(_kind, _saved["output"])
            for _f, _want in _hand[_name].items():
                _rows.append({"run": _run, "item": _name, "field": _f, "hand": _want, "model": _got.get(_f)})
    labels = pd.DataFrame(_rows)
    labels["agree"] = labels["hand"] == labels["model"]

    _by_field = labels.pivot_table(index="field", columns="run", values="agree", aggfunc="sum", sort=False)
    _by_field.loc["total (of 180)"] = _by_field.sum()
    print(_by_field[list(_folders)].astype(int).to_markdown())

    _base = labels[labels["run"] == "sonnet-5.5 original"].set_index(["item", "field"])["model"]
    print("\nSame answer as the original Sonnet 5.5 run, out of 180 fields:")
    for _run in RUNS:
        _same = labels[labels["run"] == _run].set_index(["item", "field"])["model"] == _base
        print(f"  {_run}: {int(_same.sum())}")
    return (labels,)


@app.cell
def _(labels):
    _wrong = labels[~labels["agree"]].pivot_table(
        index=["item", "field", "hand"], columns="run", values="model", aggfunc="first"
    )
    print("Every label a run got wrong (blank: that run got it right):")
    print(_wrong.fillna("").to_markdown())
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Cost, time, thinking, failures and cut-offs

    Cost is what OpenRouter reported for each call. A **failed** answer is one with no output after four tries. A
    **cut-off** is a response that stopped because it hit `max_tokens`. A **schema stop** is the new
    `schema_enforcement_failed`. Tries that raised an error and were retried are counted separately.
    """)
    return


@app.cell
def _(RUNS, items):
    _rows = []
    for _run in RUNS:
        _answers = [json.loads((ANSWERS / _run / k / f"{n}.json").read_text()) for k, n, _ in items]
        _stops = [s for a in _answers for s in a["stops"]]
        _tokens = [t for a in _answers for t in a["tokens"]]
        _rows.append(
            {
                "run": _run,
                "calls": len(_answers),
                "cost": f"${sum(a['usd'] for a in _answers):.2f}",
                "per call": f"${sum(a['usd'] for a in _answers) / len(_answers):.4f}",
                "s per call": round(sum(a["seconds"] for a in _answers) / len(_answers), 1),
                "output tokens per response": round(sum(t["out"] for t in _tokens) / len(_tokens)),
                "of which thinking": round(sum(t["thinking"] for t in _tokens) / len(_tokens)),
                "most output tokens": max(t["out"] for t in _tokens),
                "failed": sum(a["output"] is None for a in _answers),
                "retried tries": sum(len(a["errors"]) for a in _answers),
                "schema re-asks": len(_stops) - len(_answers),
                "cut-off": sum(s in ("length", "max_tokens") for s in _stops),
                "schema stop": sum(s == "schema_enforcement_failed" for s in _stops),
            }
        )
    _original = [json.loads((AUDIT_DIR / "answers" / k / f"{n}.json").read_text()) for k, n, _ in items]
    _rows.insert(
        0,
        {
            "run": "sonnet-5.5 original",
            "calls": len(_original),
            "cost": f"${sum(a['usd'] for a in _original):.2f}",
            "per call": f"${sum(a['usd'] for a in _original) / len(_original):.4f}",
            "s per call": round(sum(a["seconds"] for a in _original) / len(_original), 1),
            "failed": sum(a["output"] is None for a in _original),
        },
    )
    costs = pd.DataFrame(_rows).set_index("run")
    print(costs.T.fillna("not saved").to_markdown())
    _spent = sum(json.loads(f.read_text())["usd"] for f in ANSWERS.glob("*/*/*.json"))
    print(f"\nSpent on this spike's {len(list(ANSWERS.glob('*/*/*.json')))} saved calls: ${_spent:.2f}")
    RESULTS.mkdir(exist_ok=True)
    costs.to_csv(RESULTS / "runs.csv")
    return (costs,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Why the plain swap didn't break: the route drops what the model refuses

    The release notes say a request with `temperature` gets a 400 error from the 5.6 models (and from Sonnet 5.5,
    on the current API version). The audit sends `temperature=0`, yet no call failed. OpenRouter's model list
    doesn't include `temperature` among these models' supported parameters, and by default it drops a setting a
    provider doesn't take instead of failing. Its `require_parameters` option makes it fail instead. We send one
    small request with `temperature=0` and that option to each model; a 404 means the setting was being dropped.
    """)
    return


@app.cell
async def _():
    _saved = ANSWERS / "route_check.json"
    if not _saved.exists() and os.environ.get("OPENROUTER_API_KEY"):
        _checks = {}
        for _model in ["anthropic/claude-sonnet-5.5", "anthropic/claude-sonnet-5.6", "anthropic/claude-opus-5.6"]:
            _agent = Agent(f"openrouter:{_model}", output_type=list[str], instructions="Name three fruits.")
            _settings = OpenRouterModelSettings(
                temperature=0, max_tokens=3000, openrouter_provider={"require_parameters": True}
            )
            try:
                _result = await _agent.run("Go.", model_settings=_settings)
                _checks[_model] = f"answered: {_result.output}"
            except Exception as e:  # the outcome we're testing for is an error
                _checks[_model] = f"{type(e).__name__}: {e!s:.160}"
        _saved.write_text(json.dumps(_checks, indent=1))
    if _saved.exists():
        for _model, _outcome in json.loads(_saved.read_text()).items():
            print(f"{_model} with temperature=0 and require_parameters: {_outcome}")
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Every line we changed

    `migration.diff` is the change that moves `agent-report-audit/` to Sonnet 5.6, as the migration guide asks:
    the model name, no `temperature`, an explicit effort level (`low`, since the audit ran with no thinking on
    Sonnet 5.5 and the guide says to start there), and `require_parameters` so a dropped setting fails loudly. The
    `max_tokens=3000` stays: the most any response used was well under half of it at `low` and `high` effort. The
    audit's retry loop already discards any answer that fails the schema and asks again (four tries), which is what
    the guide asks for `schema_enforcement_failed`, so that needs no new code. It applies with `git apply`.
    """)
    return


@app.cell
def _():
    _diff = (HERE / "migration.diff").read_text().splitlines()
    _files, _file = {}, ""
    for _line in _diff:
        if _line.startswith("+++ "):
            _file = _line.removeprefix("+++ b/")
        elif _line[:1] in "+-" and not _line.startswith("--- "):
            _files.setdefault(_file, {"removed": 0, "added": 0})["removed" if _line[0] == "-" else "added"] += 1
    print(pd.DataFrame(_files).T.to_markdown())
    print("\n".join(_diff))
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## What it shows

    - **The new models do this task as well as the old one.** Both 5.6 models, at every effort level tried, agree
      with 170 to 172 of the 180 hand labels. Sonnet 5.5 agreed with 172 the first time and 169 when run again, so
      the gap between models is smaller than the gap between two runs of the same model. A set of 45 answers can't
      separate them, and doesn't need to: nothing got worse.
    - **Nothing broke, but not because nothing changed.** The breaking change that touches this agent
      (`temperature` is refused) never reached it: OpenRouter drops `temperature` for Sonnet 5.5 and both 5.6
      models without saying so. The audit has asked for `temperature=0` since it was built and never got it.
      Through a route that drops settings, "it still runs" says nothing about whether your settings still apply.
    - **What changed is cost and thinking.** Sonnet 5.5 spent no tokens thinking on this route. Sonnet 5.6 always
      thinks, more at higher effort, and its cost per call follows. Opus 5.6 barely thought, and costs twice as
      much because its tokens cost twice as much.

    ## What didn't work, or isn't shown

    - No answer failed, got cut off or hit `schema_enforcement_failed` in 225 new-model calls, so the error
      handling the release notes ask for is untested here. The audit's retry loop should cover it, but we never
      saw it fire.
    - We called the models only through OpenRouter, as the audit does. Called directly, the plain swap's
      `temperature=0` gets a 400 error, per the migration guide; we had no direct API key to show it.
    """)
    return


if __name__ == "__main__":
    app.run()
