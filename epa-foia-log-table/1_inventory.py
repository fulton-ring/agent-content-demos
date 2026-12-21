import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import os
    import re
    import time
    import xml.etree.ElementTree as ET
    from pathlib import Path

    import httpx
    import marimo as mo
    import polars as pl
    import pymupdf
    from bs4 import BeautifulSoup

    return BeautifulSoup, ET, Path, httpx, mo, os, pl, pymupdf, re, time


@app.cell
def _(mo):
    mo.md(r"""
    # 1. What's on EPA's Historic FOIA Logs page, and is it complete?

    EPA publishes the log of FOIA requests it received as one PDF per fiscal year (FY2009 to FY2023), then one per
    quarter (FY2024 onward). Before extracting anything we answer three questions for **every** file:

    1. Which fiscal years are listed, and which are missing?
    2. Is each PDF born-digital (has a text layer) or a scan that would need OCR?
    3. Does each log hold as many requests as EPA told the Department of Justice it received that year?

    Question 3 uses an answer key EPA did not write for this purpose: the **Annual FOIA Report** every agency files
    with DOJ, which EPA publishes as XML. Its "requests received" count is an outside check on each log's row count.
    """)
    return


@app.cell
def _(Path, httpx, os, time):
    # Config comes from the environment; the defaults keep a plain `./run.sh` working.
    LOGS_PAGE = os.environ.get("EPA_FOIA_LOGS_PAGE", "https://www.epa.gov/foia/historic-foia-logs")
    REPORTS_PAGE = os.environ.get("EPA_FOIA_REPORTS_PAGE", "https://www.epa.gov/foia/annual-reports")
    DATA_DIR = Path(os.environ.get("EPA_FOIA_DATA_DIR", "data"))
    OUT_DIR = Path(os.environ.get("EPA_FOIA_OUT_DIR", "outputs"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    client = httpx.Client(headers={"User-Agent": "Mozilla/5.0 (research script)"}, follow_redirects=True, timeout=120)

    def get(url: str) -> bytes:
        """GET with three tries and backoff; raises on the last failure."""
        for attempt in range(3):
            response = client.get(url)
            if response.status_code == 200:
                return response.content
            time.sleep(2**attempt)
        response.raise_for_status()
        raise RuntimeError(f"{url} returned {response.status_code}")

    return DATA_DIR, LOGS_PAGE, OUT_DIR, REPORTS_PAGE, get


@app.cell
def _(mo):
    mo.md(r"""
    ## The list of logs

    We read the page as it is today and take every PDF link. Link text says the period: "Fiscal Year 2019 EPA FOIA
    log" or "2025 3rd Quarter FOIA Log". The oldest files are named by year only (`epa_foia_log_2010.pdf`), so we
    fall back to the year in the file name.
    """)
    return


@app.cell
def _(BeautifulSoup, LOGS_PAGE, get, pl, re):
    soup = BeautifulSoup(get(LOGS_PAGE), "html.parser")
    _links = []
    for a in soup.find_all("a", href=True):
        href = str(a["href"])
        if not href.lower().endswith(".pdf") or "foia" not in href.lower():
            continue
        label = a.get_text(" ", strip=True)
        quarter = re.search(r"(\d)(?:st|nd|rd|th) Quarter", label)
        year = re.search(r"(20\d\d)", label) or re.search(r"(20\d\d)", href.rsplit("/", 1)[-1].replace("fy", "20"))
        assert year, f"no year in {label!r} {href}"
        _links.append(
            {
                "fiscal_year": int(year.group(1)),
                "quarter": int(quarter.group(1)) if quarter else None,
                "label": label,
                "url": href if href.startswith("http") else "https://www.epa.gov" + href,
            }
        )
    logs = pl.DataFrame(_links).unique("url").sort(["fiscal_year", "quarter"])
    print(f"{logs.height} log PDFs listed")
    logs
    return (logs,)


@app.cell
def _(logs, mo):
    listed_years = set(logs["fiscal_year"].to_list())
    missing_years = [y for y in range(min(listed_years), max(listed_years) + 1) if y not in listed_years]
    print(f"Fiscal years listed: {min(listed_years)}-{max(listed_years)}; missing: {missing_years}")
    mo.md(
        f"**{logs.height} PDFs** cover FY{min(listed_years)} to FY{max(listed_years)}."
        f" Missing years: **{missing_years}**."
    )
    return (missing_years,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Download and open every PDF

    Files are downloaded once into `data/` (git-ignored; the repo is public and stores no copies). For each we record
    the page count, whether page 1 has a text layer (no text means a scan), what software made it, and the total
    the log prints on its last page, when it prints one.
    """)
    return


@app.cell
def _(DATA_DIR, get, logs, pl, pymupdf, re):
    _rows = []
    for log in logs.iter_rows(named=True):
        path = DATA_DIR / log["url"].rsplit("/", 1)[-1]
        if not path.exists():
            path.write_bytes(get(log["url"]))
        doc = pymupdf.open(path)
        first_text = doc[0].get_text()
        printed = re.search(r"Total No of\s+(?:Cases|Requests)\s*:\s*([\d,]+)", doc[-1].get_text())
        _rows.append(
            {
                "fiscal_year": log["fiscal_year"],
                "quarter": log["quarter"],
                "file": path.name,
                "mb": round(path.stat().st_size / 1e6, 1),
                "pages": len(doc),
                "text_layer": len(first_text.strip()) > 200,
                "made_by": (doc.metadata or {}).get("producer") or "(blank)",
                "printed_total": int(printed.group(1).replace(",", "")) if printed else None,
            }
        )
    files = pl.DataFrame(_rows)
    print(f"{files['pages'].sum()} pages; {files.filter(~pl.col('text_layer')).height} files without a text layer")
    files
    return (files,)


@app.cell
def _(mo):
    mo.md(r"""
    ## The outside answer key: EPA's Annual FOIA Reports

    Each annual report XML (DOJ's NIEM format) has a `ProcessedRequestSection` with one `ProcessingStatistics` block
    per component and one for the whole agency (organization `ORG0`). We take the agency-wide
    `ProcessingStatisticsReceivedQuantity`: the number of FOIA requests EPA says it received that fiscal year.
    """)
    return


@app.cell
def _(BeautifulSoup, ET, REPORTS_PAGE, get, pl, re):
    def attr_ending(element: ET.Element, suffix: str) -> str:
        return next(v for k, v in element.attrib.items() if k.endswith(suffix))

    _soup = BeautifulSoup(get(REPORTS_PAGE), "html.parser")
    _xml_urls = sorted(
        {
            "https://www.epa.gov" + str(a["href"]) if str(a["href"]).startswith("/") else str(a["href"])
            for a in _soup.find_all("a", href=True)
            if str(a["href"]).lower().endswith(".xml")
        }
    )
    _received = []
    for _url in _xml_urls:
        root = ET.fromstring(get(_url))
        # FY2010's report leaves the year field empty; its file name (epafy10.xml) says it.
        _from_name = re.search(r"fy(\d\d)\.xml$", _url)
        fiscal_year = int(root.findtext(".//{*}DocumentFiscalYearDate") or 0) or (
            2000 + int(_from_name.group(1)) if _from_name else 0
        )
        if fiscal_year < 2009:  # the logs start in FY2009; FY2007-08 reports use an older schema
            continue
        section = root.find(".//{*}ProcessedRequestSection")
        assert section is not None, f"no ProcessedRequestSection in {_url}"
        by_component = {
            attr_ending(s, "}id"): int(s.findtext("{*}ProcessingStatisticsReceivedQuantity") or -1)
            for s in section.findall("{*}ProcessingStatistics")
        }
        org_of = {
            attr_ending(a.find("{*}ComponentDataReference"), "}ref"): attr_ending(
                a.find("{*}OrganizationReference"), "}ref"
            )
            for a in section.findall("{*}ProcessingStatisticsOrganizationAssociation")
        }
        agency = [n for c, n in by_component.items() if org_of.get(c) == "ORG0"]
        assert len(agency) == 1 and agency[0] >= 0, f"no agency-wide received count in {_url}"
        _received.append({"fiscal_year": fiscal_year, "reported_received": agency[0]})
    reported = pl.DataFrame(_received).unique("fiscal_year").sort("fiscal_year")
    print(f"{reported.height} annual reports read: FY{reported['fiscal_year'].min()}-FY{reported['fiscal_year'].max()}")
    reported
    return (reported,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Log totals against what EPA reported

    Per fiscal year we add up the printed totals of that year's files (quarters summed) and compare with the
    annual report. A printed total is EPA's own count of the rows in that PDF, so a match here says the log is
    complete; it does not yet say we can extract the rows. That's notebook 2. Years whose PDFs print no total get
    their row count in notebook 2 or, for the full run, later.
    """)
    return


@app.cell
def _(OUT_DIR, files, missing_years, pl, reported):
    by_year = (
        files.group_by("fiscal_year")
        .agg(
            pl.len().alias("files"),
            pl.col("pages").sum(),
            pl.col("text_layer").all(),
            # A year's printed total is known only if every file in it prints one.
            pl.when(pl.col("printed_total").is_null().any())
            .then(None)
            .otherwise(pl.col("printed_total").sum())
            .alias("printed_total"),
            pl.col("printed_total").is_null().sum().alias("files_without_total"),
        )
        .join(reported, on="fiscal_year", how="full", coalesce=True)
        .filter(pl.col("fiscal_year") >= 2009)
        .sort("fiscal_year")
        .with_columns(
            pl.when(pl.col("files_without_total") == 0)
            .then((pl.col("printed_total") / pl.col("reported_received")).round(3))
            .alias("printed_vs_reported"),
            pl.col("fiscal_year").is_in(missing_years).alias("log_missing"),
        )
    )
    files.write_csv(OUT_DIR / "inventory_files.csv")
    by_year.write_csv(OUT_DIR / "inventory_by_year.csv")
    print(by_year)
    by_year
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## What this shows

    - Read the table above: `log_missing` marks years with an annual report but no log on the page.
      For those years the requests happened, but nobody can see what was asked.
    - `text_layer` is the OCR question. If every row is `true`, no year needs OCR; extraction is a table problem.
    - `printed_vs_reported` near 1.0 means the log covers the year. A ratio well below 1.0 means the log leaves
      requests out, and the combined table would undercount that year.

    The README quotes these numbers from the last run (`outputs/inventory_by_year.csv`).
    """)
    return


if __name__ == "__main__":
    app.run()
