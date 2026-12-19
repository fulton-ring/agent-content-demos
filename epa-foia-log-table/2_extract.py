import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import hashlib
    import os
    import re
    import time
    from datetime import date, datetime
    from pathlib import Path

    import marimo as mo
    import polars as pl
    import pymupdf

    return Path, date, datetime, hashlib, mo, os, pl, pymupdf, re, time


@app.cell
def _(mo):
    mo.md(r"""
    # 2. Can three sample years become one clean table?

    Notebook 1 showed every log is a born-digital PDF (Excel or a report generator printed it), so no OCR is
    needed. The question here is whether the **table** comes out right: one row per request, each field in its
    column, the same fields across years, and how many rows a person would still need to look at.

    We take three samples, one from each era of the log:

    | Sample | Why |
    |---|---|
    | FY2010 (511 pages) | oldest layout: ruled cells, IDs like `01-FOI-00043-10`, prints a total |
    | FY2018 (963 pages) | middle years: no borders, bottom-aligned text, IDs like `EPA-R7-2018-011910`, no total |
    | FY2025 Q4 (324 pages) | quarterly: ruled cells split across pages, IDs like `2025-EPA-07196`, prints a total |
    """)
    return


@app.cell
def _(Path, os, pl):
    DATA_DIR = Path(os.environ.get("EPA_FOIA_DATA_DIR", "data"))
    OUT_DIR = Path(os.environ.get("EPA_FOIA_OUT_DIR", "outputs"))
    files = pl.read_csv(OUT_DIR / "inventory_files.csv")  # written by 1_inventory.py, which also downloads the PDFs
    reported = pl.read_csv(OUT_DIR / "inventory_by_year.csv").select("fiscal_year", "reported_received")
    SAMPLES = {
        "FY2010": "epa_foia_log_2010.pdf",
        "FY2018": "fiscal-year-2018-epa-foia-log-.pdf",
        "FY2025 Q4": "2025-4th-quarter-foia-log.pdf",
    }
    samples = files.filter(pl.col("file").is_in(list(SAMPLES.values()))).join(reported, on="fiscal_year", how="left")
    assert samples.height == 3, "run 1_inventory.py first"
    samples
    return DATA_DIR, OUT_DIR, SAMPLES, samples


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 1: find the columns once, on page 1

    Each log was printed from a spreadsheet, so every page has the same column positions. We let PyMuPDF's
    table finder read page 1 only, and keep its header labels and the left edge of each column. Reading every page
    with the table finder was our first try; it is slow and breaks on the unruled FY2018 file (see "What didn't
    work" at the end).
    """)
    return


@app.cell
def _(DATA_DIR, SAMPLES, pl, pymupdf):
    FIELDS = ["request_id", "requester_name", "organization", "description", "received_date"]
    layouts = {}
    _rows = []
    for _name, _file in SAMPLES.items():
        _table = pymupdf.open(DATA_DIR / _file)[0].find_tables().tables[0]
        _header = [(c or "").replace("\n", " ").strip() for c in _table.extract()[0]]
        assert len(_header) == len(FIELDS), f"{_name}: expected 5 columns, found {_header}"
        layouts[_name] = {"left_edges": [cell[0] for cell in _table.rows[0].cells], "header": _header}
        _rows.append({"sample": _name, **dict(zip(FIELDS, _header, strict=True))})
    headers = pl.DataFrame(_rows)
    headers
    return FIELDS, headers, layouts


@app.cell
def _(mo):
    mo.md(r"""
    The table above is the field-alignment check: the labels change ("Tracking Number" vs "Request ID",
    "Requester Organization" vs "Organization") but every year has the same five fields in the same order, so
    they map onto one schema without judgment calls.

    ## Step 2: words to lines to cells

    PyMuPDF gives every word with its position. Words whose vertical centres are within 3 points form one printed
    line; each word goes to the column whose left edge it sits right of. That turns every page into lines of five
    cells, most of them empty (a wrapped description fills only the description cell).
    """)
    return


@app.cell
def _(pymupdf):
    def page_lines(page: pymupdf.Page, left_edges: list[float]) -> list[list[str]]:
        """Every printed line on the page as five cells of text."""
        words = sorted(page.get_text("words"), key=lambda w: ((w[1] + w[3]) / 2, w[0]))
        lines: list[list[tuple]] = []
        for word in words:
            middle = (word[1] + word[3]) / 2
            if lines and abs(middle - (lines[-1][0][1] + lines[-1][0][3]) / 2) <= 3:
                lines[-1].append(word)
            else:
                lines.append([word])
        cells_per_line = []
        for line in lines:
            cells = [""] * len(left_edges)
            for word in sorted(line, key=lambda w: w[0]):
                column = max([i for i, edge in enumerate(left_edges) if word[0] >= edge - 2] or [0])
                cells[column] = f"{cells[column]} {word[4]}".strip()
            cells_per_line.append(cells)
        return cells_per_line

    return (page_lines,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 3: lines to requests

    A line whose first cell looks like a request ID is a request's **key line**: the ID, name, organization and
    date are on it. The other lines are wrapped text. Which request they belong to depends on how the
    spreadsheet aligned its cells:

    - **Top-aligned** (FY2010, FY2025): the key line is the first line of a request; the lines under it are its
      wrapped text, even across a page break.
    - **Bottom-aligned** (FY2018, Excel's default): the key line is the last; the lines above it belong to it.

    We don't hard-code which file is which. Bottom-aligned pages always end on a key line, because Excel doesn't
    split a row across pages, so a file where 90% or more of pages end on a key line is treated as bottom-aligned.
    Header lines (two or more words, all of them header labels, above the page's first key line) and everything
    above them are dropped, and so is the printed "Total No of..." line. Our first header rule had no "above the
    first key line" condition; a wrapped description line reading just "request" then counted as a header and
    took 22 FY2010 requests with it.
    """)
    return


@app.cell
def _(DATA_DIR, FIELDS, SAMPLES, layouts, page_lines, pl, pymupdf, re, time):
    ID_PATTERN = re.compile(r"^(?:[A-Z0-9]{2,5}-){1,3}(?:[A-Z0-9]{2,6}-)?\d{4,6}(?:-\d\d)?$")

    def is_key(cells: list[str]) -> bool:
        return bool(ID_PATTERN.match(cells[0]))

    records: list[tuple[str, int, list[list[str]]]] = []  # (sample, page, text pieces per field)
    _timings = []
    for _name, _file in SAMPLES.items():
        _start = time.perf_counter()
        _layout = layouts[_name]
        _header_words = {w.lower() for label in _layout["header"] for w in label.split()}
        _pages = []
        for _page in pymupdf.open(DATA_DIR / _file):
            _lines = [c for c in page_lines(_page, _layout["left_edges"]) if not re.match(r"Total No of", " ".join(c))]
            _first_key = next((i for i, c in enumerate(_lines) if is_key(c)), len(_lines))
            _header_at = [
                i
                for i, c in enumerate(_lines[:_first_key])
                if len(_w := " ".join(c).lower().split()) >= 2 and set(_w) <= _header_words
            ]
            _pages.append(_lines[_header_at[-1] + 1 :] if _header_at else _lines)
        _bottom = sum(1 for p in _pages if p and is_key(p[-1])) >= 0.9 * len(_pages)

        _open: list[list[str]] | None = None  # the request being assembled, as lists of text per field
        _pending: list[list[str]] = [[] for _ in FIELDS]  # bottom-aligned: wrapped lines waiting for their key line
        for _page_number, _lines in enumerate(_pages, start=1):
            for _cells in _lines:
                if is_key(_cells):
                    if _bottom:
                        _fields = [_pending[i] + [_cells[i]] for i in range(len(FIELDS))]
                        _pending = [[] for _ in FIELDS]
                    else:
                        _fields = [[c] for c in _cells]
                    _open = _fields
                    records.append((_name, _page_number, _open))
                elif _bottom:
                    for i, text in enumerate(_cells):
                        _pending[i].append(text)
                elif _open is not None:
                    for i, text in enumerate(_cells):
                        _open[i].append(text)
        _timings.append(
            {"sample": _name, "layout": "bottom" if _bottom else "top", "extract_seconds": time.perf_counter() - _start}
        )

    table = pl.DataFrame(
        [
            {"sample": sample, "page": page}
            | {f: " ".join(t for t in pieces[i] if t).strip() for i, f in enumerate(FIELDS)}
            for sample, page, pieces in records
        ]
    )
    timings = pl.DataFrame(_timings)
    print(timings)
    timings
    return ID_PATTERN, table, timings


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 4: checks, and the review queue

    Each request passes without review only if all of these hold. A failed check sends the row to a person with
    the reason.

    - the request ID appears once in its file
    - there is a requester name, and it has no digits (digits mean text from another column leaked in)
    - there is a description
    - the received date reads as a date and falls inside the file's fiscal year (or quarter)

    An empty organization (or "-") is not a failure: individuals often have none. It becomes a blank.
    """)
    return


@app.cell
def _(date, datetime, pl, samples, table):
    def period(fiscal_year: int, quarter: int | None) -> tuple[date, date]:
        if quarter is None:
            return date(fiscal_year - 1, 10, 1), date(fiscal_year, 9, 30)
        start_month = [10, 1, 4, 7][quarter - 1]
        start_year = fiscal_year - 1 if quarter == 1 else fiscal_year
        end = date(start_year + (start_month + 3 > 12), (start_month + 2) % 12 + 1, 1)
        return date(start_year, start_month, 1), date.fromordinal(end.toordinal() - 1)

    def parse_date(text: str) -> date | None:
        try:
            return datetime.strptime(text, "%m/%d/%Y").date()
        except ValueError:
            return None

    _periods = {r["file"]: period(r["fiscal_year"], r["quarter"]) for r in samples.iter_rows(named=True)}
    _sample_period = {
        "FY2010": _periods["epa_foia_log_2010.pdf"],
        "FY2018": _periods["fiscal-year-2018-epa-foia-log-.pdf"],
        "FY2025 Q4": _periods["2025-4th-quarter-foia-log.pdf"],
    }
    checked = (
        table.with_columns(
            pl.col("organization").replace({"-": "", "N/A": "", "n/a": "", "None": ""}),
            pl.col("received_date").map_elements(parse_date, return_dtype=pl.Date).alias("received"),
            pl.col("sample").replace_strict({k: v[0] for k, v in _sample_period.items()}).alias("_from"),
            pl.col("sample").replace_strict({k: v[1] for k, v in _sample_period.items()}).alias("_to"),
        )
        .with_columns(
            pl.concat_list(
                pl.when(pl.len().over("sample", "request_id") > 1).then(pl.lit("duplicate id")),
                pl.when(pl.col("requester_name") == "").then(pl.lit("no requester name")),
                pl.when(pl.col("requester_name").str.contains(r"\d")).then(pl.lit("digits in name")),
                pl.when(pl.col("description") == "").then(pl.lit("no description")),
                pl.when(pl.col("received").is_null()).then(pl.lit("date unreadable")),
                pl.when(~pl.col("received").is_between(pl.col("_from"), pl.col("_to"))).then(
                    pl.lit("date outside period")
                ),
            )
            .list.drop_nulls()
            .alias("review_reasons")
        )
        .with_columns((pl.col("review_reasons").list.len() == 0).alias("passes"))
        .drop("_from", "_to")
    )
    reasons = (
        checked.explode("review_reasons")
        .drop_nulls("review_reasons")
        .group_by("sample", "review_reasons")
        .len()
        .sort("sample", "len", descending=[False, True])
    )
    print(reasons)
    reasons
    return checked, reasons


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 5: row counts against the answer keys

    Two outside counts check that we found every request and didn't invent any:

    - **printed total**: the "Total No of Cases/Requests" line EPA's generator printed on the last page (FY2010
      and FY2025 Q4; the FY2018 file prints none)
    - **annual report**: requests EPA told DOJ it received that fiscal year (a whole year, so for FY2025 Q4 it
      only bounds the quarter)
    """)
    return


@app.cell
def _(OUT_DIR, SAMPLES, checked, pl, samples, timings):
    summary = (
        checked.group_by("sample")
        .agg(
            pl.len().alias("rows_extracted"),
            pl.col("passes").sum().alias("rows_pass"),
            pl.col("page").max().alias("pages"),
            pl.col("received").min().alias("first_received"),
            pl.col("received").max().alias("last_received"),
        )
        .join(
            samples.with_columns(
                pl.col("file").replace_strict({v: k for k, v in SAMPLES.items()}).alias("sample")
            ).select("sample", "printed_total", "reported_received"),
            on="sample",
        )
        .join(timings, on="sample")
        .with_columns(
            (pl.col("rows_pass") / pl.col("rows_extracted")).round(4).alias("pass_share"),
            (pl.col("rows_extracted") - pl.col("printed_total")).alias("vs_printed_total"),
            (pl.col("rows_extracted") / pl.col("reported_received")).round(3).alias("share_of_reported_year"),
            (pl.col("extract_seconds") / pl.col("pages")).round(4).alias("seconds_per_page"),
        )
        .with_columns(pl.col("extract_seconds").round(2))
        .sort("sample")
    )
    summary.write_csv(OUT_DIR / "sample_summary.csv")
    with pl.Config(tbl_cols=-1, tbl_width_chars=200):
        print(summary)
    summary
    return (summary,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 6: field accuracy against a hand-checked answer key

    Counts can match while fields are shifted. `answer_key.csv` holds 15 requests per sample, picked at random
    (seed 348) and read by hand off the rendered page: request ID, page, organization, received date, requester
    name, and the description's first and last three words (the last words show whether a wrapped line went
    missing or landed in the wrong request). Names and description words can identify people, so the key stores
    them only as a SHA-256 fingerprint of the text in lower case with spaces collapsed. The public repo holds no
    names, and the check still tells whether the right text landed in the right row.
    """)
    return


@app.cell
def _(Path, checked, hashlib, pl):
    def fingerprint(text: str) -> str:
        return hashlib.sha256(" ".join(text.lower().split()).encode()).hexdigest()[:16]

    key = pl.read_csv(Path(__file__).parent / "answer_key.csv", infer_schema=False).fill_null("")
    _ours = (
        checked.select(
            "sample",
            "request_id",
            "page",
            "organization",
            "received_date",
            pl.col("description").str.split(" ").list.head(3).list.join(" ").alias("description_start"),
            pl.col("description").str.split(" ").list.tail(3).list.join(" ").alias("description_end"),
            pl.col("requester_name").alias("name_hash"),
        )
        .with_columns(
            pl.col("description_start", "description_end", "name_hash").map_elements(
                fingerprint, return_dtype=pl.String
            ),
        )
        .with_columns(pl.col("page").cast(pl.String))
    )
    _compared = key.join(_ours, on=["sample", "request_id"], how="left", suffix="_ours")
    _fields = ["page", "organization", "received_date", "description_start", "description_end", "name_hash"]
    field_accuracy = (
        _compared.group_by("sample")
        .agg(
            pl.len().alias("checked_rows"),
            pl.col("page_ours").is_not_null().sum().alias("found"),
            *[(pl.col(f) == pl.col(f"{f}_ours")).sum().alias(f"{f}_right") for f in _fields],
        )
        .sort("sample")
    )
    mismatches = _compared.filter(
        pl.any_horizontal([pl.col(f) != pl.col(f"{f}_ours") for f in _fields]) | pl.col("page_ours").is_null()
    ).select("sample", "request_id", *[c for f in _fields for c in (f, f"{f}_ours")])
    with pl.Config(tbl_cols=-1, tbl_width_chars=200):
        print(field_accuracy)
    field_accuracy
    return field_accuracy, mismatches


@app.cell
def _(mismatches):
    mismatches
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 7: who asks? Organizations only

    The logs name individual requesters. We publish organizations and counts, never names. Blank organizations
    (individuals and people who left it empty) are counted as one group. Organization text is grouped by case and
    spacing only, so "E&E News" and "E & E News" stay separate; a full run would need a crosswalk for that.
    """)
    return


@app.cell
def _(OUT_DIR, checked, pl):
    top_organizations = (
        checked.with_columns(
            pl.when(pl.col("organization") == "")
            .then(pl.lit("(none given)"))
            .otherwise(pl.col("organization").str.to_lowercase().str.replace_all(r"\s+", " "))
            .alias("organization")
        )
        .group_by("sample", "organization")
        .len("requests")
        .with_columns((pl.col("requests") / pl.col("requests").sum().over("sample")).round(4).alias("share"))
        .sort(["sample", "requests", "organization"], descending=[False, True, False])
        .group_by("sample", maintain_order=True)
        .head(15)
    )
    top_organizations.write_csv(OUT_DIR / "top_organizations.csv")
    top_organizations
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 8: what a full run would take

    All 26 files are text, so the full run is this same code over 17,006 pages. We time it from the samples'
    seconds per page. Cost is $0: no OCR, no model calls. The table with names stays in `data/` (git-ignored) and
    is never committed.
    """)
    return


@app.cell
def _(DATA_DIR, checked, summary):
    _seconds_per_page = summary["extract_seconds"].sum() / summary["pages"].sum()
    full_run_minutes = _seconds_per_page * 17006 / 60
    checked.drop("review_reasons").write_parquet(DATA_DIR / "sample_requests_private.parquet")
    print(f"Full run estimate: {full_run_minutes:.1f} minutes on this machine, $0")
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## What didn't work: PyMuPDF's table finder on every page

    Our first try (an exploration run, not repeated here) ran `page.find_tables()` on every page. On the ruled
    files it found the right counts (10,398 and 2,096 rows) but took 150-190 seconds per file. On unruled FY2018
    it guessed columns from text gaps, so rows came back with 3 to 12 columns. Here we time it on FY2018's first
    20 pages to show the problem without spending eight minutes.
    """)
    return


@app.cell
def _(DATA_DIR, pl, pymupdf, time):
    _doc = pymupdf.open(DATA_DIR / "fiscal-year-2018-epa-foia-log-.pdf")
    _start = time.perf_counter()
    _widths = [len(row) for page in list(_doc)[:20] for t in page.find_tables().tables for row in t.extract()]
    _seconds = time.perf_counter() - _start
    table_finder = pl.DataFrame({"columns_in_row": _widths}).group_by("columns_in_row").len().sort("columns_in_row")
    print(f"find_tables on 20 FY2018 pages: {_seconds:.1f}s; row widths: {dict(table_finder.iter_rows())}")
    table_finder
    return


if __name__ == "__main__":
    app.run()
