import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import hashlib
    import os
    import random
    import re
    import time
    from datetime import date, datetime
    from pathlib import Path

    import marimo as mo
    import polars as pl
    import pymupdf
    from rapidfuzz import fuzz

    return Path, date, datetime, fuzz, hashlib, mo, os, pl, pymupdf, random, re, time


@app.cell
def _(mo):
    mo.md(r"""
    # 3. All 26 logs in one table

    Notebook 2 extracted three sample years. Here the same idea (words to columns, key lines to requests) runs over
    every log EPA publishes: 26 PDFs, 17,006 pages, FY2009 to FY2026. We ask four things:

    1. Does every file extract, and how many rows pass without review?
    2. Is each fiscal year **complete**: do the rows add up to the "requests received" EPA reported to DOJ?
    3. Are fields right in the layouts the samples didn't cover? (a hand check of 10 random rows per file)
    4. Who asks, year by year, once organization names that differ only in spelling are merged?

    The record-level table has requester names, so it stays in `data/` (git-ignored). Everything committed is
    counts, request IDs and organizations.
    """)
    return


@app.cell
def _(Path, os, pl):
    DATA_DIR = Path(os.environ.get("EPA_FOIA_DATA_DIR", "data"))
    OUT_DIR = Path(os.environ.get("EPA_FOIA_OUT_DIR", "outputs"))
    HERE = Path(__file__).parent
    files = pl.read_csv(OUT_DIR / "inventory_files.csv")  # written by 1_inventory.py, which downloads the PDFs
    reported = pl.read_csv(OUT_DIR / "inventory_by_year.csv").select("fiscal_year", "reported_received")
    assert files.height == 26 and all((DATA_DIR / f).exists() for f in files["file"]), "run 1_inventory.py first"
    return DATA_DIR, HERE, OUT_DIR, files, reported


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 1: what changed from notebook 2's parser

    Opening the other 23 files showed four things the samples didn't have. Each needed a small change:

    - **The table finder can't read page 1** of FY2013-16, FY2019-20 and FY2022-23, and FY2013-16 put
      **Received Date before Description**. Change: read column edges from where the header labels are printed,
      and map labels to fields by name ("Requester Organization" is the organization), not by order.
    - **The request ID wraps over two or three lines** (`EPA-R4-` / `2019-` / `009241`) in FY2019, FY2020, FY2022
      and some quarters, so no single line looks like an ID. Change: a line whose ID cell ends in `-` starts a
      fragment; the fragments and the line that completes the ID become one key line.
    - **Extra columns right of the date** (exemptions, disposition) in FY2017, and **description text running into
      the date column** in FY2019. Change: the date is the date pattern in the date cell; other text is ignored.

    Where the table finder does read a five-column header on page 1 (FY2009-12, FY2017-18, FY2021, all quarters),
    its cell edges are used, as in notebook 2: those headers are centred and don't line up with the data.
    """)
    return


@app.cell
def _(pymupdf, re):
    FIELDS = ["request_id", "requester_name", "organization", "description", "received_date"]
    LABELS = {  # header label -> field, longest first so "requester organization" wins over "organization"
        "request description": "description",
        "original description": "description",
        "requester organization": "organization",
        "requester name": "requester_name",
        "tracking number": "request_id",
        "received date": "received_date",
        "request id": "request_id",
        "description": "description",
        "organization": "organization",
        "tracking": "request_id",
        "received": "received_date",
    }
    HEADER_WORDS = {w for label in LABELS for w in label.split()} | {"number", "date", "name"}
    ID_PATTERN = re.compile(r"^(?:[A-Z0-9]{2,5}-){1,3}(?:[A-Z0-9]{2,6}-)?\d{4,6}(?:-\d\d)?$")

    def label_field(label: str) -> str | None:
        text = " ".join(label.lower().split())
        return next((field for phrase, field in LABELS.items() if phrase in text), None)

    def printed_lines(page: pymupdf.Page) -> list[tuple[float, list[tuple]]]:
        """Words grouped into printed lines: words whose vertical centres are within 3 points."""
        words = sorted(page.get_text("words"), key=lambda w: ((w[1] + w[3]) / 2, w[0]))
        lines: list[tuple[float, list[tuple]]] = []
        for word in words:
            middle = (word[1] + word[3]) / 2
            if lines and abs(middle - lines[-1][0]) <= 3:
                lines[-1][1].append(word)
            else:
                lines.append((middle, [word]))
        return [(y, sorted(ws, key=lambda w: w[0])) for y, ws in lines]

    def column_edges(page: pymupdf.Page) -> dict[str, float]:
        """Left edge of each field's column: from the ruled table if there is one, else from the header labels."""
        tables = page.find_tables().tables
        if tables:
            labels = [(c or "").replace("\n", " ") for c in tables[0].extract()[0]]
            lefts = [cell[0] if cell else None for cell in tables[0].rows[0].cells]
            fields = [label_field(label) for label in labels]
            if len(labels) == 5 and fields.count(None) == 1 and "description" not in fields:
                fields[fields.index(None)] = "description"  # FY2026 Q2 prints a blank description label
            edges = {f: x for f, x in zip(fields, lefts, strict=True) if f and x is not None}
            if set(edges) == set(FIELDS):
                return edges
        edges = {}
        for _, words in printed_lines(page)[:12]:
            tokens = [w[4].lower() for w in words]
            i = 0
            while i < len(words):
                match = next((p for p in LABELS if " ".join(tokens[i : i + len(p.split())]) == p), None)
                if match:
                    edges[LABELS[match]] = min(edges.get(LABELS[match], 1e9), words[i][0])
                i += len(match.split()) if match else 1
        assert set(edges) == set(FIELDS), f"header labels not found: {edges}"
        return edges

    def to_cells(words: list[tuple], edges: dict[str, float]) -> dict[str, str]:
        by_left = sorted(edges.items(), key=lambda kv: kv[1])
        cells = dict.fromkeys(FIELDS, "")
        for word in words:
            field = by_left[0][0]
            for name, left in by_left:
                if word[0] >= left - 2:
                    field = name
            cells[field] = f"{cells[field]} {word[4]}".strip()
        return cells

    return FIELDS, HEADER_WORDS, ID_PATTERN, column_edges, printed_lines, to_cells


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 2: key lines, then requests

    As in notebook 2: a line whose ID cell is a request ID is a **key line**. Header lines above a page's first key
    line, EPA's "(b)(6) exemption" banner, a page title ("3rd Quarter 2025 FOIA Log") and the printed total are
    dropped. Each file's
    alignment comes from the data: if 90% or more of its pages end on a key line it is bottom-aligned (wrapped text
    sits above the key line), otherwise top-aligned (below it).
    """)
    return


@app.cell
def _(FIELDS, HEADER_WORDS, ID_PATTERN, column_edges, printed_lines, pymupdf, re, to_cells):
    def page_rows(page: pymupdf.Page, edges: dict[str, float]) -> list[tuple[dict[str, str], bool]]:
        """A page's printed lines as (cells, is_key), with wrapped IDs joined and headers dropped."""
        rows: list[tuple[dict[str, str], bool]] = []
        fragments: list[str] = []
        for _, words in printed_lines(page):
            cells = to_cells(words, edges)
            text = " ".join(t for t in cells.values() if t)
            if re.match(r"Total No of|Requests\s*:\s*[\d,]+$|((\d(st|nd|rd|th) Quarter \d{4}|FOIA Log)\s*)+$", text):
                continue
            id_text = cells["request_id"].replace(" ", "")
            if id_text and ID_PATTERN.match("".join(fragments) + id_text):
                block = [r[0] for r in rows[len(rows) - len(fragments) :]] + [cells]
                del rows[len(rows) - len(fragments) :]
                merged = {f: " ".join(b[f] for b in block if b[f]) for f in FIELDS}
                merged["request_id"] = "".join(fragments) + id_text
                rows.append((merged, True))
                fragments = []
            elif id_text.endswith("-") or (fragments and id_text):
                fragments.append(id_text)
                rows.append((cells | {"request_id": ""}, False))
            else:
                rows.append((cells, False))
        first_key = next((i for i, (_, key) in enumerate(rows) if key), len(rows))
        header_at = [
            i
            for i, (cells, _) in enumerate(rows[:first_key])
            if set(" ".join(cells.values()).lower().split()) <= HEADER_WORDS or "EXEMPTION" in " ".join(cells.values())
        ]
        return rows[header_at[-1] + 1 :] if header_at else rows

    def extract_file(path: str) -> tuple[str, list[dict]]:
        """Every request in one log PDF as a dict of fields plus the page its key line is on."""
        doc = pymupdf.open(path)
        edges = column_edges(doc[0])
        pages = [page_rows(page, edges) for page in doc]
        printed = [p for p in pages if p]
        bottom = sum(1 for p in printed if p[-1][1]) >= 0.9 * len(printed)
        records: list[tuple[int, dict[str, list[str]]]] = []
        pending: dict[str, list[str]] = {f: [] for f in FIELDS}
        for page_number, rows in enumerate(pages, start=1):
            for cells, is_key in rows:
                # Only the key line's ID cell is the ID; other text in that column (page titles) is not.
                if is_key and bottom:
                    pending["request_id"] = []
                    records.append((page_number, {f: pending[f] + [cells[f]] for f in FIELDS}))
                    pending = {f: [] for f in FIELDS}
                elif is_key:
                    records.append((page_number, {f: [cells[f]] for f in FIELDS}))
                elif bottom:
                    for f in FIELDS:
                        pending[f].append(cells[f])
                elif records:
                    for f in FIELDS[1:]:
                        records[-1][1][f].append(cells[f])
        rows_out = [
            {"page": page} | {f: " ".join(t for t in pieces[f] if t).strip() for f in FIELDS}
            for page, pieces in records
        ]
        return ("bottom" if bottom else "top"), rows_out

    return (extract_file,)


@app.cell
def _(DATA_DIR, extract_file, files, pl, time):
    _frames = []
    _timings = []
    for _log in files.iter_rows(named=True):
        _start = time.perf_counter()
        _layout, _rows = extract_file(str(DATA_DIR / _log["file"]))
        _seconds = time.perf_counter() - _start
        assert _rows, f"no requests found in {_log['file']}"
        _frames.append(pl.DataFrame(_rows).with_columns(pl.lit(_log["file"]).alias("file")))
        _timings.append({"file": _log["file"], "layout": _layout, "seconds": round(_seconds, 2)})
        print(f"{_log['file']:38s} {_layout:6s} {len(_rows):6d} rows {_seconds:5.1f}s", flush=True)
    raw = pl.concat(_frames)
    timings = pl.DataFrame(_timings)
    print(f"{raw.height} rows from {timings.height} files in {timings['seconds'].sum():.0f}s")
    return raw, timings


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 3: dates, checks and the review queue

    The checks are notebook 2's: unique ID within the file, a requester name with no digits, a description, and a
    received date inside the file's period. Two files print dates badly, and that is EPA's PDF, not our parser:

    - **FY2017 drops the glyph "1"** in places (`12/30/20 6`, and in words: `fac lity`). A date with a gap where
      a digit should be is read with the gap as "1", and the row is marked `date_repaired`. The period check then
      confirms or rejects the repair.
    - **FY2019 prints `#########`** for some dates: Excel's sign that a column was too narrow when the PDF was made.
      Those dates are not in the PDF at all. The row goes to review as "date not printed".
    """)
    return


@app.cell
def _(date, datetime, files, pl, raw, re):
    def period(fiscal_year: int, quarter: int | None) -> tuple[date, date]:
        if quarter is None:
            return date(fiscal_year - 1, 10, 1), date(fiscal_year, 9, 30)
        start_month = [10, 1, 4, 7][quarter - 1]
        start_year = fiscal_year - 1 if quarter == 1 else fiscal_year
        end = date(start_year + (start_month + 3 > 12), (start_month + 2) % 12 + 1, 1)
        return date(start_year, start_month, 1), date.fromordinal(end.toordinal() - 1)

    def read_date(text: str) -> tuple[date | None, bool]:
        """The received date in a date cell, and whether a lost "1" glyph had to be put back."""
        found = re.search(r"\b\d{1,2}/\d{1,2}/\d{4}\b", text)
        repaired = False
        if not found:
            found = re.search(r"[\d ]{1,2}/[\d ]{1,2}/[\d ]{4}", text)
            repaired = True
        if not found:
            return None, False
        try:
            return datetime.strptime(found.group(0).strip().replace(" ", "1"), "%m/%d/%Y").date(), repaired
        except ValueError:
            return None, False

    _periods = pl.DataFrame(
        [
            {"file": r["file"], "fiscal_year": r["fiscal_year"], "quarter": r["quarter"]}
            | dict(zip(("period_from", "period_to"), period(r["fiscal_year"], r["quarter"]), strict=True))
            for r in files.iter_rows(named=True)
        ]
    )
    _dates = [read_date(t) for t in raw["received_date"]]
    checked = (
        raw.with_columns(
            pl.col("organization").replace({"-": "", "N/A": "", "n/a": "", "None": ""}),
            pl.Series("received", [d for d, _ in _dates], dtype=pl.Date),
            pl.Series("date_repaired", [r and d is not None for d, r in _dates]),
        )
        .join(_periods, on="file")
        .with_columns(
            pl.concat_list(
                pl.when(pl.len().over("file", "request_id") > 1).then(pl.lit("duplicate id")),
                pl.when(pl.col("requester_name") == "").then(pl.lit("no requester name")),
                pl.when(pl.col("requester_name").str.contains(r"\d")).then(pl.lit("digits in name")),
                pl.when(pl.col("description") == "").then(pl.lit("no description")),
                pl.when(pl.col("received_date").str.contains("##")).then(pl.lit("date not printed (####)")),
                pl.when(pl.col("received").is_null() & ~pl.col("received_date").str.contains("##")).then(
                    pl.lit("date unreadable")
                ),
                pl.when(~pl.col("received").is_between(pl.col("period_from"), pl.col("period_to"))).then(
                    pl.lit("date outside period")
                ),
            )
            .list.drop_nulls()
            .alias("review_reasons")
        )
        .with_columns((pl.col("review_reasons").list.len() == 0).alias("passes"))
    )
    reasons = (
        checked.explode("review_reasons")
        .drop_nulls("review_reasons")
        .group_by("file", "review_reasons")
        .len()
        .sort("len", descending=True)
    )
    print(f"date repaired (lost '1'): {checked['date_repaired'].sum()} rows")
    with pl.Config(tbl_rows=40, fmt_str_lengths=60):
        print(reasons)
    reasons
    return (checked,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 4: one line per file

    Rows, the printed total where the file has one, pass-without-review share, and the first and last received
    date. A log that starts well after its period starts or ends well before it ends is missing requests at that
    end.
    """)
    return


@app.cell
def _(OUT_DIR, checked, files, pl, timings):
    by_file = (
        checked.group_by("file")
        .agg(
            pl.len().alias("rows"),
            pl.col("passes").mean().round(4).alias("pass_share"),
            pl.col("received").min().alias("first_received"),
            pl.col("received").max().alias("last_received"),
            pl.col("period_from").first(),
            pl.col("period_to").first(),
        )
        .join(files.select("file", "fiscal_year", "quarter", "pages", "printed_total"), on="file")
        .join(timings, on="file")
        .with_columns(
            (pl.col("rows") - pl.col("printed_total")).alias("vs_printed_total"),
            (pl.col("first_received") - pl.col("period_from")).dt.total_days().alias("days_late_start"),
            (pl.col("period_to") - pl.col("last_received")).dt.total_days().alias("days_early_end"),
        )
        .sort("fiscal_year", "quarter", nulls_last=False)
        .select(
            "fiscal_year",
            "quarter",
            "file",
            "layout",
            "pages",
            "rows",
            "printed_total",
            "vs_printed_total",
            "pass_share",
            "first_received",
            "last_received",
            "days_late_start",
            "days_early_end",
            "seconds",
        )
    )
    by_file.write_csv(OUT_DIR / "full_run_by_file.csv")
    with pl.Config(tbl_rows=30, tbl_cols=-1, tbl_width_chars=220):
        print(by_file.drop("file"))
    by_file
    return (by_file,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 5: is each fiscal year complete?

    Rows per fiscal year (quarters added up) against the "requests received" EPA reported to DOJ. A year is flagged
    when its log holds less than 98% of the reported count, when a file's row count is a round thousand (an export
    cap, like FY2018's 10,000), or when a file starts or ends more than 7 days inside its period. The annual
    report counts requests *received*; the log lists requests *logged*, so a small gap either way is expected
    (perfected-request rules, transfers, duplicates). FY2009 and FY2026 have no annual report on EPA's page.
    """)
    return


@app.cell
def _(OUT_DIR, by_file, pl, reported):
    by_year = (
        by_file.group_by("fiscal_year")
        .agg(
            pl.len().alias("files"),
            pl.col("rows").sum(),
            (pl.col("rows") * pl.col("pass_share")).sum().round(0).cast(pl.Int64).alias("rows_pass"),
            pl.col("first_received").min(),
            pl.col("last_received").max(),
            (pl.col("rows") % 1000 == 0).any().alias("round_number_cap"),
            (pl.col("days_late_start") > 7).any().alias("starts_late"),
            (pl.col("days_early_end") > 7).any().alias("ends_early"),
        )
        .join(reported, on="fiscal_year", how="full", coalesce=True)
        .filter(pl.col("fiscal_year") >= 2009)
        .with_columns(
            pl.col("rows").fill_null(0),
            pl.col("files").fill_null(0),
            (pl.col("rows") / pl.col("reported_received")).round(3).alias("share_of_reported"),
            (pl.col("rows_pass") / pl.col("rows")).round(4).alias("pass_share"),
            (pl.col("reported_received") - pl.col("rows").fill_null(0)).alias("missing_vs_reported"),
        )
        .with_columns(
            (
                (pl.col("files") == 0)
                | (pl.col("share_of_reported") < 0.98)
                | pl.col("round_number_cap")
                | pl.col("starts_late")
                | pl.col("ends_early")
            )
            .fill_null(False)
            .alias("flagged")
        )
        .sort("fiscal_year")
        .select(
            "fiscal_year",
            "files",
            "rows",
            "reported_received",
            "share_of_reported",
            "missing_vs_reported",
            "pass_share",
            "first_received",
            "last_received",
            "round_number_cap",
            "starts_late",
            "ends_early",
            "flagged",
        )
    )
    by_year.write_csv(OUT_DIR / "full_run_by_year.csv")
    _flagged = by_year.filter("flagged")
    print(
        f"{by_year['rows'].sum()} rows in all logs; {_flagged.height} fiscal years flagged; "
        f"{_flagged.filter(pl.col('missing_vs_reported') > 0)['missing_vs_reported'].sum()} requests reported "
        "to DOJ but not in a log in those years"
    )
    with pl.Config(tbl_rows=30, tbl_cols=-1, tbl_width_chars=220):
        print(by_year)
    by_year
    return


@app.cell
def _(mo):
    mo.md(r"""
    Requests per month in the flagged years show where each gap sits: a month that is missing or nearly empty
    (FY2017's October and November, FY2024's April), or no gap at all (FY2025 is thinner throughout).
    """)
    return


@app.cell
def _(checked, pl):
    by_month = (
        checked.filter(pl.col("fiscal_year").is_in([2017, 2018, 2024, 2025]))
        .drop_nulls("received")
        .group_by("fiscal_year", pl.col("received").dt.strftime("%Y-%m").alias("month"))
        .len("requests")
        .sort("month")
        .pivot(on="fiscal_year", index="month", values="requests")
    )
    with pl.Config(tbl_rows=50):
        print(by_month)
    by_month
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 6: hand check of the new layouts

    Counts can match while fields are shifted, and the layouts that differ most from the three samples are those
    with the ID on the same printed line as other text: FY2019, FY2020, and the quarters from FY2024 Q2 on.
    (FY2025 Q4 was checked in notebook 2.) From each of those 12 files we draw 10 requests at random (seed 353) and
    read them by hand off the rendered PDF page, without looking at the parser's output. As in notebook 2,
    `answer_key_full_run.csv` stores only the request ID, page, date and SHA-256 fingerprints of the name,
    organization and the description's first and last three words, so the repo holds no personal data.
    """)
    return


@app.cell
def _(checked, pl, random):
    HAND_CHECK_FILES = [
        "fiscal-year-2019-epa-foia-log-.pdf",
        "fiscal-year-2020-epa-foia-log-.pdf",
        "2024-2nd-quarter-foia-log.pdf",
        "2024-3rd-quarter-foia-log.pdf",
        "2024-4th-quarter-foia-log.pdf",
        "2025-1st-quarter-foia-log.pdf",
        "2025-2nd-quarter-foia-log.pdf",
        "2025-3rd-quarter-foia-log.pdf",
        "2026-1st-quarter-foia-log.pdf",
        "2026-2nd-quarter-foia-log.pdf",
        "2026-3rd-quarter-foia-log.pdf",
        "2026-4th-quarter-foia-log.pdf",
    ]
    _rng = random.Random(353)
    hand_sample = pl.concat(
        [
            checked.filter(pl.col("file") == f)
            .sort("request_id", maintain_order=True)
            .select("file", "request_id")
            .pipe(lambda d: d[sorted(_rng.sample(range(d.height), 10))])
            for f in HAND_CHECK_FILES
        ]
    )
    hand_sample
    return


@app.cell
def _(HERE, checked, hashlib, pl):
    def fingerprint(text: str) -> str:
        return hashlib.sha256(" ".join(text.lower().split()).encode()).hexdigest()[:16]

    _key = pl.read_csv(HERE / "answer_key_full_run.csv", infer_schema=False).fill_null("")
    _ours = checked.select(
        "file",
        "request_id",
        pl.col("page").cast(pl.String),
        pl.col("received_date").str.extract(r"(\d{1,2}/\d{1,2}/\d{4}|#{3,})").fill_null(""),
        *[
            pl.col(source).map_elements(lambda t, f=fn: fingerprint(f(t)), return_dtype=pl.String).alias(name)
            for name, source, fn in [
                ("name_hash", "requester_name", lambda t: t),
                ("organization_hash", "organization", lambda t: t),
                ("description_start", "description", lambda t: " ".join(t.split()[:3])),
                ("description_end", "description", lambda t: " ".join(t.split()[-3:])),
            ]
        ],
    )
    _fields = ["page", "received_date", "name_hash", "organization_hash", "description_start", "description_end"]
    _compared = _key.join(_ours, on=["file", "request_id"], how="left", suffix="_ours")
    hand_check = (
        _compared.group_by("file", maintain_order=True)
        .agg(
            pl.len().alias("rows"),
            pl.col("page_ours").is_not_null().sum().alias("found"),
            *[(pl.col(f) == pl.col(f"{f}_ours")).sum().alias(f) for f in _fields],
        )
        .with_columns(pl.sum_horizontal(_fields).alias("fields_right"), (pl.col("rows") * 6).alias("fields_checked"))
    )
    hand_misses = _compared.filter(
        pl.any_horizontal([pl.col(f) != pl.col(f"{f}_ours") for f in _fields]) | pl.col("page_ours").is_null()
    ).select("file", "request_id", *[c for f in _fields for c in (f, f"{f}_ours")])
    print(
        f"hand check: {hand_check['fields_right'].sum()} of {hand_check['fields_checked'].sum()} fields right, "
        f"{hand_check['rows'].sum()} rows"
    )
    with pl.Config(tbl_rows=20, tbl_cols=-1, tbl_width_chars=220):
        print(hand_check)
    hand_check
    return (hand_misses,)


@app.cell
def _(hand_misses, pl):
    with pl.Config(tbl_rows=40, tbl_cols=-1, tbl_width_chars=220):
        print(hand_misses)
    hand_misses
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 7: organizations, merged

    Organization text is typed by requesters, so one firm appears many ways ("Whitestone Associates, Inc.",
    "Whitestone Associates Inc", "WHITESTONE ASSOCIATES"). Two steps merge them:

    1. **Normalize**: lower case, `&` to "and", drop punctuation, a leading "the" and legal suffixes (inc, llc,
       corp, co, ltd, lp, llp, pc, pllc). This alone merges most spellings.
    2. **Crosswalk**: `org_crosswalk.csv` maps 45 remaining variants among the top organizations to one name, with
       the reason for each. We built it from rapidfuzz proposals among the top 400 names, accepted by hand. It merges
       spellings, short forms, typos and acronyms ("erm" = "environmental resources management"). It does **not**
       merge renames or acquisitions (Weaver Boos Consultants became Weaver Consultants Group; both stay), nor
       look-alikes that are different bodies ("oversight project" vs "project on government oversight"). The next
       cell prints the pairs still unsettled: names one spelling apart, or one name the start of another.

    No individuals: a blank organization, words like "self", "individual" or "private citizen", and an
    organization that is the requester's own name all count as "(individual or none)".
    """)
    return


@app.cell
def _(HERE, checked, pl):
    SUFFIXES = r"\b(inc|incorporated|llc|l l c|corp|corporation|co|company|ltd|limited|lp|llp|pc|pllc|pa)\b"
    INDIVIDUAL = (
        r"^(self|individual|private( citizen| individual)?|citizen|personal|none|na|n a|no|not applicable|na na)$"
    )

    def normalized(column: str) -> pl.Expr:
        return (
            pl.col(column)
            .str.to_lowercase()
            .str.replace_all("&", " and ")
            .str.replace_all(r"[^a-z0-9 ]", " ")
            .str.replace_all(SUFFIXES, " ")
            .str.replace(r"^\s*the\s+", "")
            .str.replace_all(r"\s+", " ")
            .str.strip_chars()
        )

    _crosswalk = pl.read_csv(HERE / "org_crosswalk.csv").select("variant", "canonical")
    orgs = (
        checked.select(
            "fiscal_year", "file", normalized("organization").alias("org"), normalized("requester_name").alias("_name")
        )
        .with_columns(
            pl.when((pl.col("org") == "") | pl.col("org").str.contains(INDIVIDUAL) | (pl.col("org") == pl.col("_name")))
            .then(pl.lit("(individual or none)"))
            .otherwise(pl.col("org"))
            .alias("org")
        )
        .join(_crosswalk.rename({"variant": "org"}), on="org", how="left")
        .with_columns(pl.coalesce("canonical", "org").alias("org"))
        .drop("_name", "canonical")
    )
    _before = checked.select(pl.col("organization").str.to_lowercase().str.replace_all(r"\s+", " ")).n_unique()
    print(f"distinct organizations: {_before} as typed (case and spacing ignored), {orgs['org'].n_unique()} merged")
    return (orgs,)


@app.cell
def _(fuzz, orgs, pl):
    _top = (
        orgs.filter(pl.col("org") != "(individual or none)")
        .group_by("org")
        .len()
        .sort("len", descending=True)
        .head(300)["org"]
        .to_list()
    )
    _pairs = []
    for _i, _name in enumerate(_top):
        for _other in _top[_i + 1 :]:
            _score = fuzz.ratio(_name, _other)
            if _score >= 88 or _other.startswith(_name + " ") or _name.startswith(_other + " "):
                _pairs.append({"org": _name, "other": _other, "score": round(_score)})
    unsettled = pl.DataFrame(_pairs, schema={"org": pl.String, "other": pl.String, "score": pl.Int64})
    print(f"{unsettled.height} near-duplicate pairs among the top 300 left after the crosswalk")
    with pl.Config(tbl_rows=60, fmt_str_lengths=50):
        print(unsettled)
    unsettled
    return


@app.cell
def _(OUT_DIR, orgs, pl):
    _top = (
        orgs.filter(pl.col("org") != "(individual or none)")
        .group_by("org")
        .len()
        .sort(["len", "org"], descending=[True, False])
        .head(200)["org"]
    )
    org_by_year = (
        orgs.with_columns(
            pl.when(pl.col("org").is_in(_top.to_list()) | (pl.col("org") == "(individual or none)"))
            .then(pl.col("org"))
            .otherwise(pl.lit("(all other organizations)"))
        )
        .group_by("org", "fiscal_year")
        .len("requests")
        .pivot(on="fiscal_year", index="org", values="requests", sort_columns=True)
        .fill_null(0)
    )
    _years = [c for c in org_by_year.columns if c != "org"]
    org_by_year = org_by_year.with_columns(pl.sum_horizontal(_years).alias("total")).sort(
        ["total", "org"], descending=[True, False]
    )
    org_by_year.write_csv(OUT_DIR / "organizations_by_year.csv")
    with pl.Config(tbl_rows=25, tbl_cols=-1, tbl_width_chars=160, fmt_str_lengths=40):
        print(
            org_by_year.select("org", "total", "2010", "2015", "2018", "2020", "2022", "2024", "2025", "2026").head(25)
        )
    org_by_year
    return


@app.cell
def _(DATA_DIR, checked):
    checked.drop("review_reasons").write_parquet(DATA_DIR / "all_requests_private.parquet")
    print(f"record-level table (with names, not committed): {DATA_DIR / 'all_requests_private.parquet'}")
    return


if __name__ == "__main__":
    app.run()
