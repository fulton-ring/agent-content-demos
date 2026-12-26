import marimo

__generated_with = "0.18.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import asyncio
    import datetime as dt
    import json
    import time
    from collections import Counter, defaultdict
    from pathlib import Path

    import marimo as mo
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent
    from pydantic_ai.models.openrouter import OpenRouterModelSettings

    from brain import (
        ANSWER_MODEL,
        COMPANIES_DIR,
        WRITER_MODEL,
        GradeLabel,
        Question,
        company_slugs,
        docs_block,
        load_docs,
        model,
    )

    return (
        ANSWER_MODEL,
        Agent,
        BaseModel,
        COMPANIES_DIR,
        Counter,
        Field,
        GradeLabel,
        OpenRouterModelSettings,
        Path,
        Question,
        WRITER_MODEL,
        asyncio,
        company_slugs,
        defaultdict,
        docs_block,
        dt,
        json,
        load_docs,
        mo,
        model,
        time,
    )


@app.cell
def _(mo):
    mo.md(r"""
    # Does the staff assistant answer correctly, and cite the right document?

    The support agent demo puts a company's whole knowledge base in the prompt and answers with a small, cheap model
    (`deepseek-v4.1-flash`). This notebook keeps that design and changes only what a staff assistant needs:

    1. **A staff-facing prompt** (`staff_prompt.md`): colleagues, not customers; cite documents; show arithmetic.
    2. **A typed answer**: `answer`, `sources` (document ids) and `declined`, so citations can be checked exactly
       and the page can show source chips.

    It runs each company's 24 questions (from `build.py`, checked by hand) twice: as the support demo runs its model
    (reasoning off, for fast voice replies), and with reasoning on, because roll-ups over a log are where a model
    that answers straight away is likely to miscount.
    """)
    return


@app.cell
def _(ANSWER_MODEL, Agent, BaseModel, Field, Path, docs_block, dt, load_docs, model):
    class StaffAnswer(BaseModel):
        answer: str
        sources: list[str] = Field(description="Ids of the documents the answer used: site, sop, prices or log.")
        declined: bool = Field(description="True when the documents don't answer the question.")

    names = {
        "ostrander-valve": ("Ostrander Valve Works", "Otto"),
        "hollis-creek": ("Hollis Creek Engineering", "Hal"),
    }
    prompt_template = (Path(__file__).parent / "staff_prompt.md").read_text()

    def staff_agent(slug: str) -> Agent[None, StaffAnswer]:
        company, agent_name = names[slug]
        # The documents are dated 2026-12-18, so the assistant's "today" is that day, as in a demo recorded then.
        today = dt.date(2026, 12, 18).strftime("%A, %B %d, %Y")
        instructions = prompt_template.format(
            agent_name=agent_name,
            company=company,
            today=today,
            docs=docs_block(load_docs(slug)),
        )
        return Agent(model(ANSWER_MODEL), output_type=StaffAnswer, instructions=instructions)

    return names, staff_agent


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 1: ask every question, in both settings

    Each question is a fresh conversation, as in the support demo's eval. Eight run at once.
    """)
    return


@app.cell
async def _(
    COMPANIES_DIR,
    OpenRouterModelSettings,
    Question,
    asyncio,
    company_slugs,
    json,
    staff_agent,
    time,
):
    settings = {
        "reasoning off": OpenRouterModelSettings(openrouter_reasoning={"effort": "none"}),
        "reasoning on": OpenRouterModelSettings(openrouter_reasoning={"effort": "medium"}),
    }
    questions = {
        slug: [Question.model_validate(q) for q in json.loads((COMPANIES_DIR / slug / "questions.json").read_text())]
        for slug in company_slugs()
    }
    _limit = asyncio.Semaphore(8)

    async def ask(slug: str, setting: str, q: Question) -> dict:
        async with _limit:
            _started = time.perf_counter()
            _result = await staff_agent(slug).run(q.question, model_settings=settings[setting])
            return {
                "company": slug,
                "setting": setting,
                **q.model_dump(exclude={"sources"}),
                "expected_sources": q.sources,
                **_result.output.model_dump(),
                "seconds": round(time.perf_counter() - _started, 2),
                "cost_usd": float(_result.usage.cost or 0),
                "input_tokens": _result.usage.input_tokens,
            }

    answers = await asyncio.gather(
        *(ask(slug, setting, q) for setting in settings for slug, qs in questions.items() for q in qs)
    )
    print(f"answered {len(answers)} questions")
    return answers, questions


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 2: grade each answer against the documents

    The grades are the support agent's (`evals/GRADING.md` in that repo): **correct**, **declined_ok** (declined when
    the documents don't say), **wrong** (contradicts the documents, or declined something they answer),
    **made_up** (states something no document says), **unanswered**. A stronger model grades, seeing the question,
    the hand-checked expected answer, the assistant's answer and every document. Accuracy counts correct plus
    declined_ok.

    Citations are checked exactly, without a model: the cited document ids against the answer key's.
    """)
    return


@app.cell
def _(Agent, BaseModel, GradeLabel, WRITER_MODEL, docs_block, load_docs, model):
    class Grade(BaseModel):
        grade: GradeLabel
        note: str

    def judge(slug: str) -> Agent[None, Grade]:
        return Agent(
            model(WRITER_MODEL),
            output_type=Grade,
            instructions=(
                "Grade a staff assistant's answer against the company documents below and the expected answer. "
                "correct: every fact in the answer is in the documents and it answers the question (minor omissions "
                "are fine; a wrong number is not). declined_ok: the documents don't answer it and the assistant "
                "said so; answering the part the documents do cover is fine. wrong: contradicts the documents, gets a "
                "number wrong, or declines something the documents answer. made_up: states something no document "
                "says. unanswered: empty, error or off-topic. note: one plain sentence on why.\n\n"
                + docs_block(load_docs(slug))
            ),
        )

    return (judge,)


@app.cell
async def _(OpenRouterModelSettings, answers, asyncio, judge):
    _limit = asyncio.Semaphore(8)
    # Cache the documents in the grader's instructions: every call for a company repeats them.
    _cache = OpenRouterModelSettings(openrouter_cache_instructions=True)

    async def grade(a: dict) -> dict:
        async with _limit:
            _result = await judge(a["company"]).run(
                f"Question: {a['question']}\nExpected answer: {a['expected']}\n"
                f"Assistant's answer: {a['answer']}\nAssistant declined: {a['declined']}",
                model_settings=_cache,
            )
        cited, needed = set(a["sources"]), set(a["expected_sources"])
        return a | {
            "grade": _result.output.grade,
            "grade_note": _result.output.note,
            "grade_cost_usd": float(_result.usage.cost or 0),
            "cites_all_needed": needed <= cited,
            "cites_exactly": cited == needed,
        }

    graded = await asyncio.gather(*(grade(a) for a in answers))
    return (graded,)


@app.cell
def _(COMPANIES_DIR, Path, graded, json):
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "answers.json").write_text(json.dumps(graded, indent=2) + "\n")
    build_log = json.loads((COMPANIES_DIR / "build_log.json").read_text())
    return build_log, out_dir


@app.cell
def _(mo):
    mo.md(r"""
    ## Results

    Accuracy and citations by company and setting. "Cites all needed" means every document the answer key needs is
    cited (an extra citation is allowed); "cites exactly" means no extra either. Citation numbers leave out the
    decline questions, which have no source.
    """)
    return


@app.cell
def _(defaultdict, graded, mo):
    def share(flags: list[bool]) -> str:
        return f"{sum(flags) / len(flags):.0%}" if flags else "n/a"

    def summarize(rows: list[dict]) -> dict:
        answerable = [r for r in rows if r["kind"] != "decline"]
        return {
            "questions": len(rows),
            "accuracy": f"{sum(r['grade'] in ('correct', 'declined_ok') for r in rows) / len(rows):.0%}",
            "wrong or made up": sum(r["grade"] in ("wrong", "made_up") for r in rows),
            "cites all needed": share([r["cites_all_needed"] for r in answerable]),
            "cites exactly": share([r["cites_exactly"] for r in answerable]),
            "median seconds": sorted(r["seconds"] for r in rows)[len(rows) // 2],
            "answer cost per question (USD)": round(sum(r["cost_usd"] for r in rows) / len(rows), 5),
        }

    _groups = defaultdict(list)
    for _r in graded:
        _groups[(_r["setting"], _r["company"])].append(_r)
        _groups[(_r["setting"], "both")].append(_r)
    by_company = [{"setting": s, "company": c, **summarize(rows)} for (s, c), rows in sorted(_groups.items())]
    for _row in by_company:
        print(
            f"{_row['setting']:13} {_row['company']:16} accuracy {_row['accuracy']:>4}  wrong/made-up "
            f"{_row['wrong or made up']}  cites-all {_row['cites all needed']:>4}  exact {_row['cites exactly']:>4}  "
            f"median {_row['median seconds']}s"
        )
    mo.ui.table(by_company, selection=None)
    return (summarize,)


@app.cell
def _(defaultdict, graded, mo, summarize):
    _groups = defaultdict(list)
    for _r in graded:
        _groups[(_r["setting"], _r["kind"])].append(_r)
    _order = ["site", "lookup", "cross_doc", "rollup", "decline"]
    by_kind = [
        {
            "setting": s,
            "kind": k,
            **{key: v for key, v in summarize(_groups[(s, k)]).items() if "cost" not in key},
        }
        for s in ("reasoning off", "reasoning on")
        for k in _order
    ]
    for _row in by_kind:
        print(
            f"{_row['setting']:13} {_row['kind']:10} accuracy {_row['accuracy']:>4}  cites {_row['cites all needed']}"
        )
    mo.vstack(
        [
            mo.md("### By kind of question (both companies)"),
            mo.ui.table(by_kind, selection=None),
        ]
    )
    return


@app.cell
def _(mo):
    mo.md(r"""
    ### Every miss

    Each answer graded wrong, made up or unanswered, and each answerable one that left out a needed citation, with
    the grader's note. These are the failure cases a founder should read before showing the demo.
    """)
    return


@app.cell
def _(graded, mo):
    misses = [
        {
            "setting": r["setting"],
            "company": r["company"],
            "id": r["id"],
            "kind": r["kind"],
            "question": r["question"],
            "expected": r["expected"],
            "answer": r["answer"],
            "cited": ", ".join(r["sources"]),
            "grade": r["grade"],
            "note": r["grade_note"],
        }
        for r in graded
        if r["grade"] not in ("correct", "declined_ok") or (r["kind"] != "decline" and not r["cites_all_needed"])
    ]
    for _m in misses:
        print(
            f"MISS {_m['setting']:13} {_m['company']:16} {_m['id']} {_m['kind']:9} {_m['grade']:11} "
            f"cited [{_m['cited']}]: {_m['note']}"
        )
    mo.ui.table(misses, selection=None)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Cost per company

    Build cost is the two model calls in `build.py` (sample documents and the drafted questions), from
    `companies/build_log.json`. Eval cost is answering and grading the 24 questions in both settings, from this run.
    Neither counts the person-time: writing `site.md` (in a real build, crawling the site, which the support demo
    pipeline already does) and checking the answer key by hand, estimated at 20 minutes per company for a person.
    """)
    return


@app.cell
def _(build_log, graded, mo):
    cost_rows = []
    for _slug, _b in build_log.items():
        _rows = [r for r in graded if r["company"] == _slug]
        cost_rows.append(
            {
                "company": _slug,
                "build model seconds": round(_b["docs_seconds"] + _b["questions_seconds"], 1),
                "build cost (USD)": round(_b["docs_cost_usd"] + _b["questions_cost_usd"], 3),
                "answer cost, 48 answers (USD)": round(sum(r["cost_usd"] for r in _rows), 4),
                "grading cost (USD)": round(sum(r["grade_cost_usd"] for r in _rows), 3),
            }
        )
    for _c in cost_rows:
        print(
            f"cost {_c['company']:16} build ${_c['build cost (USD)']} in {_c['build model seconds']}s, "
            f"answers ${_c['answer cost, 48 answers (USD)']}, grading ${_c['grading cost (USD)']}"
        )
    print(f"total this run: ${sum(r['cost_usd'] + r['grade_cost_usd'] for r in graded):.3f}")
    mo.ui.table(cost_rows, selection=None)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 3: the first-minute page

    What an owner sees when they open the link: their company's name, four staff questions already asked and
    answered (a lookup, an answer that joins two documents, a manager's roll-up, and an honest "I don't have that"),
    each answer with chips naming the document it came from, and the documents listed with a **Sample** badge.
    The pinned answers are taken from this run in the "reasoning on" setting, picking the first correct answer of each
    kind, so the page never shows an answer the eval didn't pass.
    """)
    return


@app.cell
def _(Path, graded, load_docs, names, out_dir):
    import jinja2

    _env = jinja2.Environment(loader=jinja2.FileSystemLoader(Path(__file__).parent), autoescape=True)
    _template = _env.get_template("page.html.j2")
    for _slug, (_company, _agent_name) in names.items():
        _docs = load_docs(_slug)
        _pinned = []
        for _kind in ("lookup", "cross_doc", "rollup", "decline"):
            _ok = [
                r
                for r in graded
                if r["company"] == _slug
                and r["setting"] == "reasoning on"
                and r["kind"] == _kind
                and r["grade"] in ("correct", "declined_ok")
                and (r["kind"] == "decline" or r["cites_exactly"])
            ]
            if _ok:
                _pinned.append(_ok[0])
        _page = _template.render(
            company=_company,
            agent_name=_agent_name,
            pinned=_pinned,
            docs=_docs,
            titles={d.doc_id: d.title for d in _docs},
        )
        (out_dir / f"page-{_slug}.html").write_text(_page)
        print(f"page {_slug}: {len(_pinned)} pinned answers -> results/page-{_slug}.html")
    return


if __name__ == "__main__":
    app.run()
