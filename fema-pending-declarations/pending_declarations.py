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
    - **disastercenter.com**, which has kept its own copy of nearly every briefing since 2013, listed on one page
      a year.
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
                _url = re.sub(
                    r"^https?://content\.govdelivery\.com(:80)?", "https://content.govdelivery.com", _r["original"]
                )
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
        _rows.append(
            {
                "source": "Data Liberation Project",
                "url": _r["entry_link"].strip(),
                "date": briefing_date(_r["entry_link"]),
            }
        )
    _sitemap = cached("https://disasterdata.io/ops-briefings/sitemap.xml", "disasterdata_sitemap.xml").decode()
    for _d in re.findall(r"/ops-briefings/(\d{4}-\d\d-\d\d)<", _sitemap):
        _rows.append(
            {
                "source": "disasterdata.io",
                "url": f"https://disasterdata.io/archive/ops-briefings/{_d}.pdf",
                "date": dt.date.fromisoformat(_d),
            }
        )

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
    coverage = (
        copies.pivot_table(index="year", columns="source", values="date", aggfunc="nunique").fillna(0).astype(int)
    )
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
        requester: str = Field(
            description="State, territory or tribe exactly as the row prints it, "
            "e.g. 'OH', 'CRST*', 'Burns Paiute Tribe'"
        )
        incident: str = Field(description="The incident description, without the requester, type or date")
        declaration_type: str = Field(
            description="'DR' (major disaster) or 'EM' (emergency) as printed; '' if the row prints neither"
        )
        appeal: bool = Field(description="True if the row says Appeal")
        requested: str = Field(
            description="The request date exactly as printed, e.g. 'Aug 17' or 'December 6, 2012'. "
            "If an amended date is also printed, the first (original) date"
        )
        status: str = Field(
            description="Any outcome printed on the row, e.g. 'APPROVED', 'Declared April 4, 2014', 'Denied'; "
            "'' if none"
        )

    class RequestsTable(BaseModel):
        table_found: bool = Field(
            description="False if these pages don't hold the Declaration Requests in Process table"
        )
        printed_count: int | None = Field(
            description="The number of requests in process the table prints (in its title or count cell), or null"
        )
        footnotes: list[str] = Field(
            description="Footnotes that expand abbreviations, e.g. '*Cheyenne River Sioux Tribe'"
        )
        rows: list[Request] = Field(
            description="Every row of the table, in order, including rows marked approved or denied"
        )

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
                saved.write_text(
                    json.dumps({"output": None, "usd": 0.0, "seconds": 0.0, "failed_attempts": 0, "error": missing})
                )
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


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Turn each answer into rows with real dates. From 2022 the table prints the request date without a year
    ("Jul 3"), so the year is the briefing's, or the year before when that would put the request after the
    briefing (Ohio's July 3, 2023 train derailment request was still listed in 2024). A row whose status says
    approved, declared or denied is marked so; those rows are decisions reported that day, not pending requests.
    """)
    return


@app.cell
def _(answers, dt, pd, re):
    MONTHS = {
        m: i + 1
        for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])
    }

    def request_date(printed: str, briefing: dt.date) -> dt.date | None:
        """A printed request date ('Aug 17', 'December 6, 2012', 'Jul 3, 2023') as a date.

        Uses the briefing's year when none is printed."""
        m = re.search(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?", printed)
        if not m or m[1].lower() not in MONTHS:
            return None
        year = int(m[3]) if m[3] else briefing.year
        try:
            day = dt.date(year, MONTHS[m[1].lower()], int(m[2]))
        except ValueError:
            return None
        if not m[3] and day > briefing + dt.timedelta(days=1):
            day = day.replace(year=year - 1)
        return day

    def requester_code(printed: str) -> str:
        """The requester without footnote marks: 'SCA1' -> 'SCA', '*SToF' -> 'STOF', 'MT/*RBIR' -> 'MT/RBIR'.
        Two-letter codes and tribe abbreviations are upper-cased so the same requester groups together."""
        code = re.sub(r"[\d¹²³†]+$", "", printed.replace("*", "").strip()).strip()
        return code.upper() if len(code) <= 12 else code

    def outcome(status: str) -> str:
        status = status.lower()
        if re.search(r"approv|declared", status):
            return "approved"
        if re.search(r"deni|turn", status):
            return "denied"
        return ""

    _rows = []
    for _date, _a in answers.items():
        if not _a["output"]:
            continue
        _briefing = dt.date.fromisoformat(_date)
        for _r in _a["output"]["rows"]:
            _rows.append(
                {
                    "briefing": _briefing,
                    "requester": requester_code(_r["requester"]),
                    "type": _r["declaration_type"].upper().strip(),
                    "appeal": _r["appeal"],
                    "requested": request_date(_r["requested"], _briefing),
                    "outcome": outcome(_r["status"]),
                    "incident": _r["incident"],
                }
            )
    rows = pd.DataFrame(_rows)
    print(
        f"{len(rows)} rows from {rows.briefing.nunique()} briefings; "
        f"{rows.requested.isna().sum()} rows with no readable date"
    )
    return requester_code, rows


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### Checking the extraction against the answer key

    The answer key ([`answer_key.json`](answer_key.json)) holds every row of the table in 28 briefings: two each
    from 2012, 2013 and 2022, and three a year from 2023 to 2026, drawn with `random.Random(375)` from the
    briefings read here, plus two a year from 2014 to 2018 drawn with `random.Random(386)` from the briefings
    with a table page (so the 2017-2018 layout with IA/PA/HM columns is in it; the schema doesn't read those
    marks). It was keyed by eye from the rendered page images, not from the text layer the model read. A key
    row counts as found when the extraction has a row on the same briefing with the same requester
    and request date; then we check its type, appeal flag and printed outcome.
    """)
    return


@app.cell
def _(HERE, RESULTS, answers, dt, json, pd, random, requester_code, rows, to_read):
    _years = {2012: 2, 2013: 2, 2022: 2, 2023: 3, 2024: 3, 2025: 3, 2026: 3}
    _rng = random.Random(375)
    # The pool the sample was drawn from: the Wayback links for 2012-2013, the Data Liberation Project's from 2022.
    _pool = to_read[(to_read.source == "Data Liberation Project") | (to_read.source == "Wayback index")]
    _pool = _pool[[(d.year <= 2013) == (s == "Wayback index") for d, s in zip(_pool.date, _pool.source, strict=True)]]
    _by_year = {y: sorted(str(d) for d in _pool.date if d.year == y) for y in _years}
    sample = [d for y in sorted(_years) for d in sorted(_rng.sample(_by_year[y], _years[y]))]
    # Issue #386 added two a year for 2014-2018, drawn from the Wayback briefings that have a table page.
    _rng = random.Random(386)
    for _y in range(2014, 2019):
        _pool = sorted(d for d, a in answers.items() if d.startswith(str(_y)) and a["output"])
        sample += sorted(_rng.sample(_pool, 2))
    key = json.loads((HERE / "answer_key.json").read_text())
    assert sorted(sample) == sorted(k for k in key if k != "_about"), "the answer key isn't for this sample"

    def same_requester(a: str, b: str) -> bool:
        a, b = (x.upper().replace(" ", "") for x in (a, b))
        return a == b or (len(min(a, b, key=len)) > 4 and (a in b or b in a))

    _scores = []
    for _d in sample:
        _k = key[_d]
        _got = rows[rows.briefing == dt.date.fromisoformat(_d)]
        _out = answers[_d]["output"]
        _found = type_ok = appeal_ok = outcome_ok = 0
        _used = set()
        for _req, _type, _appeal, _when, _outcome in _k["rows"]:
            _match = [
                i
                for i, r in _got.iterrows()
                if i not in _used
                and r.requested == dt.date.fromisoformat(_when)
                and same_requester(requester_code(_req), r.requester)
            ]
            if not _match:
                continue
            _r = _got.loc[_match[0]]
            _used.add(_match[0])
            _found += 1
            type_ok += _r.type == _type
            appeal_ok += bool(_r.appeal) == _appeal
            outcome_ok += _r.outcome == _outcome
        _scores.append(
            {
                "briefing": _d,
                "table in key": _k["table"],
                "table found": bool(_out and _out["table_found"] and len(_got) > 0),
                "printed count right": (_out or {}).get("printed_count") == _k["printed_count"],
                "key rows": len(_k["rows"]),
                "found": _found,
                "extra rows": len(_got) - len(_used),
                "type right": type_ok,
                "appeal right": appeal_ok,
                "outcome right": outcome_ok,
            }
        )
    scores = pd.DataFrame(_scores)
    scores.to_csv(RESULTS / "extraction_scores.csv", index=False)
    _t = scores.sum(numeric_only=True)
    extraction_summary = {
        "briefings": len(scores),
        "key rows": int(_t["key rows"]),
        "found": int(_t["found"]),
        "extra rows": int(_t["extra rows"]),
        "type right": int(_t["type right"]),
        "appeal right": int(_t["appeal right"]),
        "outcome right": int(_t["outcome right"]),
        "printed count right": int(scores["printed count right"].sum()),
        "briefings exactly right": int(
            (
                (scores.found == scores["key rows"])
                & (scores["extra rows"] == 0)
                & (scores["type right"] == scores.found)
                & (scores["appeal right"] == scores.found)
            ).sum()
        ),
    }
    (RESULTS / "extraction_summary.json").write_text(json.dumps(extraction_summary, indent=1))
    print(extraction_summary)
    scores
    return (extraction_summary,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3. From daily rows to requests, and joined to OpenFEMA

    A request shows up on many briefings in a row. Group the rows into one **request** per requester, type,
    appeal flag and request date, and keep the first and last briefing that listed it. A request still listed on
    October 29, 2026 was pending when FEMA removed the table.
    """)
    return


@app.cell
def _(LAST_TABLE, RESULTS, pd, rows, to_read):
    _pending = rows[rows.requested.notna()]
    requests = (
        _pending.groupby(["requester", "type", "appeal", "requested"])
        .agg(
            first_listed=("briefing", "min"),
            last_listed=("briefing", "max"),
            briefings=("briefing", "nunique"),
            marked=("outcome", lambda x: next((v for v in x if v), "")),
            incident=("incident", "first"),
        )
        .reset_index()
        .sort_values(["requester", "type", "appeal", "requested"])
    )
    # FEMA sometimes reprinted a request's date a day or two off (Alaska's Aug 2, 2023 flooding request became
    # Aug 1 on Aug 19). Two groups for the same requester, type and appeal flag whose dates are within 7 days and
    # whose listings follow one another without overlapping are one request; overlapping ones are two requests.
    _keep = []
    for _r in requests.to_dict("records"):
        _prev = _keep[-1] if _keep else None
        _same = _prev and all(_prev[c] == _r[c] for c in ("requester", "type", "appeal"))
        if (
            _same
            and (_r["requested"] - _prev["requested"]).days <= 7
            and (_r["first_listed"] > _prev["last_listed"] or _prev["first_listed"] > _r["last_listed"])
        ):
            _prev["first_listed"] = min(_prev["first_listed"], _r["first_listed"])
            _prev["last_listed"] = max(_prev["last_listed"], _r["last_listed"])
            _prev["briefings"] += _r["briefings"]
            _prev["marked"] = _prev["marked"] or _r["marked"]
            continue
        _keep.append(dict(_r))
    print(f"{len(requests) - len(_keep)} groups merged into the request they continue")
    requests = pd.DataFrame(_keep)
    _read = sorted(to_read.date)
    _next = {d: n for d, n in zip(_read, _read[1:] + [None], strict=True)}
    requests["dropped_off"] = requests.last_listed.map(_next)
    requests["pending_at_removal"] = requests.last_listed == LAST_TABLE
    requests.to_csv(RESULTS / "requests.csv", index=False)
    print(f"{len(requests)} requests; {requests.pending_at_removal.sum()} still listed on {LAST_TABLE}")
    return (requests,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    OpenFEMA publishes decided requests in two datasets: **Disaster Declarations Summaries** (declarations, one
    row per county, each with a `declarationRequestDate`) and **Declaration Denials** (turndowns, with the request
    date and the decision date). Neither lists a request that is still waiting or that was withdrawn. Download
    both (about a minute).
    """)
    return


@app.cell
def _(OUT, get, json, pd):
    def openfema(entity: str, version: str, fields: str, name: str) -> pd.DataFrame:
        """Every row of an OpenFEMA dataset (selected fields), 10,000 at a time, cached in output/."""
        path = OUT / f"{name}.json"
        if not path.exists():
            records = []
            for page in range(50):  # DDS has about 70,000 rows; 50 pages is a hard cap
                url = (
                    f"https://www.fema.gov/api/open/{version}/{entity}?$select={fields}"
                    f"&$top=10000&$skip={page * 10000}&$orderby=id"
                )
                batch = json.loads(get(url))[entity]
                records += batch
                if len(batch) < 10000:
                    break
            else:
                raise RuntimeError(f"{entity} has more than 500,000 rows")
            path.write_text(json.dumps(records))
        return pd.DataFrame(json.loads(path.read_text()))

    _dds = openfema(
        "DisasterDeclarationsSummaries",
        "v2",
        "disasterNumber,state,declarationType,declarationDate,declarationRequestDate,incidentType,declarationTitle,tribalRequest,id",
        "openfema_declarations",
    )
    declarations = _dds.drop_duplicates("disasterNumber").copy()
    for _c in ["declarationDate", "declarationRequestDate"]:
        declarations[_c] = pd.to_datetime(declarations[_c], errors="coerce").dt.date
    _den = openfema(
        "DeclarationDenials",
        "v1",
        "stateAbbreviation,declarationRequestType,declarationRequestDate,requestStatusDate,currentRequestStatus,tribalRequest,requestedIncidentTypes,incidentName,id",
        "openfema_denials",
    )
    denials = _den.copy()
    denials["type"] = denials.declarationRequestType.map({"Major Disaster": "DR", "Emergency": "EM"})
    for _c in ["declarationRequestDate", "requestStatusDate"]:
        denials[_c] = pd.to_datetime(denials[_c], errors="coerce").dt.date
    print(f"{len(declarations)} declarations, {len(denials)} turndowns")
    return declarations, denials


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Match each state or territory request to OpenFEMA. First by request date: a declaration or turndown for the
    same state and type whose request date is within three days of the briefing's. Appeals are matched by
    decision date instead, because OpenFEMA keeps one record per request and overwrites its date when an appeal
    is decided: the first declaration or turndown for that state and type decided on or after the appeal date
    and within 30 days of the request leaving the list. Tribal requests are left out of the join (OpenFEMA files
    them under a state, and the briefing's abbreviations would need a lookup table); they are counted separately.
    """)
    return


@app.cell
def _(RESULTS, declarations, denials, dt, pd, requests):
    STATES = set(
        "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
        "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR VI GU AS MP".split()
    )
    ALIASES = {"CNMI": "MP", "USVI": "VI", "INDIANA": "IN"}
    _decl = declarations[declarations.tribalRequest != True]  # noqa: E712
    _den = denials[denials.tribalRequest != True]  # noqa: E712

    def match(r: pd.Series) -> tuple[str, dt.date | None, str]:
        """OpenFEMA's outcome for one request: (outcome, decision date, how it was matched)."""
        state = ALIASES.get(r.requester.upper(), r.requester.upper())
        d = _decl[(_decl.state == state) & (_decl.declarationType == r.type)]
        n = _den[(_den.stateAbbreviation == state) & (_den.type == r.type)]
        if not r.appeal:
            near = lambda col: (col - r.requested).map(lambda x: abs(x.days) <= 3 if pd.notna(x) else False)  # noqa: E731
            hit = d[near(d.declarationRequestDate)] if len(d) else d
            if len(hit):
                return "declared", hit.declarationDate.min(), "request date"
            hit = n[near(n.declarationRequestDate)] if len(n) else n
            if len(hit):
                return "turned down", hit.requestStatusDate.min(), "request date"
        last = (r.dropped_off or r.last_listed) + dt.timedelta(days=30)
        hit = d[(d.declarationDate >= r.requested) & (d.declarationDate <= last)] if len(d) else d
        hit_n = n[(n.requestStatusDate >= r.requested) & (n.requestStatusDate <= last)] if len(n) else n
        options = [(x, "declared") for x in hit.declarationDate] + [(x, "turned down") for x in hit_n.requestStatusDate]
        if options:
            when, what = min(options)
            return what, when, "decision date"
        return "no OpenFEMA record", None, ""

    joined = requests.copy()
    joined["state"] = (
        joined.requester.str.upper()
        .map(lambda x: ALIASES.get(x, x))
        .where(joined.requester.str.upper().map(lambda x: ALIASES.get(x, x)).isin(STATES))
    )
    _matched = [
        match(r) if pd.notna(r.state) and r.type in ("DR", "EM") else ("tribe or unknown", None, "")
        for r in joined.itertuples()
    ]
    joined["outcome"] = [m[0] for m in _matched]
    joined["decided"] = [m[1] for m in _matched]
    joined["matched_by"] = [m[2] for m in _matched]
    joined["wait_days"] = [(m[1] - r).days if m[1] else None for m, r in zip(_matched, joined.requested, strict=True)]
    joined.to_csv(RESULTS / "requests_joined.csv", index=False)
    join_summary = joined.groupby(["appeal", "outcome", "matched_by"]).size().rename("requests").reset_index()
    join_summary
    return (joined,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 4. What the rebuilt list says about waiting

    Three things the briefings give that OpenFEMA alone doesn't: how many requests were waiting on any given day,
    how long the requests still open had waited, and the requests that left the list with no declaration or
    turndown on record. And one thing to check: for requests that were decided, does OpenFEMA's own request date
    give the same wait as the briefing?
    """)
    return


@app.cell
def _(RESULTS, pd, rows):
    _daily = rows[rows.outcome == ""].groupby("briefing").size().rename("pending").reset_index()
    _daily["year"] = [d.year for d in _daily.briefing]
    backlog = _daily.groupby("year").pending.agg(["count", "median", "max"]).rename(columns={"count": "briefings read"})
    backlog.to_csv(RESULTS / "pending_per_briefing_by_year.csv")
    backlog
    return


@app.cell
def _(RESULTS, joined, pd):
    _orig = joined[~joined.appeal & joined.state.notna()].copy()
    _orig["year"] = [d.year for d in _orig.requested]
    _dec = _orig[_orig.outcome.isin(["declared", "turned down"])]
    waits = _dec.groupby(["year", "outcome"]).wait_days.agg(["count", "median", "max"]).unstack("outcome")
    waits.to_csv(RESULTS / "wait_days_by_year.csv")
    _by_date = _dec[_dec.matched_by == "request date"]
    wait_check = {
        "decided originals": len(_dec),
        "matched on OpenFEMA's request date (within 3 days)": len(_by_date),
        "share": round(len(_by_date) / max(len(_dec), 1), 3),
        "no OpenFEMA record": int((_orig.outcome == "no OpenFEMA record").sum()),
        "state originals": len(_orig),
    }
    print(wait_check)
    waits
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    A check on the join: on the day a request was decided, the briefing often marked its row approved or denied.
    Where it did, does OpenFEMA's outcome agree? Disagreements on original requests are mostly denials later won
    on appeal, which OpenFEMA files as a declaration under the original request date.
    """)
    return


@app.cell
def _(RESULTS, joined, pd):
    _s = joined[joined.state.notna() & (joined.marked != "") & joined.outcome.isin(["declared", "turned down"])]
    marks_vs_openfema = pd.crosstab([_s.appeal, _s.marked], _s.outcome)
    marks_vs_openfema.to_csv(RESULTS / "briefing_marks_vs_openfema.csv")
    marks_vs_openfema
    return


@app.cell
def _(LAST_TABLE, RESULTS, joined):
    at_removal = (
        joined[joined.pending_at_removal]
        .assign(waited_days=lambda d: [(LAST_TABLE - r).days for r in d.requested])[
            ["requester", "type", "appeal", "requested", "waited_days", "outcome", "decided"]
        ]
        .sort_values("requested")
    )
    at_removal.to_csv(RESULTS / "pending_at_removal.csv", index=False)
    at_removal
    return


@app.cell
def _(RESULTS, joined):
    no_record = joined[(joined.outcome == "no OpenFEMA record")][
        ["requester", "type", "appeal", "requested", "first_listed", "last_listed", "briefings", "incident"]
    ].sort_values("requested")
    no_record.to_csv(RESULTS / "no_openfema_record.csv", index=False)
    no_record
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 5. POLITICO's 89% and 23%

    POLITICO and E&E News reported on March 23, 2026 that since January 20, 2025 the President had approved 89% of
    disaster requests from states with a Republican governor and two Republican senators, and 23% from states with
    a Democratic governor and two Democratic senators. The November 5 follow-up says the March piece was built from
    the briefings' list. Rebuild it two ways for major disaster (DR) requests by states, filed January 20, 2025 to
    March 23, 2026: from the briefings' requests with OpenFEMA's outcome, and from OpenFEMA alone. Each is shown
    with decisions made by March 23, 2026 (what POLITICO could see) and with all decisions to date.

    Party control is the governor's party on the request date and both senators' parties in the 119th Congress,
    from each state's public record. Virginia moves from mixed to Democratic on January 17, 2026, when its new
    governor took office; every other state's group is the same for the whole window.
    """)
    return


@app.cell
def _(RESULTS, declarations, denials, dt, joined, pd):
    REPUBLICAN = set("AL AK AR FL ID IN IA LA MS MO MT NE ND OH OK SC SD TN TX UT WV WY".split())
    DEMOCRATIC = set("AZ CA CO CT DE HI IL MD MA MI MN NJ NM NY OR RI WA".split())
    START, ARTICLE = dt.date(2025, 1, 20), dt.date(2026, 3, 23)

    def group(state: str, when: dt.date) -> str:
        if state in REPUBLICAN:
            return "Republican-led"
        if state in DEMOCRATIC or (state == "VA" and when >= dt.date(2026, 1, 17)):
            return "Democratic-led"
        return "split"

    def rates(frame: pd.DataFrame, cutoff: dt.date | None) -> dict:
        out = {}
        for g in ["Republican-led", "Democratic-led"]:
            f = frame[frame.group == g]
            decided = f[f.decided.notna() & ((f.decided <= cutoff) if cutoff else True)]
            yes = int((decided.outcome == "declared").sum())
            out[g] = f"{yes}/{len(decided)} = {yes / len(decided):.0%}" if len(decided) else "none decided"
        return out

    _b = joined[
        (joined.type == "DR") & joined.state.notna() & (joined.requested >= START) & (joined.requested <= ARTICLE)
    ].copy()
    _b["group"] = [group(s, d) for s, d in zip(_b.state, _b.requested, strict=True)]
    _b.loc[_b.outcome == "no OpenFEMA record", "decided"] = None
    _d = declarations[(declarations.declarationType == "DR") & (declarations.tribalRequest != True)]  # noqa: E712
    _d = _d[(_d.declarationRequestDate >= START) & (_d.declarationRequestDate <= ARTICLE)]
    _n = denials[(denials.type == "DR") & (denials.tribalRequest != True)]  # noqa: E712
    _n = _n[(_n.declarationRequestDate >= START) & (_n.declarationRequestDate <= ARTICLE)]
    _o = pd.DataFrame(
        {
            "state": list(_d.state) + list(_n.stateAbbreviation),
            "requested": list(_d.declarationRequestDate) + list(_n.declarationRequestDate),
            "outcome": ["declared"] * len(_d) + ["turned down"] * len(_n),
            "decided": list(_d.declarationDate) + list(_n.requestStatusDate),
        }
    )
    _o["group"] = [group(s, d) for s, d in zip(_o.state, _o.requested, strict=True)]
    politico = pd.DataFrame(
        [
            {"source": "briefings, original requests", "as of": "2026-03-23", **rates(_b[~_b.appeal], ARTICLE)},
            {"source": "briefings, original requests", "as of": "today", **rates(_b[~_b.appeal], None)},
            {"source": "briefings, originals and appeals", "as of": "2026-03-23", **rates(_b, ARTICLE)},
            {"source": "briefings, originals and appeals", "as of": "today", **rates(_b, None)},
            {"source": "OpenFEMA alone", "as of": "2026-03-23", **rates(_o, ARTICLE)},
            {"source": "OpenFEMA alone", "as of": "today", **rates(_o, None)},
            {
                "source": "POLITICO, March 23, 2026",
                "as of": "2026-03-23",
                "Republican-led": "89%",
                "Democratic-led": "23%",
            },
        ]
    )
    politico.to_csv(RESULTS / "politico_comparison.csv", index=False)
    politico
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## What didn't work, and what this doesn't show

    - **The Wayback Machine alone is thin.** It saw 52-165 briefing links a year in 2012-2018, so most 2014-2021
      briefings are reachable only through disastercenter.com's copies. Those weren't read here: the machine this
      ran on couldn't download from disastercenter.com, so the rebuild of 2014 to mid-2022 is left to a follow-up.
      The coverage table counts them. The Wayback index for 2019-2022 wasn't collected (the browser service ran out
      of free minutes); disastercenter.com covers those years.
    - **65 briefings from 2012-2015 have no table at all**; those editions left the slide out.
    - **The model missed the printed count** on some 2023-2025 briefings, where the count sits in the slide title
      (it returned none). The rows were still right, and the count can be recomputed from them.
    - **Appeals are hard to join.** OpenFEMA keeps one record per request and overwrites its date when an appeal is
      decided, so an appeal is matched by decision date, which can pick up a different request from the same state.
    - **Tribal requests aren't joined**, because the briefing uses its own abbreviations (CTM, RST, SCA).
    - **OpenFEMA changes.** Turndowns are posted in batches weeks after the decision, so a rerun later will move
      some requests from "no OpenFEMA record" to decided.
    - **Party control is ours**, not POLITICO's: POLITICO didn't publish its list, its denominator or how it treated
      appeals, so the comparison shows how close a rebuild comes, not whether POLITICO was right.
    """)
    return


if __name__ == "__main__":
    app.run()
