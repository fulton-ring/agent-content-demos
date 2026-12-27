import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Can FEMA's removed list of pending disaster declaration requests be rebuilt?

    Issue [#375](https://github.com/fulton-ring/agent-content-demos/issues/375). Until October 29, 2026, FEMA's
    Daily Operations Briefing carried a table called **Declaration Requests in Process**: every request for a
    federal disaster or emergency declaration still waiting on the President, with the date it was filed. From
    October 30 the table is gone. This notebook asks three things:

    1. **How many briefings from 2012 to October 29, 2026 can still be downloaded, and from where?**
    2. **Can the table be read out of them accurately?** Scored against an answer key keyed by hand from the
       page images.
    3. **Joined to OpenFEMA's declarations and turndowns, what does the rebuilt list say about wait times, and
       does it reproduce POLITICO's 89% and 23% approval figures?**

    Read top to bottom. Each step says why it's there; the results come from the cells, not from typed-in tables.
    """)
    return


@app.cell
def _():
    import asyncio
    import csv
    import datetime as dt
    import io
    import json
    import os
    import random
    import re
    import threading
    import time
    import urllib.parse
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    import marimo as mo
    import pandas as pd
    import pypdfium2 as pdfium
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent
    from pydantic_ai.messages import ModelResponse
    from pydantic_ai.models.openrouter import OpenRouterModelSettings

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("FEMA_PENDING_OUTPUT_DIR", HERE / "output"))  # downloads, not committed
    ANSWERS = HERE / "answers"  # model answers, committed so a rerun needs no key and no money
    RESULTS = HERE / "results"
    LAST_TABLE = dt.date(2026, 10, 29)  # the last briefing with the table (POLITICO, Nov 5, 2026)
    FIRST_DAY = dt.date(2012, 1, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    return (
        ANSWERS,
        HERE,
        Agent,
        BaseModel,
        FIRST_DAY,
        Field,
        LAST_TABLE,
        ModelResponse,
        OUT,
        OpenRouterModelSettings,
        RESULTS,
        ThreadPoolExecutor,
        asyncio,
        csv,
        dt,
        io,
        json,
        mo,
        pd,
        pdfium,
        random,
        re,
        threading,
        time,
        urllib,
    )


@app.cell
def _(OUT, time, urllib):
    def get(url: str, attempts: int = 4, timeout: int = 120) -> bytes:
        """GET a URL with a few retries; raise on the last failure."""
        for attempt in range(attempts):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "fema-pending-declarations spike"})
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    return response.read()
            except OSError as e:
                if attempt == attempts - 1:
                    raise RuntimeError(f"couldn't download {url}: {e}") from e
                time.sleep(5 * (attempt + 1))
        raise AssertionError("unreachable")

    def cached(url: str, name: str) -> bytes:
        """Download once into output/."""
        path = OUT / name
        if not path.exists():
            path.write_bytes(get(url))
        return path.read_bytes()

    return cached, get


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1. Where the briefings are

    FEMA's National Watch Center emailed the briefing every morning through GovDelivery. Each email linked a PDF
    at `content.govdelivery.com/attachments/USDHSFEMA/<date>/file_attachments/<id>/<name>.pdf`, and those links
    still work. FEMA never published an index of them, and the `<id>` can't be guessed, so a briefing can be
    fetched from GovDelivery only if someone wrote its link down. Four places did:

    - **The Wayback Machine's index** of GovDelivery attachments (any FEMA attachment whose name has "brief" in it).
    - **The Data Liberation Project's** [email-to-RSS feed](https://github.com/data-liberation-project/fema-daily-ops-email-to-rss),
      which has logged every briefing email's link since September 29, 2022.
    - **disastercenter.com**, which has kept its own copy of nearly every briefing since 2013, listed on one page a year.
    - **disasterdata.io**, which has archived each briefing since July 2026 and runs its own
      [Declaration Tracker](https://disasterdata.io/declaration-tracker) on them.

    The worker that built this couldn't open web.archive.org or disastercenter.com directly, so those two lists were
    collected with a browser by [`collect_sources.py`](collect_sources.py) on 2026-12-27 and saved in `sources/`.
    The other two are fetched here.
    """)
    return


@app.cell
def _(FIRST_DAY, HERE, LAST_TABLE, cached, csv, dt, io, pd, re, urllib):
    def briefing_date(url: str) -> dt.date | None:
        """The briefing's own date, from its file name (MM-DD-YYYY or YYYYMMDD); None if the name has no date."""
        name = urllib.parse.unquote(url.rsplit("/", 1)[-1]).replace("+", " ")
        if m := re.search(r"(\d{1,2})[-_. ](\d{1,2})[-_. ](\d{4})", name):
            month, day, year = int(m[1]), int(m[2]), int(m[3])
        elif m := re.search(r"(20\d\d)(\d\d)(\d\d)", name):
            year, month, day = int(m[1]), int(m[2]), int(m[3])
        else:
            return None
        try:
            return dt.date(year, month, day)
        except ValueError:
            return None

    def is_briefing(url: str) -> bool:
        name = urllib.parse.unquote(url).replace("+", " ").lower()
        return "daily ops" in name or "daily operations" in name or "dailyops" in name

    _rows = []
    for _path in sorted((HERE / "sources").glob("wayback_*.csv")):
        for _r in csv.DictReader(_path.open()):
            if _r["statuscode"] == "200" and is_briefing(_r["original"]):
                _url = re.sub(r"^https?://content\.govdelivery\.com(:80)?", "https://content.govdelivery.com", _r["original"])
                _rows.append({"source": "Wayback index", "url": _url, "date": briefing_date(_url)})
    for _path in sorted((HERE / "sources").glob("disastercenter_*.csv")):
        for _r in csv.DictReader(_path.open()):
            if _r["head_status"] == "200" and is_briefing(_r["url"]):
                _rows.append({"source": "disastercenter.com", "url": _r["url"], "date": briefing_date(_r["url"])})
    _dlp = cached(
        "https://raw.githubusercontent.com/data-liberation-project/fema-daily-ops-email-to-rss/main/output/history.csv",
        "dlp_history.csv",
    )
    for _r in csv.DictReader(io.StringIO(_dlp.decode())):
        _rows.append({"source": "Data Liberation Project", "url": _r["entry_link"].strip(), "date": briefing_date(_r["entry_link"])})
    _sitemap = cached("https://disasterdata.io/ops-briefings/sitemap.xml", "disasterdata_sitemap.xml").decode()
    for _d in re.findall(r"/ops-briefings/(\d{4}-\d\d-\d\d)<", _sitemap):
        _rows.append({"source": "disasterdata.io", "url": f"https://disasterdata.io/archive/ops-briefings/{_d}.pdf", "date": dt.date.fromisoformat(_d)})

    copies = pd.DataFrame(_rows).dropna(subset=["date"])
    copies = copies[(copies.date >= FIRST_DAY) & (copies.date <= LAST_TABLE)].drop_duplicates(["source", "date"])
    copies["year"] = [d.year for d in copies.date]
    copies["govdelivery"] = copies.url.str.contains("govdelivery")
    return briefing_date, copies


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Count the briefing dates each source has, by year, against the number of days in the year (FEMA issued one
    a day, weekends included). The last column is the union: dates with at least one copy anywhere. The
    disastercenter.com counts are only links that answered HEAD with a PDF on 2026-12-27.
    """)
    return


@app.cell
def _(FIRST_DAY, LAST_TABLE, RESULTS, copies, dt, pd):
    _days = {
        y: ((min(LAST_TABLE, dt.date(y, 12, 31)) - max(FIRST_DAY, dt.date(y, 1, 1))).days + 1)
        for y in range(FIRST_DAY.year, LAST_TABLE.year + 1)
    }
    coverage = copies.pivot_table(index="year", columns="source", values="date", aggfunc="nunique").fillna(0).astype(int)
    coverage["GovDelivery link known"] = copies[copies.govdelivery].groupby("year").date.nunique()
    coverage["any copy"] = copies.groupby("year").date.nunique()
    coverage.insert(0, "days", pd.Series(_days))
    coverage = coverage.fillna(0).astype(int)
    coverage.loc["all"] = coverage.sum()
    coverage["share with a copy"] = (coverage["any copy"] / coverage["days"]).map("{:.0%}".format)
    coverage.to_csv(RESULTS / "coverage_by_year.csv")
    coverage
    return (coverage,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2. Reading the table out of the briefings

    This run reads every briefing whose GovDelivery link is known (the Data Liberation Project's log and the Wayback
    index), because GovDelivery is the copy FEMA itself sent. That covers September 29, 2022 to October 29, 2026
    nearly every day, plus about 100 scattered days in 2012 and 2013. The disastercenter.com copies would carry the
    rebuild back to 2013 but couldn't be downloaded from the machine this ran on (see the README).

    Step one needs no model: the table is born-digital text, so we find the page whose text layer says
    "Requests in Process" and keep that page's text. The PDF is then deleted; only the page text is kept in
    `output/pages/`.
    """)
    return


@app.cell
def _(ANSWERS, OUT, ThreadPoolExecutor, copies, get, json, pdfium, re, threading):
    TABLE_TITLE = re.compile(r"Requests\s+in\s+(Process|Progress)", re.I)
    PDFIUM = threading.Lock()  # PDFium isn't thread-safe; downloads run in threads

    def table_pages(date: str, url: str) -> dict:
        """The text of every page whose text layer names the table, cached in output/pages/."""
        saved = OUT / "pages" / f"{date}.json"
        if saved.exists():
            return json.loads(saved.read_text())
        try:
            data = get(url)
        except RuntimeError as e:
            result = {"date": date, "url": url, "downloaded": False, "error": str(e)[:200], "pages": []}
        else:
            with PDFIUM:
                pdf = pdfium.PdfDocument(data)
                texts = [(i + 1, pdf[i].get_textpage().get_text_range()) for i in range(len(pdf))]
                pdf.close()
            pages = [{"page": n, "text": t} for n, t in texts if TABLE_TITLE.search(t)]
            result = {"date": date, "url": url, "downloaded": True, "page_count": len(texts), "pages": pages}
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(result))
        return result

    # One GovDelivery link per date; the Data Liberation Project's when there are two.
    to_read = (
        copies[copies.govdelivery]
        .sort_values("source")
        .drop_duplicates("date")
        .sort_values("date")[["date", "url", "source"]]
        .reset_index(drop=True)
    )
    _need = [r for r in to_read.itertuples() if not (ANSWERS / "briefings" / f"{r.date}.json").exists()]
    with ThreadPoolExecutor(6) as _pool:
        _pages = list(_pool.map(lambda r: table_pages(str(r.date), r.url), _need))
    page_text = {p["date"]: p for p in _pages}
    print(f"{len(to_read)} briefings to read; {len(_need)} downloaded this run")
    return page_text, to_read


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Step two hands that page text to a model with a fixed schema: one row per request, with the requester as
    printed, the declaration type, whether it's an appeal, the request date as printed, and any status printed
    on the row ("APPROVED", "Declared April 4, 2014"). The layout changed at least three times between 2012 and
    2026 (2012-2016 a four-column grid with approvals listed under the pending rows, 2017-2021 the same with IA/PA/HM
    marks, 2022 on a list titled with its count), and a model copes with that without a parser per layout.
    The model is Claude Haiku 5.5 through OpenRouter, temperature 0. Answers are saved in `answers/briefings/`.
    """)
    return


@app.cell
def _(BaseModel, Field):
    class Request(BaseModel):
        requester: str = Field(description="State, territory or tribe exactly as the row prints it, e.g. 'OH', 'CRST*', 'Burns Paiute Tribe'")
        incident: str = Field(description="The incident description, without the requester, type or date")
        declaration_type: str = Field(description="'DR' (major disaster) or 'EM' (emergency) as printed; '' if the row prints neither")
        appeal: bool = Field(description="True if the row says Appeal")
        requested: str = Field(description="The request date exactly as printed, e.g. 'Aug 17' or 'December 6, 2012'. If an amended date is also printed, the first (original) date")
        status: str = Field(description="Any outcome printed on the row, e.g. 'APPROVED', 'Declared April 4, 2014', 'Denied'; '' if none")

    class RequestsTable(BaseModel):
        table_found: bool = Field(description="False if these pages don't hold the Declaration Requests in Process table")
        printed_count: int | None = Field(description="The number of requests in process the table prints (in its title or count cell), or null")
        footnotes: list[str] = Field(description="Footnotes that expand abbreviations, e.g. '*Cheyenne River Sioux Tribe'")
        rows: list[Request] = Field(description="Every row of the table, in order, including rows marked approved or denied")

    INSTRUCTIONS = (
        "These are pages from a FEMA Daily Operations Briefing. Read the 'Declaration Requests in Process' table "
        "and return every row in it, in order: pending requests and any rows the table marks approved, declared "
        "or denied. Don't include FMAG requests, declaration amendments, or requests described only in other "
        "slides. Copy values as printed; don't add a year the page doesn't print."
    )
    return INSTRUCTIONS, RequestsTable


@app.cell
def _(ANSWERS, Agent, ModelResponse, OpenRouterModelSettings, asyncio, json, time):
    MODEL = "openrouter:anthropic/claude-haiku-5.5"
    SETTINGS = OpenRouterModelSettings(temperature=0, max_tokens=8000, openrouter_usage={"include": True})

    async def ask(output_type: type, instructions: str, prompt: str, saved, slots: asyncio.Semaphore) -> dict:
        """One typed model call, or the answer an earlier run saved. A call that fails four times is saved as an
        error to report, not raised. Adapted from fema-nrc-extraction-accuracy/common.py."""
        if saved.exists():
            return json.loads(saved.read_text())
        agent = Agent(MODEL, output_type=output_type, instructions=instructions, retries=2)
        spent = {"usd": 0.0, "seconds": 0.0, "failed_attempts": 0, "error": ""}
        answer = {"output": None, **spent}
        async with slots:
            for attempt in range(4):
                t0 = time.time()
                try:
                    result = await agent.run(prompt, model_settings=SETTINGS)
                except Exception as e:  # rate limits, network errors, output that failed the schema
                    spent["seconds"] += time.time() - t0
                    spent["failed_attempts"] += 1
                    spent["error"] = f"{type(e).__name__}: {e!s:.200}"
                    await asyncio.sleep(10 * (attempt + 1))
                    answer = {"output": None, **spent}
                    continue
                spent["seconds"] += time.time() - t0
                spent["usd"] += sum(
                    float((m.provider_details or {}).get("cost") or 0)
                    for m in result.new_messages()
                    if isinstance(m, ModelResponse)
                )
                answer = {"output": result.output.model_dump(mode="json"), **spent, "error": ""}
                break
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(answer, indent=1))
        return answer

    return (ask,)


@app.cell
async def _(ANSWERS, INSTRUCTIONS, RequestsTable, ask, asyncio, json, page_text, to_read):
    async def read_all() -> dict[str, dict]:
        slots = asyncio.Semaphore(8)
        jobs = {}
        for r in to_read.itertuples():
            saved = ANSWERS / "briefings" / f"{r.date}.json"
            if saved.exists():
                jobs[str(r.date)] = asyncio.sleep(0, json.loads(saved.read_text()))
                continue
            pages = page_text[str(r.date)]
            if not pages["downloaded"] or not pages["pages"]:
                saved.parent.mkdir(parents=True, exist_ok=True)
                missing = "download failed" if not pages["downloaded"] else "no page names the table"
                saved.write_text(json.dumps({"output": None, "usd": 0.0, "seconds": 0.0, "failed_attempts": 0, "error": missing}))
                jobs[str(r.date)] = asyncio.sleep(0, json.loads(saved.read_text()))
                continue
            text = "\n\n".join(f"--- page {p['page']} ---\n{p['text']}" for p in pages["pages"])
            jobs[str(r.date)] = ask(RequestsTable, INSTRUCTIONS, text, saved, slots)
        done = await asyncio.gather(*jobs.values())
        return dict(zip(jobs, done, strict=True))

    answers = await read_all()
    _cost = sum(a["usd"] for a in answers.values())
    _errors = {}
    for _a in answers.values():
        if _a["error"]:
            _errors[_a["error"][:40]] = _errors.get(_a["error"][:40], 0) + 1
    print(f"{len(answers)} briefings, model cost ${_cost:.2f}; not read: {_errors}")
    return (answers,)


if __name__ == "__main__":
    app.run()
