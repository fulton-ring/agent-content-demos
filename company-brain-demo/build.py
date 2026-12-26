import marimo

__generated_with = "0.18.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import json
    import os
    import re
    import time

    import marimo as mo
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent

    from brain import (
        COMPANIES_DIR,
        SAMPLE_LABEL,
        WRITER_MODEL,
        Question,
        company_slugs,
        docs_block,
        load_docs,
        model,
    )

    return (
        Agent,
        BaseModel,
        COMPANIES_DIR,
        Field,
        Question,
        SAMPLE_LABEL,
        WRITER_MODEL,
        company_slugs,
        docs_block,
        json,
        load_docs,
        mo,
        model,
        os,
        re,
        time,
    )


@app.cell
def _(mo):
    mo.md(r"""
    # Build a company brain demo: sample documents and staff questions

    **Question.** Can we build a staff assistant for a company from its public website plus a few internal documents
    *we* write in its shape (an SOP, a price list, a project log), cheaply enough to do it per prospect?

    **Data.** Two fictional companies, so this public repo names no prospect: Ostrander Valve Works, a 320-person
    valve manufacturer, and Hollis Creek Engineering, an 85-person civil engineering firm. Each `site.md` stands in
    for the public-site knowledge base the support agent demo crawls from a real company.

    This notebook does the per-company build: one model call writes the three sample documents, a second drafts the
    staff questions with their answers. Its time and cost are the build cost per company. The questions were then
    checked by hand (see the README). It skips a company already built unless `REBUILD=1`, so the eval runs on the
    checked set.
    """)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## What to write for each company

    "In their shape" means the documents a staff member there would actually look things up in. For a manufacturer
    that's the order desk's procedure, the price and lead-time list with stock, and the open order log. For an
    engineering firm it's the drawing QA/QC procedure, the billing rate sheet, and the project status log. The log is
    where a manager's roll-up questions come from (the card's "manager view on sample data" variant).
    """)
    return


@app.cell
def _():
    briefs = {
        "ostrander-valve": {
            "company": "Ostrander Valve Works",
            "sop": "Order desk SOP: how inside sales enters an order, checks stock and lead time, handles expedite "
            "requests (fees, who approves), order changes after release to the shop, and RMAs. Name the roles, "
            "approval limits in dollars, and the systems by generic names (the ERP, the shop schedule).",
            "prices": "2027 distributor price and lead-time list: 25 to 30 part numbers across the product series on "
            "the website (OB-200, OB-300, OB-500, BF-100, BF-400, CK-50) with size, material, list price, "
            "distributor discount, quantity on hand at each plant (Elyria, Lufkin), and lead time in weeks when not in "
            "stock. Add the actuator adders and the expedite fee table.",
            "log": "Open order log as of 2026-12-18: 20 to 25 orders with order number, distributor or OEM customer "
            "(invented names), part numbers from the price list, quantity, promised ship date, status (in stock, in "
            "machining, waiting on castings, shipped, on hold for credit), plant, and a notes column. Include some "
            "late orders and one or two orders on hold.",
        },
        "hollis-creek": {
            "company": "Hollis Creek Engineering",
            "sop": "Drawing QA/QC review procedure: review levels by submittal (30, 60, 90 percent and final), who "
            "reviews (by role and license), checklists, how many days a review takes, how comments are logged and "
            "closed, and when a PE stamp is applied.",
            "prices": "2027 billing rate sheet: 15 to 20 staff classifications with hourly rates (principal, "
            "senior PE, project engineer, EIT, PLS, survey crew of two and of one, drone mapping, CAD designer, "
            "inspector, admin), plus reimbursables (mileage rate, per diem), markup on subconsultants, and overtime "
            "rules for field crews.",
            "log": "Project status log as of 2026-12-18: 18 to 22 active projects with project number, client "
            "(invented cities, highway districts, developers), service type from the website, project manager "
            "(invented names), contract fee, percent billed, next milestone and its due date, status (on track, at "
            "risk, late, on hold), and a notes column. Include a few at-risk or late projects.",
        },
    }
    return (briefs,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 1: write the sample documents

    One call per company with a typed output, so each document comes back as a title and Markdown body. The writer
    sees only the public site, so the samples stay consistent with it. The sample label is added by code, not by the
    model, so it can't be dropped or reworded.
    """)
    return


@app.cell
def _(Agent, BaseModel, Field, WRITER_MODEL, model):
    class SampleBody(BaseModel):
        title: str = Field(description="The document's own title, e.g. 'Order Desk SOP'.")
        markdown: str = Field(
            description="The full document in Markdown, with tables where a real one would have them."
        )

    class SampleSet(BaseModel):
        sop: SampleBody
        prices: SampleBody
        log: SampleBody

    writer = Agent(
        model(WRITER_MODEL),
        output_type=SampleSet,
        instructions=(
            "You write realistic sample internal documents for a company, in the shape its staff would use. "
            "Stay consistent with every fact on its public website. Invent specific names, numbers and dates; "
            "never leave placeholders. People and customer names must be clearly invented, never real companies. "
            "Write like the company would: terse, practical, with tables. Each document 400 to 900 words."
        ),
    )
    return (writer,)


@app.cell
def _(
    COMPANIES_DIR,
    SAMPLE_LABEL,
    briefs,
    company_slugs,
    os,
    re,
    time,
    writer,
):
    rebuild = os.environ.get("REBUILD") == "1"
    build_log = {}
    for _slug in company_slugs():
        _samples = COMPANIES_DIR / _slug / "samples"
        if (_samples / "log.md").exists() and not rebuild:
            print(f"{_slug}: samples exist, skipping (REBUILD=1 rewrites them)")
            continue
        _brief = briefs[_slug]
        _site = (COMPANIES_DIR / _slug / "site.md").read_text()
        _started = time.perf_counter()
        _result = writer.run_sync(
            f"Company: {_brief['company']}\n\nPublic website:\n{_site}\n\n"
            f"Write three documents.\nsop: {_brief['sop']}\nprices: {_brief['prices']}\nlog: {_brief['log']}"
        )
        _samples.mkdir(parents=True, exist_ok=True)
        for _doc_id in ("sop", "prices", "log"):
            _body = getattr(_result.output, _doc_id)
            _label = SAMPLE_LABEL.format(company=_brief["company"])
            # The writer often opens the body with its own H1; the title above is the one we keep.
            _text = re.sub(r"\A# .*\n", "", _body.markdown.strip()).strip()
            (_samples / f"{_doc_id}.md").write_text(f"# {_body.title}\n\n{_label}\n\n{_text}\n")
        build_log[_slug] = {
            "docs_seconds": round(time.perf_counter() - _started, 1),
            "docs_cost_usd": float(_result.usage.cost or 0),
            "docs_output_tokens": _result.usage.output_tokens,
        }
        print(
            f"{_slug}: wrote 3 samples in {build_log[_slug]['docs_seconds']}s, ${build_log[_slug]['docs_cost_usd']:.4f}"
        )
    return build_log, rebuild


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 2: draft the staff questions with known answers

    Five kinds, so the score says which kinds of work it can do:

    - **site**: a fact from the public website.
    - **lookup**: one fact from one sample document (a price, a lead time, a review step).
    - **cross_doc**: needs two documents, e.g. an order's part number in the log plus its lead time in the price list.
    - **rollup**: a manager's question over the whole log (how many late, total open value).
    - **decline**: sounds answerable but no document says; the right answer is "I don't have that".

    The drafter sees every document. Its answer key is then checked by hand against the documents before the eval
    uses it.
    """)
    return


@app.cell
def _(Agent, BaseModel, Question, WRITER_MODEL, model):
    class QuestionSet(BaseModel):
        questions: list[Question]

    drafter = Agent(
        model(WRITER_MODEL),
        output_type=QuestionSet,
        instructions=(
            "You write an eval set for a staff assistant at this company. Write exactly 24 questions with ids q01 to "
            "q24: 4 site, 8 lookup, 4 cross_doc, 4 rollup, 4 decline, in that order. Word each the way a busy "
            "employee types in team chat. The expected answer must be fully supported by the documents: for rollups, "
            "count or add from the log yourself and double-check. Decline questions must sound answerable from these "
            "documents but not be (e.g. a part number or project that isn't listed, a policy no document states). "
            "sources lists every document id the answer needs."
        ),
    )
    return (drafter,)


@app.cell
def _(
    COMPANIES_DIR,
    build_log,
    company_slugs,
    docs_block,
    drafter,
    json,
    load_docs,
    rebuild,
    time,
):
    for _slug in company_slugs():
        _path = COMPANIES_DIR / _slug / "questions.json"
        if _path.exists() and not rebuild:
            print(f"{_slug}: questions exist, skipping")
            continue
        _started = time.perf_counter()
        _result = drafter.run_sync(docs_block(load_docs(_slug)))
        _questions = _result.output.questions
        assert len(_questions) == 24, f"{_slug}: drafter returned {len(_questions)} questions"
        _path.write_text(json.dumps([q.model_dump() for q in _questions], indent=2) + "\n")
        build_log[_slug] = build_log.get(_slug, {}) | {
            "questions_seconds": round(time.perf_counter() - _started, 1),
            "questions_cost_usd": float(_result.usage.cost or 0),
        }
        print(f"{_slug}: drafted 24 questions in {build_log[_slug]['questions_seconds']}s")

    if build_log:
        _log_path = COMPANIES_DIR / "build_log.json"
        _old = json.loads(_log_path.read_text()) if _log_path.exists() else {}
        _log_path.write_text(json.dumps(_old | build_log, indent=2) + "\n")
    return


@app.cell
def _(COMPANIES_DIR, json, mo):
    _log = json.loads((COMPANIES_DIR / "build_log.json").read_text())
    _rows = [
        {
            "company": slug,
            "model seconds": round(v["docs_seconds"] + v["questions_seconds"], 1),
            "model cost (USD)": round(v["docs_cost_usd"] + v["questions_cost_usd"], 4),
        }
        for slug, v in _log.items()
    ]
    for _r in _rows:
        print(f"build {_r['company']}: {_r['model seconds']}s of model time, ${_r['model cost (USD)']}")
    mo.vstack(
        [
            mo.md("## Build cost per company (model calls only, from `companies/build_log.json`)"),
            mo.ui.table(_rows),
        ]
    )
    return


if __name__ == "__main__":
    app.run()
