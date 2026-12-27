import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")

with app.setup:
    import asyncio
    import csv
    import json
    import os
    import time
    from pathlib import Path

    import marimo as mo
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent, BinaryContent, capture_run_messages
    from pydantic_ai.messages import ModelResponse
    from pydantic_ai.models.openrouter import OpenRouterModelSettings

    from values import number, same

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("DEMO_OUTPUT_DIR", HERE / "output"))
    PAGES = OUT / "pages"


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    # 2. Reading, checking and laying out

    `1_samples.py` made 27 page images and their answer key. This notebook reads each page with one model, reads it
    again with a second model as the check, flags values for review, and lays the result out the way a prospect's
    system takes it. `3_results.py` scores it against the answer key and builds the review screen.
    """)
    return


@app.cell
def _():
    answer_key = json.loads((OUT / "answer_key.json").read_text())
    print(f"{len(answer_key)} documents")
    return (answer_key,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## What a model is asked for

    Each value comes back typed: the text **as printed**, the **value** in the form the prospect's system wants
    (an ISO date, a plain number), and the **box** on the page where it was read. The box is what links every value
    to its place on the page; the vision model gives it directly, so no OCR step is needed. We ask for it as
    `box_2d`, `[ymin, xmin, ymax, xmax]` on a 0-1000 scale, the form
    [Google documents](https://ai.google.dev/gemini-api/docs/image-understanding) Gemini as trained on. On the first
    run we asked for `[x0, y0, x1, y1]`: Gemini gave that order on some pages and its own on others, and only 100 of
    497 links landed. Pydantic AI validates every answer against these schemas and retries malformed ones.
    """)
    return


@app.cell
def _():
    class Value(BaseModel):
        printed: str = Field(description="the text exactly as printed on the page")
        value: str = Field(description="dates as YYYY-MM-DD; amounts and quantities as a plain number like -1234.5")
        box_2d: list[float] = Field(description="[ymin, xmin, ymax, xmax] normalized to 0-1000, tight around the text")

    class Line(BaseModel):
        description: Value
        quantity: Value
        unit_price: Value
        amount: Value

    class Invoice(BaseModel):
        vendor_name: Value = Field(description="the supplier who issued the invoice")
        invoice_number: Value
        invoice_date: Value
        due_date: Value | None
        po_number: Value | None = Field(description="the buyer's purchase order number")
        lines: list[Line]
        subtotal: Value
        tax: Value | None
        freight: Value | None
        total: Value = Field(description="the invoice total before any payment or credit")
        amount_due: Value = Field(description="the amount still to pay")

    class K1Row(BaseModel):
        box: str = Field(description="box number, like 1, 5a or 13")
        code: str = Field(description="the code letter printed next to the amount, or empty")
        amount: Value

    class K1(BaseModel):
        payer_name: Value = Field(description="the partnership, corporation, trust or estate")
        payer_ein: Value
        rows: list[K1Row] = Field(description="every box in the income/deductions/credits part that has a value")

    PROMPTS = {
        "invoice": "Extract this supplier invoice for an accounts payable clerk.",
        "k1": "Extract this Schedule K-1 for a tax preparer: the issuer, and every box in the part that lists income, "
        "deductions, credits and other items. Report a dash as 0 and an amount in parentheses as negative. "
        "If a box refers to an attached statement instead of an amount, report its value as STMT.",
    }
    INSTRUCTIONS = (
        "Report only what is printed on the page. Never compute or infer a value. "
        "Leave out fields that are not printed."
    )
    SCHEMAS = {"invoice": Invoice, "k1": K1}
    return PROMPTS, SCHEMAS, INSTRUCTIONS


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Two models

    **Gemini 3.8 Flash reads, Qwen 3.8 27B checks.** In our K-1 spike Gemini 3.8 Flash was the most accurate reader
    and that pair, made to agree, let no wrong value through in eleven runs. We use the same pair here. Both run
    through OpenRouter at temperature 0 with low thinking effort. Each call gets four attempts with a growing wait, and
    every attempt is paid for and counted at the cost OpenRouter reports. Answers are saved under `output/answers/`,
    so re-running reuses them; delete that folder to call the models again.
    """)
    return


@app.cell
def _(INSTRUCTIONS):
    MODELS = {"reader": "google/gemini-3.8-flash", "checker": "qwen/qwen3.8-27b"}
    ATTEMPTS = 4
    slots = asyncio.Semaphore(6)

    async def ask(role: str, doc: str, kind: str, schema: type[BaseModel], prompt: str) -> dict:
        """One model's typed answer for one page, with its cost and time. Saved, and reused on a re-run."""
        saved = OUT / "answers" / role / f"{doc}.json"
        if saved.exists():
            return json.loads(saved.read_text())
        settings = OpenRouterModelSettings(
            temperature=0, max_tokens=8000, thinking="low", openrouter_usage={"include": True}
        )
        agent = Agent(
            f"openrouter:{MODELS[role]}", output_type=schema, instructions=INSTRUCTIONS, retries=2,
            model_settings=settings,
        )  # fmt: skip
        image = BinaryContent((PAGES / f"{doc}.png").read_bytes(), media_type="image/png")
        spent = {"usd": 0.0, "seconds": 0.0, "failed_attempts": 0, "responses_without_cost": 0}
        async with slots:
            for attempt in range(ATTEMPTS):
                t0, error, output = time.time(), None, None
                with capture_run_messages() as messages:
                    try:
                        output = (await agent.run([prompt, image])).output
                    except Exception as e:  # rate limits, network errors, malformed output after retries
                        error = e
                for m in messages:
                    if isinstance(m, ModelResponse):
                        cost = (m.provider_details or {}).get("cost")
                        spent["usd"] += float(cost or 0)
                        spent["responses_without_cost"] += cost is None
                spent["seconds"] += time.time() - t0
                if output is not None:
                    result = {"output": output.model_dump(), "spent": spent}
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    saved.write_text(json.dumps(result, indent=1))
                    return result
                spent["failed_attempts"] += 1
                print(f"  {role} {doc}: attempt {attempt + 1} failed: {type(error).__name__}: {str(error)[:150]}")
                await asyncio.sleep(10 * (attempt + 1))
        return {"output": None, "spent": spent}

    return MODELS, ask


@app.cell
async def _(MODELS, PROMPTS, SCHEMAS, answer_key, ask):
    async def both(doc: str) -> tuple[str, dict, dict]:
        kind = answer_key[doc]["kind"]
        args = (doc, kind, SCHEMAS[kind], PROMPTS[kind])
        reader, checker = await asyncio.gather(ask("reader", *args), ask("checker", *args))
        return doc, reader, checker

    answers = {d: (r, c) for d, r, c in await asyncio.gather(*(both(d) for d in answer_key))}
    _failed = [
        (d, role) for d, pair in answers.items() for role, a in zip(MODELS, pair, strict=True) if a["output"] is None
    ]
    print(f"Read {len(answers)} documents with both models; failed after every attempt: {_failed or 'none'}")
    return (answers,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## One flat record per document

    Both answers become a flat record keyed the way the answer key is: `invoice_number`, `line 2 amount`,
    `box 13 G`. Code letters lose any `*` footnote mark so `20 AH*` and `20 AH` match. Line breaks inside a value
    become spaces: on the first run Gemini wrote a wrapped description's break as a literal `\n`, which would have
    gone into the import file. How two values are compared (`same` in `values.py`) is shared with the scoring in
    `3_results.py`: numbers to the cent, text ignoring case, spacing and punctuation.
    """)
    return


@app.cell
def _():
    def flatten(kind: str, output: dict | None) -> dict[str, dict]:
        if output is None:
            return {}
        if kind == "k1":
            flat = {"payer_name": output["payer_name"], "payer_ein": output["payer_ein"]}
            for row in output["rows"]:
                name = f"box {row['box']} {row['code']}".replace("*", "")
                flat[" ".join(name.split())] = row["amount"]
        else:
            flat = {k: v for k, v in output.items() if k != "lines" and v is not None}
            for i, line in enumerate(output["lines"], 1):
                flat |= {f"line {i} {k}": v for k, v in line.items()}
        for v in flat.values():
            v["value"] = " ".join(v["value"].replace("\\n", " ").split())  # Gemini wrote line breaks as a literal \n
            y0, x0, y1, x1 = v.pop("box_2d") if len(v["box_2d"]) == 4 else (0, 0, 0, 0)
            v["box"] = [x0, y0, x1, y1]
        return flat

    return (flatten,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## When a value is flagged

    A value goes to a person when:

    1. **the two models disagree** on it, or only one of them reported it;
    2. **the invoice doesn't add up**: a line's quantity × unit price isn't its amount, the lines don't sum to the
       subtotal, or subtotal + tax + freight isn't the total (the values involved are flagged);
    3. **a K-1 box points to a statement** (`STMT`), since the amount is on another page.

    The record keeps the first model's value. Nothing here uses a model's own confidence: in the K-1 spike Gemini's
    confidence never flagged a value it got wrong.

    **Four ways to run it, from the same answers.** The headline pipeline is Gemini reading and Qwen checking. To
    see what the check is worth, the same saved answers are also scored with the roles swapped, and with each model
    alone under only rules 2 and 3. None of this calls a model again.
    """)
    return


@app.cell
def _(answer_key, answers, flatten):
    def arithmetic_flags(rec: dict[str, dict]) -> dict[str, str]:
        val = {k: number(v["value"]) for k, v in rec.items()}
        flags: dict[str, str] = {}
        n = 1
        while f"line {n} amount" in rec and n < 100:
            q, p, a = (val.get(f"line {n} {k}") for k in ("quantity", "unit_price", "amount"))
            if q is None or p is None or a is None or abs(q * p - a) > 0.011:
                flags[f"line {n} amount"] = "quantity × unit price isn't the amount"
            n += 1
        lines = [val.get(f"line {i} amount") or 0.0 for i in range(1, n)]
        subtotal = val.get("subtotal")
        if subtotal is None or abs(sum(lines) - subtotal) > 0.011:
            flags["subtotal"] = "the lines don't add up to the subtotal"
        parts, total = [val.get(k) or 0.0 for k in ("subtotal", "tax", "freight")], val.get("total")
        if total is None or abs(sum(parts) - total) > 0.011:
            flags["total"] = "subtotal + tax + freight isn't the total"
        return flags

    def review(kind: str, a: dict[str, dict], b: dict[str, dict] | None) -> dict[str, list[str]]:
        """The flags on reader a's values: the rules, and, when there is a checker b, every disagreement with it."""
        flags: dict[str, list[str]] = {}
        for name in a.keys() | (b or {}).keys():
            if b is not None and name not in b:
                flags.setdefault(name, []).append("the second model didn't find this value")
            elif b is not None and name not in a:
                flags.setdefault(name, []).append(f"only the second model read a value here: {b[name]['value']}")
            elif b is not None and not same(a[name]["value"], b[name]["value"]):
                flags.setdefault(name, []).append(f"the second model read {b[name]['value']}")
            if name in a and a[name]["value"].upper() == "STMT":
                flags.setdefault(name, []).append("the amount is on an attached statement")
        if kind == "invoice" and a:
            for name, why in arithmetic_flags(a).items():
                flags.setdefault(name, []).append(why)
        return flags

    PIPELINES = {  # name: (which answer is the record, which one checks it)
        "Gemini reads, Qwen checks": (0, 1),
        "Qwen reads, Gemini checks": (1, 0),
        "Gemini alone, rules only": (0, None),
        "Qwen alone, rules only": (1, None),
    }
    records: dict[str, dict[str, dict]] = {p: {} for p in PIPELINES}
    for _doc, _pair in answers.items():
        _kind = answer_key[_doc]["kind"]
        _flat = [flatten(_kind, a["output"]) for a in _pair]
        for _p, (_r, _c) in PIPELINES.items():
            _checker = None if _c is None else _flat[_c]
            _flags = review(_kind, _flat[_r], _checker)
            records[_p][_doc] = {"kind": _kind, "values": _flat[_r], "checker": _checker, "flags": _flags}
    for _p, _recs in records.items():
        _n, _f = sum(len(r["values"]) for r in _recs.values()), sum(len(r["flags"]) for r in _recs.values())
        print(f"{_p}: {_n} values, {_f} flagged")
    return (records,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Laid out the way the prospect's system takes it

    A buyer cares less about a JSON blob than about the file their system imports. Each layout is a short mapping in
    `layouts.json`: which column comes from which field, and whether there's one row per document, per invoice line
    or per K-1 box. A new prospect is a new entry in that file, not new code. The two here are generic: an
    accounts-payable bill import with one row per line (the shape most AP and ERP imports take), and a K-1 import with
    one row per box and code. Every row carries a *Needs review* column naming its flagged fields.
    """)
    return


@app.cell
def _(answers, records):
    HEADLINE = "Gemini reads, Qwen checks"
    LAYOUTS = json.loads((HERE / "layouts.json").read_text())

    def rows_for(layout: dict, doc: str, rec: dict) -> list[dict[str, str]]:
        values, flags = rec["values"], rec["flags"]
        if layout["one_row_per"] == "line":
            units = sorted({k.split()[1] for k in values if k.startswith("line ")}, key=int) or ["1"]
            prefix = [f"line {u} " for u in units]
        else:
            prefix = [k + " " for k in values if k.startswith("box ")]
        out = []
        for p in prefix:
            row = {}
            for column, source in layout["columns"].items():
                field = source.replace("line.", p) if source.startswith("line.") else source
                if source == "$box":
                    row[column] = p.split()[1]
                elif source == "$code":
                    row[column] = " ".join(p.split()[2:])
                elif source == "$amount":
                    row[column] = values[p.strip()]["value"]
                elif source == "$document":
                    row[column] = doc
                elif source == "$review":
                    mine = [k for k in flags if k.startswith(p) or not k.startswith(("line ", "box "))]
                    row[column] = "; ".join(mine)
                else:
                    row[column] = values.get(field, {}).get("value", "")
            out.append(row)
        return out

    (OUT / "import").mkdir(parents=True, exist_ok=True)
    for _layout_name, _layout in LAYOUTS.items():
        _docs = [(d, rec) for d, rec in records[HEADLINE].items() if rec["kind"] == _layout["kind"]]
        _rows = [r for d, rec in _docs for r in rows_for(_layout, d, rec)]
        with (OUT / "import" / f"{_layout_name}.csv").open("w", newline="") as _f:
            _w = csv.DictWriter(_f, fieldnames=list(_layout["columns"]))
            _w.writeheader()
            _w.writerows(_rows)
        print(f"output/import/{_layout_name}.csv: {len(_rows)} rows")
    (OUT / "extracted.json").write_text(json.dumps(records, indent=1))
    (OUT / "spent.json").write_text(json.dumps({d: [a["spent"] for a in pair] for d, pair in answers.items()}))
    return


if __name__ == "__main__":
    app.run()
