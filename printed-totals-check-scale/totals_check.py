import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _():
    import marimo as mo

    mo.md(r"""
    # Does the printed-totals check hold up on a larger sample of scanned tables?

    Issue [#330](https://github.com/fulton-ring/agent-content-demos/issues/330). The `scanned-table-cell-placement`
    spike (#328) added up each extracted column and compared it with the total printed on the page. That flagged all
    33 of its 42 column checks that held a wrong value, with no false alarms. But only 2 of its 13 tables print a
    total, so the 33/33 rests on 7 columns.

    Here we draw a fresh sample of scanned NRC tables that **do** print totals, key them, read each one two ways with
    the same model, and ask:

    1. How many of the checks that hold an extraction error does the totals check catch, by kind of error?
    2. How often does it raise a false alarm on a correct read?
    3. Which errors leave the sum unchanged, so no totals check could catch them?
    4. How often is the printed total itself misread, and how often doesn't the page add up even when read perfectly?
    """)
    return (mo,)


@app.cell
def _():
    import asyncio
    import hashlib
    import io
    import json
    import os
    import random
    import re
    import time
    import urllib.request
    from collections import Counter
    from decimal import ROUND_HALF_UP, Decimal
    from pathlib import Path

    import pandas as pd
    import pypdfium2 as pdfium
    import pytesseract
    from pydantic import BaseModel
    from pydantic_ai import Agent, BinaryContent
    from pydantic_ai.messages import ModelResponse
    from pydantic_ai.models.openrouter import OpenRouterModelSettings
    from rapidfuzz import fuzz
    from scipy.stats import binomtest

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("TOTALS_CHECK_OUTPUT_DIR", HERE / "output"))  # downloads and OCR, not committed
    RESULTS = Path(os.environ.get("TOTALS_CHECK_RESULTS_DIR", HERE / "results"))
    ANSWERS = HERE / "answers"  # model answers, committed so a rerun costs nothing
    KEY = json.loads((HERE / "totals_key.json").read_text())
    return (
        ANSWERS,
        Agent,
        Path,
        BaseModel,
        BinaryContent,
        Counter,
        Decimal,
        KEY,
        ModelResponse,
        OUT,
        OpenRouterModelSettings,
        RESULTS,
        ROUND_HALF_UP,
        asyncio,
        binomtest,
        fuzz,
        hashlib,
        io,
        json,
        os,
        pd,
        pdfium,
        pytesseract,
        random,
        re,
        time,
        urllib,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The sample

    The pool is every NRC-sponsored report with full text that OSTI lists for 1975-1989 with "NUREG" in its report
    number, less the 10 reports #328 used: 78 reports, put in `random.Random(330)` order. In each, a **candidate
    page** has a text-layer line starting with "total" followed by numbers. We looked at candidate pages in that
    order and kept a table if the page is a scan, the table prints a total that is the sum of printed parts on the
    same page, and it has at most 400 cells, up to 3 tables per report. `totals_key.json` lists every page we looked
    at and why each was kept or passed over: most were prose, totals that aren't sums (a root-sum-square, a
    cumulative count), tables continued from an earlier page, or 700-cell computer printouts. Two TMI reports were
    retypeset text, not scans.

    Drawing the sample again downloads all 78 reports (1.3 GB), so it runs only with `REDRAW_SAMPLE=1`. A normal run
    downloads the 10 reports that hold the kept tables and checks their hashes.
    """)
    return


@app.cell
def _(KEY, OUT, Path, hashlib, json, os, random, urllib):
    def pool_order() -> list[str]:
        """The 78 reports in draw order, as the key was drawn."""
        records = []
        for start, end in (("1975", "1979"), ("1980", "1984"), ("1985", "1989")):
            url = (
                "https://www.osti.gov/api/v1/records?sponsor_org=Nuclear%20Regulatory%20Commission&has_fulltext=true"
                f"&publication_date_start=01/01/{start}&publication_date_end=12/31/{end}&rows=100"
            )
            request = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=120) as response:
                batch = json.load(response)
            assert len(batch) < 100, "a period has 100+ records; the draw needs paging"
            records += [r for r in batch if "NUREG" in (r.get("report_number") or "")]
        used_in_328 = {"6623512", "5507271", "1083948", "10125120", "5239714", "5063304", "5777799", "6613275"}
        used_in_328 |= {"1083928", "5533698"}
        pool = sorted({r["osti_id"] for r in records} - used_in_328, key=int)
        return random.Random(330).sample(pool, len(pool))

    def report_pdf(osti: str, sha256: str | None) -> Path:
        """Download a report once from OSTI; fail loudly if it isn't the file the key was made from."""
        path = OUT / "nrc" / f"{osti}.pdf"
        if path.exists() and (sha256 is None or hashlib.sha256(path.read_bytes()).hexdigest() == sha256):
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(f"https://www.osti.gov/servlets/purl/{osti}", timeout=120) as response:
                    data = response.read()
                break
            except OSError as e:
                if attempt == 2:
                    raise RuntimeError(f"couldn't download OSTI {osti}: {e}") from e
        if sha256 is not None and (got := hashlib.sha256(data).hexdigest()) != sha256:
            raise RuntimeError(f"OSTI {osti} has changed since the sample was drawn (sha256 {got})")
        path.write_bytes(data)
        return path

    ORDER = pool_order() if os.environ.get("REDRAW_SAMPLE") == "1" else None
    if ORDER is not None:
        _looked = [r["osti"] for r in KEY["selection"]["looked_at"]]
        _ranks = [ORDER.index(o) for o in _looked]
        print(f"{len(ORDER)} reports in the pool; the reports looked at are in draw order: {_ranks == sorted(_ranks)}")
    PDFS = {osti: report_pdf(osti, meta["sha256"]) for osti, meta in KEY["reports"].items()}
    print(f"{len(PDFS)} reports downloaded and hash-checked")
    return (PDFS,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The answer key

    `totals_key.json` holds each table's rows as printed and its **checks**: a set of cells and the printed total they
    should add up to. A check is a column total, or a row total where the table prints one (a "Total" column, a PWR
    subtotal). A cell holding `*`, `-` or `NS` holds a place but isn't a part. Claude Sonnet 5.5, which isn't tested
    here, drafted each table from the page image; the worker then compared every part and total with the image, and
    no cell needed correcting. Most checks add up on the page, which they wouldn't if a draft digit were wrong. One
    check is set aside because a digit in one of its parts is broken on the scan and reads as either 3 or 9.

    The first number to know: **does the page itself add up?** A check passes if the parts, added up and rounded to
    the total's last printed digit, equal the total. That's #328's rule; it lets `0.0083 + 0.035 + 0.0059 = 0.0492`
    pass against a printed `0.049`.
    """)
    return


@app.cell
def _(Decimal, ROUND_HALF_UP, re):
    SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺−–—×", "0123456789-+---x")
    PLACEHOLDER = re.compile(r"[-_.*]*|ns|n/?a|\(?[-_]\)?\(?a\)?")

    def value(cell: object) -> Decimal | None:
        """A printed number as a value: 10,800 → 10800, 2.7 x 10^-5 and 2.7E-5 → 0.000027, 48a → 48.

        On the computer printout the decimal point is too faint to see, so a cell printed `0 04` is read as 0.04.
        Anything else (blank, a placeholder, '<0.1', words) is not a value.
        """
        if not isinstance(cell, str):  # None, or NaN once pandas has held it
            return None
        text = cell.translate(SUPERSCRIPT).strip().replace("$", "")
        text = re.sub(r"\s*\^?\(?[a-z]\)?$", "", text) if re.match(r"\d", text) else text
        if m := re.fullmatch(r"(\d[\d,]*\.?\d*)", text):
            return Decimal(m.group(1).replace(",", ""))
        if m := re.fullmatch(r"(\d+\.?\d*)\s*[xX*]\s*10\s*(?:\^|\*\*)?\s*\(?([-+]?\d+)\)?", text):
            return Decimal(m.group(1)) * Decimal(10) ** int(m.group(2))
        if m := re.fullmatch(r"(\d+\.?\d*)[Ee]([-+]?\d+)", text):
            return Decimal(m.group(1)) * Decimal(10) ** int(m.group(2))
        if m := re.fullmatch(r"(\d+) (\d\d)", text):
            return Decimal(f"{m.group(1)}.{m.group(2)}")
        return None

    def quantum(cell: str) -> Decimal:
        """The place of a printed total's last digit: 9.40 → 0.01, 21,500 → 1, 2.25 x 10^4 → 100, 1.9E+2 → 10."""
        text = cell.translate(SUPERSCRIPT).strip()
        if m := re.match(r"(\d+)(?:\.(\d+))?\s*(?:[xX*]\s*10\s*(?:\^|\*\*)?\s*\(?|[Ee])([-+]?\d+)", text):
            return Decimal(10) ** (int(m.group(3)) - len(m.group(2) or ""))
        decimals = re.search(r"\.(\d+)", text) or re.search(r"\d (\d\d)$", text)
        return Decimal(10) ** -len(decimals.group(1)) if decimals else Decimal(1)

    def adds_up(parts: list[Decimal], total_cell: str) -> bool:
        total = value(total_cell)
        assert total is not None, f"total {total_cell!r} isn't a number"
        q = quantum(total_cell)
        return (sum(parts, Decimal(0)) / q).quantize(Decimal(1), ROUND_HALF_UP) * q == total

    return PLACEHOLDER, adds_up, value


@app.cell
def _(KEY, PDFS, adds_up, pd, pdfium, pytesseract, value):
    def cell_at(rows: list[dict], row: int, k: int) -> str:
        cells = rows[row]["cells"]
        return cells[-k] if len(cells) >= k else ""

    def ocr(osti: str, page: int) -> tuple[str, float]:
        """Tesseract 5 at 300 dpi, default settings: the page's text and mean word confidence (0-100)."""
        image = pdfium.PdfDocument(PDFS[osti])[page - 1].render(scale=300 / 72).to_pil()
        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
        confidences = [float(c) for w, c in zip(data["text"], data["conf"], strict=True) if w.strip() and float(c) >= 0]
        return pytesseract.image_to_string(image), sum(confidences) / max(len(confidences), 1)

    OCR = {(t["osti"], t["page"]): ocr(t["osti"], t["page"]) for t in KEY["tables"]}
    _rows = []
    for _t in KEY["tables"]:
        _consistent = [
            adds_up([value(cell_at(_t["rows"], r, k)) for r, k in c["parts"]], cell_at(_t["rows"], *c["total"]))
            for c in _t["checks"]
        ]
        _rows.append(
            {
                "report": _t["report"],
                "page": _t["page"],
                "table": _t["table"],
                "scan confidence": round(OCR[(_t["osti"], _t["page"])][1]),
                "checks": len(_t["checks"]),
                "parts": sum(len(c["parts"]) for c in _t["checks"]),
                "total off on page": _consistent.count(False),
            }
        )
    tables = pd.DataFrame(_rows)
    print(tables.to_string(index=False))
    _off = tables["total off on page"]
    print(f"\n{len(tables)} tables, {tables.checks.sum()} checks; the printed total is off on {_off.sum()}")
    return OCR, cell_at, tables


@app.cell(hide_code=True)
def _(mo, tables):
    _off = tables.loc[:, "total off on page"]
    mo.md(rf"""
    **{_off.sum()} of {tables.checks.sum()} printed totals don't equal the sum of their printed parts**, in
    {(_off > 0).sum()} of {len(tables)} tables, even after rounding to the total's last digit. In NUREG/CR-0129's
    Table I.4-1, five of the nine totals miss what their rows add up to, by 1-8%. Others are plain arithmetic
    errors on the page: NUREG/CP-0070's Turbine Hall row is `1.0 + 0.6 + 2.2 = 3`, and its Direct column adds to 33.4
    against a printed 34.4. NUREG/CR-2410 prints 79,591 fuel rods for parts that add to 79,691. NUREG/CR-4315 prints
    734,334.7007 curies for 734,339.0378 + 5.7619. Table 11.3-3's man-hours add to 20,251 against a printed 21,500.
    On these checks a perfect read still fails, so they're reported separately below.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Two ways to read the table

    One model, Claude Haiku 5.5, reads each table two ways, so only the input changes:

    - **Page image:** the page at 200 dpi.
    - **Tesseract text:** Tesseract's text of the page at 300 dpi. This is the route on which #328 found its errors.

    Both get the same instructions and return a typed table: rows, each with a label and its cells left to right,
    `''` for a blank. We name the table so the model picks the right one on a busy page, and nothing else about it.
    Settings follow the earlier spikes: temperature 0, low thinking. Answers are saved in `answers/`, so a rerun calls
    no model; delete a file and set `OPENROUTER_API_KEY` to call it again.
    """)
    return


@app.cell
async def _(
    ANSWERS,
    Agent,
    BaseModel,
    BinaryContent,
    KEY,
    ModelResponse,
    OCR,
    OpenRouterModelSettings,
    PDFS,
    asyncio,
    io,
    json,
    pdfium,
    time,
):
    class Row(BaseModel):
        label: str
        cells: list[str]

    class Table(BaseModel):
        rows: list[Row]

    MODEL = "openrouter:anthropic/claude-haiku-5.5"
    SETTINGS = OpenRouterModelSettings(
        temperature=0, max_tokens=16000, thinking="low", openrouter_usage={"include": True}
    )
    INSTRUCTIONS = (
        "You transcribe tables from scanned report pages. Report only what is printed. "
        "Never compute, infer or fill in a value."
    )
    ASK = (
        "Transcribe {name} {source} as a table: one row per printed row, including total rows. `label` is the row's "
        "stub text and `cells` are its printed values left to right, one per column, '' for an empty cell. Copy each "
        "value exactly as printed."
    )
    PIPELINES = ("Page image", "Tesseract text")

    def page_png(osti: str, page: int) -> bytes:
        image = pdfium.PdfDocument(PDFS[osti])[page - 1].render(scale=200 / 72).to_pil().convert("RGB")
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()

    def parts_for(table: dict, pipeline: str) -> list:
        name = table["table"] if table["table"].startswith("Table") else f"the table '{table['title']}'"
        if pipeline == "Page image":
            png = page_png(table["osti"], table["page"])
            return [ASK.format(name=name, source="on this page"), BinaryContent(png, media_type="image/png")]
        text = OCR[(table["osti"], table["page"])][0]
        source = "from this OCR text of a scanned page, fixing OCR errors only where the right text is clear"
        return [ASK.format(name=name, source=source), text]

    async def read(table: dict, pipeline: str, slots: asyncio.Semaphore) -> dict:
        """One typed model call, or the answer an earlier run saved. Four attempts, then the error is the answer."""
        saved = ANSWERS / pipeline.lower().replace(" ", "-") / f"{table['osti']}-p{table['page']}.json"
        if saved.exists():
            return json.loads(saved.read_text())
        agent = Agent(MODEL, output_type=Table, instructions=INSTRUCTIONS, retries=2)
        answer = {"rows": None, "usd": 0.0, "seconds": 0.0, "error": ""}
        async with slots:
            for attempt in range(4):
                t0 = time.time()
                try:
                    result = await agent.run(parts_for(table, pipeline), model_settings=SETTINGS)
                except Exception as e:  # rate limits, network errors, output that failed the schema after retries
                    answer["seconds"] += time.time() - t0
                    answer["error"] = f"{type(e).__name__}: {e!s:.200}"
                    await asyncio.sleep(10 * (attempt + 1))
                    continue
                answer["seconds"] += time.time() - t0
                answer["usd"] += sum(
                    float((m.provider_details or {}).get("cost") or 0)
                    for m in result.new_messages()
                    if isinstance(m, ModelResponse)
                )
                answer["rows"] = [r.model_dump() for r in result.output.rows]
                answer["error"] = ""
                break
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(answer, indent=1))
        return answer

    _slots = asyncio.Semaphore(6)
    _jobs = [(t, p) for t in KEY["tables"] for p in PIPELINES]
    _answers = await asyncio.gather(*[read(t, p, _slots) for t, p in _jobs])
    reads = {(t["osti"], t["page"], p): a for (t, p), a in zip(_jobs, _answers, strict=True)}
    for _p in PIPELINES:
        _mine = [a for (_o, _pg, p), a in reads.items() if p == _p]
        print(
            f"{_p}: {len(_mine)} reads, {sum(a['rows'] is None for a in _mine)} failed, "
            f"${sum(a['usd'] for a in _mine):.3f}, {sum(a['seconds'] for a in _mine) / len(_mine):.1f} s a table"
        )
    return PIPELINES, reads


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Scoring each cell

    **Rows.** Rows holding no number (section headings) are set aside. A model row is matched to a key row by order
    when the model returns as many rows with numbers as the key has, and
    otherwise by label: walking down the key, each row takes the closest label among the next few model rows
    (`rapidfuzz` token-set ratio of 70 or more).

    **Cells.** Totals sit at the right of a table, so a check's cells are counted from the right end of the row,
    where a model's choices about the stub (a room number, a "5, 10 of floor" note) can't shift them. As in #328, a
    part or total read wrong is a **wrong cell** if its value is printed elsewhere in the table, a **wrong digit**
    if not, and **missing** if the model gave nothing there.
    """)
    return


@app.cell
def _(KEY, PIPELINES, PLACEHOLDER, cell_at, fuzz, pd, reads, value):
    def row_text(row: dict) -> str:
        return " ".join([row["label"]] + [c for c in row["cells"] if value(c) is None]).lower()

    def align(key_rows: list[dict], model_rows: list[dict]) -> dict[int, int]:
        """Key row index → model row index, over rows that hold at least one number (headings are skipped)."""
        keyed = [i for i, r in enumerate(key_rows) if any(value(c) is not None for c in r["cells"])]
        read = [j for j, r in enumerate(model_rows) if any(value(c) is not None for c in r["cells"])]
        if len(read) == len(keyed):
            return dict(zip(keyed, read, strict=True))
        matched, next_free = {}, 0
        for i in keyed:
            window = read[next_free : next_free + 4]
            scores = [(fuzz.token_set_ratio(row_text(key_rows[i]), row_text(model_rows[j])), j) for j in window]
            if scores and max(scores)[0] >= 70:
                matched[i] = max(scores)[1]
                next_free = read.index(matched[i]) + 1
        return matched

    def outcome(read_cell: str | None, key_cell: str, printed: set) -> str:
        got = value(read_cell)
        if got is None:
            return "missing"
        if got == value(key_cell):
            return "right"
        return "wrong cell" if got in printed else "wrong digit"

    _cells = []
    for _t in KEY["tables"]:
        _printed = {value(c) for r in _t["rows"] for c in r["cells"]} - {None}
        for _p in PIPELINES:
            _model = reads[(_t["osti"], _t["page"], _p)]["rows"] or []
            _where = align(_t["rows"], _model)
            for _n, _check in enumerate(_t["checks"]):
                for _role, (_r, _k) in [("part", rc) for rc in _check["parts"]] + [("total", _check["total"])]:
                    _got = cell_at(_model, _where[_r], _k) if _r in _where else None
                    _cells.append(
                        {
                            "pipeline": _p,
                            "table": f"{_t['osti']}-p{_t['page']}",
                            "check": _n,
                            "role": _role,
                            "key": cell_at(_t["rows"], _r, _k),
                            "read": _got,
                            "placeholder read": _got is not None and bool(PLACEHOLDER.fullmatch(_got.strip().lower())),
                            "outcome": outcome(_got, cell_at(_t["rows"], _r, _k), _printed),
                        }
                    )
    cells = pd.DataFrame(_cells)
    print(cells.groupby(["pipeline", "role"]).outcome.value_counts().unstack(fill_value=0).to_string())
    return (cells,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The totals check

    For each check, add up what the model read for the parts and compare it with what the model read for the total,
    with no answer key: that's what a reviewer could do. A blank or placeholder counts as 0, as a reviewer adding
    up the column would count it. The check **flags** the read if the sum, rounded to the total's last printed digit,
    isn't the total, or if the model gave no total.

    A check **holds an error** if any of its parts or its total was read wrong. Checks on totals that don't add up
    on the page are kept apart: there a flag says nothing about the read.
    """)
    return


@app.cell
def _(Counter, Decimal, KEY, adds_up, cell_at, cells, pd, value):
    def flagged(parts: list[str | None], total: str | None) -> bool:
        if value(total) is None:
            return True
        return not adds_up([value(p) or Decimal(0) for p in parts], total)

    def why_unchanged(group: pd.DataFrame) -> str:
        """For an error the check missed: how the sum stayed right."""
        parts = group[group.role == "part"]
        key_parts = sorted(value(k) for k in parts.key)
        read_parts = sorted(value(r) or Decimal(0) for r in parts.read)
        total_wrong = bool((group[group.role == "total"].outcome != "right").any())
        if (parts.outcome == "right").all():
            return "total misread, but within its last printed digit"
        if read_parts == key_parts:
            return "values swapped within the check"
        if total_wrong:
            return "total misread to match a wrong sum"
        if sum(read_parts, Decimal(0)) == sum(key_parts, Decimal(0)):
            return "errors that offset"
        return "error smaller than the total's last digit"

    _source_ok = {
        (f"{t['osti']}-p{t['page']}", n): adds_up(
            [value(cell_at(t["rows"], r, k)) for r, k in c["parts"]], cell_at(t["rows"], *c["total"])
        )
        for t in KEY["tables"]
        for n, c in enumerate(t["checks"])
    }
    _rows = []
    for (_p, _table, _n), _g in cells.groupby(["pipeline", "table", "check"], sort=False):
        _errors = Counter(_g[_g.outcome != "right"].outcome)
        _bad = _g.outcome != "right"
        _rows.append(
            {
                "pipeline": _p,
                "table": _table,
                "check": _n,
                "page adds up": _source_ok[(_table, _n)],
                "has error": bool(_bad.any()),
                "flagged": flagged(list(_g[_g.role == "part"].read), _g[_g.role == "total"].read.iloc[0]),
                "total misread": bool((_g.role.eq("total") & _bad).any()),
                "wrong cell": _errors["wrong cell"],
                "wrong digit": _errors["wrong digit"],
                "missing": _errors["missing"],
                "why missed": "",
                "_group": _g,
            }
        )
    checks = pd.DataFrame(_rows)
    _missed = checks["page adds up"] & checks["has error"] & ~checks.flagged
    checks.loc[_missed, "why missed"] = [why_unchanged(g) for g in checks.loc[_missed, "_group"]]
    checks = checks.drop(columns="_group")
    print(checks.groupby(["pipeline", "page adds up", "has error"]).flagged.agg(["sum", "count"]).to_string())
    return (checks,)


@app.cell
def _(PIPELINES, binomtest, checks, pd):
    def rate(k: int, n: int) -> str:
        if n == 0:
            return "n/a"
        low, high = binomtest(k, n).proportion_ci(method="wilson")
        return f"{k}/{n} = {k / n:.0%} ({low:.0%}-{high:.0%})"

    def by_table(frame: pd.DataFrame) -> str:
        """Tables in which every one of these checks was flagged, of the tables that have any."""
        per_table = frame.groupby("table").flagged.all()
        return f"{int(per_table.sum())} of {len(per_table)}"

    _ok = checks[checks["page adds up"]]
    _summary = []
    for _p in [*PIPELINES, "Both"]:
        _mine = _ok if _p == "Both" else _ok[_ok.pipeline == _p]
        _err, _clean = _mine[_mine["has error"]], _mine[~_mine["has error"]]
        _row = {"pipeline": _p, "checks": len(_mine)}
        _row["caught: any error"] = rate(int(_err.flagged.sum()), len(_err))
        for _kind in ["wrong cell", "wrong digit", "missing"]:
            _with = _err[_err[_kind] > 0]
            _row[f"caught: has {_kind}"] = rate(int(_with.flagged.sum()), len(_with))
        _row["tables with every error caught"] = by_table(_err)
        _row["false alarms"] = rate(int(_clean.flagged.sum()), len(_clean))
        _row["total misread"] = rate(int(_mine["total misread"].sum()), len(_mine))
        _summary.append(_row)
    summary = pd.DataFrame(_summary).set_index("pipeline").T
    print(summary.to_string())
    _bad_page = checks[~checks["page adds up"]]
    print(
        f"\nWhere the page's own total is off, the check flagged {int(_bad_page.flagged.sum())} of {len(_bad_page)} "
        f"reads; {int((_bad_page.flagged & ~_bad_page['has error']).sum())} of those were perfect reads."
    )
    missed = checks[checks["why missed"] != ""]
    print("\nErrors the check missed:")
    print(missed.groupby(["pipeline", "why missed"]).size().to_string() if len(missed) else "none")
    return missed, summary


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The errors the check missed, cell by cell
    """)
    return


@app.cell
def _(cells, missed):
    for _, _m in missed.iterrows():
        _g = cells[(cells.pipeline == _m.pipeline) & (cells.table == _m.table) & (cells.check == _m.check)]
        print(f"{_m.pipeline}, {_m.table}, check {_m.check}: {_m['why missed']}")
        print(_g[_g.outcome != "right"][["role", "key", "read", "outcome"]].to_string(index=False), "\n")
    return


@app.cell
def _(RESULTS, cells, checks, json, reads, summary, tables):
    RESULTS.mkdir(parents=True, exist_ok=True)
    tables.to_csv(RESULTS / "tables.csv", index=False)
    cells.to_csv(RESULTS / "cells.csv", index=False)
    checks.to_csv(RESULTS / "checks.csv", index=False)
    (RESULTS / "summary.md").write_text(summary.to_markdown() + "\n")
    _cost = {"usd": round(sum(a["usd"] for a in reads.values()), 4), "reads": len(reads)}
    (RESULTS / "cost.json").write_text(json.dumps(_cost) + "\n")
    print(f"wrote {RESULTS}; model reads cost ${_cost['usd']:.3f}")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## What didn't work, and what this doesn't show

    - **Naming the table.** Asked for "Table 1", both reads of NUREG/CR-4315's three-part Table 1 returned only its
      first part. We named it "Table 1 (all three of its parts)" and read it again; the first answers aren't kept.
    - **Matching rows by label alone.** A first matcher counted section headings as rows, so a model that left a
      heading out had every later row shifted by one. That made seven "missed" errors that were really our
      alignment. Rows with no number are now set aside before matching.
    - **One illegible digit.** A part of Table 11.3-3's dose column reads as 1.3 or 1.9; the check that uses it is
      set aside rather than settled from the printed total.
    - **The image pipeline made too few errors to test the check.** Every error here is from the Tesseract route,
      so the catch rate says what the check does on OCR-text errors, not on image-read errors.
    - **Checks aren't independent.** The intervals treat each check as one trial, but the errors cluster in a few
      tables; "tables with every error caught" gives the count at table level.
    - **An AI-made key.** The key was drafted by one model and checked by eye by an AI worker, not by a person.
    - **One run per pipeline, one model.** A rerun or another model would make different errors.
    """)
    return


if __name__ == "__main__":
    app.run()
