import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import csv
    import json
    import os
    import re
    import time
    from datetime import UTC, datetime
    from pathlib import Path
    from urllib.parse import urlsplit

    import httpx
    import lxml.html
    import marimo as mo
    import trafilatura
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent, AgentRunResult
    from rapidfuzz import fuzz

    return (
        Agent,
        AgentRunResult,
        BaseModel,
        Field,
        Path,
        UTC,
        csv,
        datetime,
        fuzz,
        httpx,
        json,
        lxml,
        mo,
        os,
        re,
        time,
        trafilatura,
        urlsplit,
    )


@app.cell
def _(
    mo,
):
    mo.md(r"""
    # Can a report built from a company's public site say where AI fits well enough to open a sales call?

    **The question.** On the Fractional AI Lead play we offer, on the call, a written list of the three
    tasks AI could take on first in the prospect's business: what the AI does, what a person checks and a
    rough cost. Could we write that list *before* the call, from nothing but the company's public site and
    its job posts, and would it be specific and correct enough that an owner wants to talk?

    **What this notebook does.** For three real, public, owner-led companies in different industries
    (none of them a prospect of ours), it:

    1. fetches the homepage, two or three site pages and a current job post, and extracts their text;
    2. asks a writer model for the report, with every fact tied to a verbatim quote and its URL, and
       everything else labeled as an assumption;
    3. checks every quote against the page it cites (plain string matching, no model);
    4. asks a checker model from a different family to list every claim in the report, mark each one
       supported, labeled assumption, or unsupported, and run the eight Ideas tests from our Prospecting
       page on each task;
    5. writes a baseline report from the industry name alone, and has the checker say whether each
       site-based task is just the baseline task again (the "reads generic" test);
    6. searches the own sites of the vendors the report names for features that already do each task,
       and reframes or drops a task their software already sells;
    7. writes a review file a person fills in, and reads it back to score the findings.

    Model answers are saved in `runs/`, so a rerun gives the same numbers without new model calls.
    Set `REFRESH=1` to call the models again.
    """)


@app.cell
def _(
    BaseModel,
    Path,
    json,
    os,
):
    # Settings come from the environment; the defaults reproduce the published run.
    WRITER_MODEL = os.environ.get("WRITER_MODEL", "anthropic/claude-sonnet-5.6")
    CHECKER_MODEL = os.environ.get("CHECKER_MODEL", "google/gemini-helium")
    COMPANIES_FILE = Path(os.environ.get("COMPANIES_FILE", "companies.json"))
    RUNS_DIR = Path(os.environ.get("RUNS_DIR", "runs"))
    OUT_DIR = Path(os.environ.get("OUT_DIR", "output"))
    REVIEW_FILE = Path(os.environ.get("REVIEW_FILE", "review/findings.csv"))
    REFRESH = os.environ.get("REFRESH") == "1"
    MAX_PAGE_CHARS = 15_000

    class Company(BaseModel):
        slug: str
        name: str
        industry: str
        pages: list[str]
        job_posts: list[str]

    companies = [Company.model_validate(c) for c in json.loads(COMPANIES_FILE.read_text())]
    assert 1 <= len(companies) <= 10, "expected between 1 and 10 companies"
    for _d in (RUNS_DIR, OUT_DIR, REVIEW_FILE.parent):
        _d.mkdir(parents=True, exist_ok=True)
    [c.name for c in companies]
    return (
        CHECKER_MODEL,
        MAX_PAGE_CHARS,
        OUT_DIR,
        REFRESH,
        REVIEW_FILE,
        RUNS_DIR,
        WRITER_MODEL,
        companies,
    )


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Step 1. Read the public pages

    A plain HTTP fetch, then `trafilatura` to pull the readable text out of the HTML. BambooHR job pages
    are drawn by JavaScript, but the same post is served as JSON at `<post>/detail`, so we read that.
    A page that is blocked or returns almost no text is kept in the table as a failure, not dropped.

    Text extraction drops links, and our first run showed that loses facts: a "Client Portal" button that
    goes to a document-request service, or a resident login hosted by the property software. So each
    page's text ends with the other sites it links to (minus social media, fonts and CDNs).
    """)


@app.cell
def _(
    BaseModel,
    MAX_PAGE_CHARS,
    companies,
    httpx,
    mo,
    re,
    time,
    trafilatura,
    urlsplit,
):
    class Page(BaseModel):
        url: str
        status: int
        text: str
        note: str = ""

    # Links to social sites, fonts and CDNs say nothing about how the company works.
    SKIP_HOSTS = (
        r"facebook|instagram|linkedin|twitter|x\.com|youtube|google|gstatic|cdn|fonts|w3\.org|apple\.com"
    )

    def fetch_page(client: httpx.Client, url: str) -> Page:
        bamboo = re.fullmatch(r"https://[\w-]+\.bamboohr\.com/careers/\d+", url)
        fetch_url = f"{url}/detail" if bamboo else url
        response: httpx.Response | None = None
        for attempt in range(3):
            try:
                response = client.get(fetch_url)
            except httpx.HTTPError as error:
                return Page(url=url, status=0, text="", note=f"request failed: {error}")
            if response.status_code != 429:
                break
            time.sleep(5 * (attempt + 1))
        assert response is not None
        if response.status_code != 200:
            return Page(url=url, status=response.status_code, text="", note="blocked or missing")
        html = response.text
        if bamboo:
            job = response.json()["result"]["jobOpening"]
            html = f"<h1>{job['jobOpeningName']}</h1><p>Posted {job['datePosted']}</p>{job['description']}"
        text = (trafilatura.extract(html, favor_recall=True, include_tables=True) or "")[:MAX_PAGE_CHARS]
        note = "almost no text (likely drawn by JavaScript)" if len(text) < 400 else ""
        own_site = (urlsplit(url).hostname or "").removeprefix("www.")
        hosts = {
            host
            for host in re.findall(r'href="https?://([^/"?#]+)', html)
            if own_site not in host and not re.search(SKIP_HOSTS, host)
        }
        if hosts:
            text += f"\n\nOther sites this page links to: {', '.join(sorted(hosts))}"
        return Page(url=url, status=response.status_code, text=text, note=note)

    pages_by_company: dict[str, list[Page]] = {}
    with httpx.Client(
        follow_redirects=True, timeout=30, headers={"User-Agent": "Mozilla/5.0 (research spike)"}
    ) as _client:
        for _company in companies:
            pages_by_company[_company.slug] = []
            for _url in _company.pages + _company.job_posts:
                pages_by_company[_company.slug].append(fetch_page(_client, _url))
                time.sleep(1)

    fetch_rows = [
        {"company": slug, "url": p.url, "status": p.status, "chars": len(p.text), "note": p.note}
        for slug, pages in pages_by_company.items()
        for p in pages
    ]
    mo.ui.table(fetch_rows, selection=None)
    return (pages_by_company,)


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Step 2. What the report must contain

    The report is a typed object, so the model's answer is validated against the schema. Each fact
    carries a quote copied word for word from a page and that page's URL; anything the pages don't say
    (volumes, which software, who approves) has to go in `assumptions`. The prompt gives the model our
    offer (one task automated from their records, a person checking each result, a fixed price under
    $10,000, two to four weeks) so cost estimates stay inside what we actually sell.
    """)


@app.cell
def _(
    BaseModel,
    Field,
):
    class Evidence(BaseModel):
        quote: str = Field(description="Copied word for word from one source page, 5 to 40 words.")
        url: str = Field(description="The URL of the source page the quote comes from.")

    class FitTask(BaseModel):
        title: str = Field(description="The task in a few plain words, e.g. 'Draft quotes from takeoffs'.")
        what_the_ai_does: str
        what_a_person_checks: str
        systems_named: list[str] = Field(description="Software or systems the sources name for this task.")
        rough_cost: str = Field(description="One-time setup range and monthly running cost range, in USD.")
        why_them: str = Field(description="One sentence tying the task to what their own pages say.")
        evidence: list[Evidence] = Field(min_length=1)
        assumptions: list[str] = Field(
            description="Everything the task relies on that the sources don't say."
        )

    class FitReport(BaseModel):
        summary: str = Field(description="Two or three sentences on what the company does, from the sources.")
        summary_evidence: list[Evidence] = Field(min_length=1)
        tasks: list[FitTask] = Field(min_length=3, max_length=3)
        questions_for_the_call: list[str] = Field(
            description="Two to four things the public pages can't answer that decide which task goes first."
        )

    return (FitReport,)


@app.cell
def _(
    Agent,
    FitReport,
    WRITER_MODEL,
):
    WRITER_PROMPT = """You write a short report for the owner of a small business: the three tasks AI could
    take on first in their business. You work for a firm that acts as a fractional AI lead: it picks one task,
    automates it from the company's own records with a person checking each result, at a fixed price under
    $10,000, in two to four weeks, and works alongside any hire, never replacing them.

    Rules:
    - Use only the source pages you are given. Every fact about the company needs a quote copied word for
      word from a source page and that page's URL. Never quote people's names.
    - Anything the sources don't state (volumes, which software, who approves, how work is done today) goes
      in assumptions, written as a plain sentence.
    - Pick tasks tied to what the pages show they spend time on, especially the job post's duties.
      Don't propose something the pages show they already do.
    - Write as what we'd add, never as what's broken. Plain words the owner uses: no jargon.
    - Rough cost: a one-time setup range that fits the fixed-price offer, and a monthly running cost range
      for model usage and hosting. Put the volume the running cost assumes in assumptions.
    - Questions for the call: what you'd need to know to pick which task goes first.
    """
    writer = Agent(
        f"openrouter:{WRITER_MODEL}",
        output_type=FitReport,
        instructions=WRITER_PROMPT,
        defer_model_check=True,
    )
    return (writer,)


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Step 3. Write the reports

    One model call per company, with the company's pages as the only input. The answer, its time and
    its cost (as OpenRouter reports it) are saved in `runs/<company>.report.json`.
    """)


@app.cell
async def _(
    AgentRunResult,
    FitReport,
    Path,
    REFRESH,
    RUNS_DIR,
    UTC,
    WRITER_MODEL,
    companies,
    datetime,
    json,
    pages_by_company,
    time,
    writer,
):
    def source_bundle(slug: str) -> str:
        return "\n\n".join(
            f"### SOURCE {p.url}\n{p.text}" for p in pages_by_company[slug] if p.text and not p.note
        )

    def saved_run(path: Path, run: AgentRunResult, started: float, model: str) -> dict:
        """Save a model answer with its time and cost, so reruns don't call the model again."""
        usage = run.usage
        record = {
            "model": model,
            "output": run.output.model_dump(),
            "seconds": round(time.perf_counter() - started, 1),
            "cost_usd": float(usage.cost) if usage.cost is not None else None,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        path.write_text(json.dumps(record, indent=2))
        return record

    reports: dict[str, FitReport] = {}
    report_runs: dict[str, dict] = {}
    for _company in companies:
        _path = RUNS_DIR / f"{_company.slug}.report.json"
        if REFRESH or not _path.exists():
            _started = time.perf_counter()
            _run = await writer.run(
                f"Company: {_company.name} ({_company.industry}).\n\nSource pages:\n\n"
                f"{source_bundle(_company.slug)}"
            )
            saved_run(_path, _run, _started, WRITER_MODEL)
        report_runs[_company.slug] = json.loads(_path.read_text())
        reports[_company.slug] = FitReport.model_validate(report_runs[_company.slug]["output"])
    {slug: [t.title for t in r.tasks] for slug, r in reports.items()}
    return report_runs, reports, saved_run, source_bundle


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Step 4. Check every quote against its page

    The first fact-check needs no model: each quote must appear in the page it cites. We normalize
    whitespace and curly quotes, then use `rapidfuzz`'s best partial match and count 95 or more out of
    100 as found (that allows a dropped comma, not a reworded sentence). A quote that cites a URL we
    never gave the model counts as not found. We also note whether each quote comes from the job post
    or the rest of the site, to see how much the site adds beyond the post.
    """)


@app.cell
def _(
    companies,
    fuzz,
    mo,
    pages_by_company,
    re,
    reports,
):
    def normalize(text: str) -> str:
        text = (
            text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
        )
        return re.sub(r"\s+", " ", text).strip().lower()

    quote_rows = []
    for _company in companies:
        _texts = {p.url: normalize(p.text) for p in pages_by_company[_company.slug]}
        _report = reports[_company.slug]
        _located = [("summary", e) for e in _report.summary_evidence] + [
            (f"task {i}", e) for i, t in enumerate(_report.tasks, start=1) for e in t.evidence
        ]
        for _where, _evidence in _located:
            _page_text = _texts.get(_evidence.url, "")
            _score = fuzz.partial_ratio(normalize(_evidence.quote), _page_text) if _page_text else 0.0
            quote_rows.append(
                {
                    "company": _company.slug,
                    "where": _where,
                    "quote": _evidence.quote,
                    "url": _evidence.url,
                    "from": "job post" if _evidence.url in _company.job_posts else "site",
                    "match": round(_score),
                    "found": _score >= 95,
                }
            )
    mo.ui.table(quote_rows, selection=None)
    return normalize, quote_rows


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Step 5. A second model checks the claims and runs the Ideas tests

    A quote can be real while the sentence built on it overreaches. So a checker from another model
    family reads the same pages and the report, splits the report into single claims, and marks each
    one: **supported** (a page says it), **assumption** (the report labels it as one), or
    **unsupported** (stated as fact but no page says it). It then runs tests 2 to 7 of the eight Ideas
    tests on our Prospecting page on each task. Test 1 (verified from a public source) is Step 4, and
    test 8 (specific to them) is Step 6.
    """)


@app.cell
def _(
    Agent,
    BaseModel,
    CHECKER_MODEL,
    Field,
):
    from typing import Literal

    class ClaimCheck(BaseModel):
        where: str = Field(description="'summary' or 'task 1', 'task 2', 'task 3'.")
        claim: str = Field(description="One factual claim about the company, in a short sentence.")
        verdict: Literal["supported", "assumption", "unsupported"]
        reason: str = Field(description="For supported, the source sentence; otherwise why.")

    class IdeasTests(BaseModel):
        task: int = Field(ge=1, le=3)
        not_already_done: bool = Field(description="The pages don't show they already do this.")
        work_we_would_do: bool = Field(description="One automation, fixed price, two to four weeks.")
        worth_their_attention: bool = Field(description="Tied to their job post or stated goals.")
        not_against_their_interests: bool = Field(description="Doesn't undercut revenue, a vendor or a hire.")
        reads_as_addition: bool = Field(description="Reads as what we'd add, never as what's broken.")
        plain_words: bool = Field(description="No jargon a non-technical owner wouldn't use.")
        notes: str = Field(description="One sentence on any test that fails.")

    class CheckResult(BaseModel):
        claims: list[ClaimCheck]
        tests: list[IdeasTests] = Field(min_length=3, max_length=3)

    CHECKER_PROMPT = """You fact-check a short report about a company that was written from its public web
    pages. You get the same source pages and the report.
    1. Split the summary and each task (what the AI does, what a person checks, systems, why them, cost) into
       single claims about the company. Skip claims about what the AI would do in future; keep what they imply
       about the company today. Mark each: supported (a source page states it), assumption (the report itself
       lists it under assumptions), or unsupported (stated as fact, but no source page states it).
    2. For each task, answer the six tests. Be strict: a test passes only if the sources let you say so.
    Never write a person's name: say "the founder" or "a staff member" instead.
    """
    checker = Agent(
        f"openrouter:{CHECKER_MODEL}",
        output_type=CheckResult,
        instructions=CHECKER_PROMPT,
        defer_model_check=True,
    )
    return CheckResult, checker


@app.cell
async def _(
    CHECKER_MODEL,
    CheckResult,
    REFRESH,
    RUNS_DIR,
    checker,
    companies,
    json,
    mo,
    reports,
    saved_run,
    source_bundle,
    time,
):
    checks: dict[str, CheckResult] = {}
    check_runs: dict[str, dict] = {}
    for _company in companies:
        _path = RUNS_DIR / f"{_company.slug}.check.json"
        if REFRESH or not _path.exists():
            _started = time.perf_counter()
            _run = await checker.run(
                f"Source pages:\n\n{source_bundle(_company.slug)}\n\n"
                f"Report:\n{reports[_company.slug].model_dump_json(indent=2)}"
            )
            saved_run(_path, _run, _started, CHECKER_MODEL)
        check_runs[_company.slug] = json.loads(_path.read_text())
        checks[_company.slug] = CheckResult.model_validate(check_runs[_company.slug]["output"])

    claim_rows = [
        {"company": slug, **c.model_dump()} for slug, result in checks.items() for c in result.claims
    ]
    mo.ui.table(claim_rows, selection=None)
    return check_runs, checks


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Step 6. Is it specific, or would the industry name alone give the same list?

    Test 8 asks whether a line would fit any company. We make that measurable: the writer model gets
    only the industry line (no pages) and lists the three tasks it would suggest. The checker then says,
    for each site-based task, whether it is a **different task**, the **same task with their details**
    (same idea, but tied to something on their pages), or the **same task** (nothing the pages added).
    """)


@app.cell
def _(
    Agent,
    BaseModel,
    CHECKER_MODEL,
    Field,
    WRITER_MODEL,
):
    from typing import Literal as _Literal

    class BaselineTask(BaseModel):
        title: str
        what_the_ai_does: str

    class BaselineTasks(BaseModel):
        tasks: list[BaselineTask] = Field(min_length=3, max_length=3)

    class Overlap(BaseModel):
        task: int = Field(ge=1, le=3)
        verdict: _Literal["different task", "same task with their details", "same task"]
        reason: str

    class OverlapResult(BaseModel):
        overlaps: list[Overlap] = Field(min_length=3, max_length=3)

    baseline_writer = Agent(
        f"openrouter:{WRITER_MODEL}",
        output_type=BaselineTasks,
        defer_model_check=True,
        instructions="List the three tasks AI could take on first at a small business of this kind. "
        "One automation each, done with a person checking results. Plain words.",
    )
    overlap_judge = Agent(
        f"openrouter:{CHECKER_MODEL}",
        output_type=OverlapResult,
        defer_model_check=True,
        instructions="Compare each numbered site-based task with the generic list. For each one say whether "
        "the generic list already has it ('same task'), has the same idea but the site-based one adds "
        "details only this company's pages could give ('same task with their details'), or doesn't have "
        "it ('different task').",
    )
    return BaselineTasks, OverlapResult, baseline_writer, overlap_judge


@app.cell
async def _(
    BaselineTasks,
    CHECKER_MODEL,
    OverlapResult,
    REFRESH,
    RUNS_DIR,
    WRITER_MODEL,
    baseline_writer,
    companies,
    json,
    mo,
    overlap_judge,
    reports,
    saved_run,
    time,
):
    baselines: dict[str, BaselineTasks] = {}
    overlaps: dict[str, OverlapResult] = {}
    baseline_runs: dict[str, list[dict]] = {}
    for _company in companies:
        _base_path = RUNS_DIR / f"{_company.slug}.baseline.json"
        _overlap_path = RUNS_DIR / f"{_company.slug}.overlap.json"
        if REFRESH or not _base_path.exists():
            _started = time.perf_counter()
            _run = await baseline_writer.run(f"The business: {_company.industry}.")
            saved_run(_base_path, _run, _started, WRITER_MODEL)
        baselines[_company.slug] = BaselineTasks.model_validate(json.loads(_base_path.read_text())["output"])
        if REFRESH or not _overlap_path.exists():
            _site_tasks = "\n".join(
                f"{i}. {t.title}: {t.what_the_ai_does}"
                for i, t in enumerate(reports[_company.slug].tasks, start=1)
            )
            _started = time.perf_counter()
            _run = await overlap_judge.run(
                f"Generic list:\n{baselines[_company.slug].model_dump_json(indent=2)}\n\n"
                f"Site-based tasks:\n{_site_tasks}"
            )
            saved_run(_overlap_path, _run, _started, CHECKER_MODEL)
        overlaps[_company.slug] = OverlapResult.model_validate(
            json.loads(_overlap_path.read_text())["output"]
        )
        baseline_runs[_company.slug] = [json.loads(p.read_text()) for p in (_base_path, _overlap_path)]

    overlap_rows = [
        {
            "company": slug,
            "task": o.task,
            "site task": reports[slug].tasks[o.task - 1].title,
            "verdict": o.verdict,
            "reason": o.reason,
        }
        for slug, result in overlaps.items()
        for o in result.overlaps
    ]
    mo.ui.table(overlap_rows, selection=None)
    return baseline_runs, overlaps


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Step 7. Does their own software already sell the task?

    Our first run's worst miss: three of nine tasks were things the company's own software already sells,
    and neither model knew, because a model doesn't know a vendor's current product list. So for each
    system the report names, a model with web search (OpenRouter's web search tool, paid per search
    through OpenRouter) reads the vendor's own pages and lists the features that do each task's work.
    It returns each feature with a quote and the vendor page it came from, and for a task that's already
    sold it says what we'd add on top, or to drop it.

    We then fetch every cited page ourselves and check the quote is on it, and that the page is on the
    vendor's own site, the same way Step 4 checks the report's quotes. Here we match against all the
    text on the page, not the article text Step 1 extracts: vendor pages put features in cards and
    side panels that article extraction drops, and our first repeat run missed real quotes that way.
    Step 8 shows a flagged task with the vendor's feature and the reframed task above the original pitch.
    """)


@app.cell
def _(
    Agent,
    BaseModel,
    Field,
    os,
):
    from typing import Literal as _Literal

    from pydantic_ai.capabilities import WebSearch

    VENDOR_MODEL = os.environ.get("VENDOR_MODEL", "anthropic/claude-sonnet-5.6")

    class VendorSite(BaseModel):
        system: str = Field(description="The system as the report names it.")
        domain: str = Field(description="The vendor's own website domain, e.g. 'example.com'.")

    class VendorFeature(BaseModel):
        system: str
        feature: str = Field(description="The feature's name as the vendor sells it.")
        url: str = Field(description="The vendor's own page that describes the feature.")
        quote: str = Field(description="Copied word for word from that page, 5 to 40 words, on what it does.")

    class TaskVendorCheck(BaseModel):
        task: int = Field(ge=1, le=3)
        already_sold: bool = Field(description="True only if a listed feature does most of the task's work.")
        features: list[VendorFeature] = Field(description="Features that overlap the task, if any.")
        action: _Literal["keep", "reframe", "drop"]
        reframed_task: str = Field(description="For reframe: the task as what we'd add on top, else empty.")

    class VendorCheck(BaseModel):
        vendor_sites: list[VendorSite]
        tasks: list[TaskVendorCheck] = Field(min_length=3, max_length=3)

    VENDOR_PROMPT = """You check a short list of AI tasks proposed for a small business against what the
    software it already uses sells today. You get the tasks and the systems the report names.
    1. For each system, find the vendor's own website. Skip general office software unless a task
       depends on it.
    2. Search the vendor's own pages (product, feature and help pages, not reviews or resellers) for
       features that do the work in each task's "what the AI does". Quote each page word for word, with
       its URL.
    3. Mark a task already_sold only if a feature the vendor sells now does most of that work inside the
       system the company uses, so they could switch it on instead of paying for a build. Writing help
       that still needs their records connected doesn't count, nor does a feature announced as coming later.
    4. For an already_sold task: action "reframe" with what we'd add on top of the feature, if real work
       is left, or "drop". Otherwise action "keep", with features listing any partial overlap you found.
    """
    vendor_checker = Agent(
        f"openrouter:{VENDOR_MODEL}",
        output_type=VendorCheck,
        instructions=VENDOR_PROMPT,
        defer_model_check=True,
        capabilities=[WebSearch(max_uses=8)],
    )
    return VENDOR_MODEL, VendorCheck, vendor_checker


@app.cell
async def _(
    REFRESH,
    RUNS_DIR,
    VENDOR_MODEL,
    VendorCheck,
    companies,
    fuzz,
    httpx,
    json,
    lxml,
    mo,
    normalize,
    reports,
    saved_run,
    time,
    urlsplit,
    vendor_checker,
):
    vendor_checks: dict[str, VendorCheck] = {}
    vendor_runs: dict[str, dict] = {}
    for _company in companies:
        _path = RUNS_DIR / f"{_company.slug}.vendor.json"
        if REFRESH or not _path.exists():
            _tasks = "\n".join(
                f"{i}. {t.title}: {t.what_the_ai_does} "
                f"(systems named: {', '.join(t.systems_named) or 'none'})"
                for i, t in enumerate(reports[_company.slug].tasks, start=1)
            )
            _started = time.perf_counter()
            _run = await vendor_checker.run(f"Company: {_company.industry}.\n\nTasks:\n{_tasks}")
            saved_run(_path, _run, _started, VENDOR_MODEL)
        vendor_runs[_company.slug] = json.loads(_path.read_text())
        vendor_checks[_company.slug] = VendorCheck.model_validate(vendor_runs[_company.slug]["output"])

    # Fetch every page a feature cites: the quote has to be on it, and the page on the vendor's own site.
    vendor_rows = []
    with httpx.Client(
        follow_redirects=True, timeout=30, headers={"User-Agent": "Mozilla/5.0 (research spike)"}
    ) as _client:
        for _slug, _check in vendor_checks.items():
            _domains = {v.system: v.domain.removeprefix("www.") for v in _check.vendor_sites}
            for _task in _check.tasks:
                for _feature in _task.features:
                    try:
                        _response = _client.get(_feature.url)
                        _status = _response.status_code
                    except httpx.HTTPError:
                        _status = 0
                    _page_text = ""
                    if _status == 200:
                        _doc = lxml.html.fromstring(_response.text)
                        for _hidden in _doc.xpath("//script|//style|//noscript"):
                            _hidden.drop_tree()
                        _page_text = normalize(_doc.text_content())
                    _score = fuzz.partial_ratio(normalize(_feature.quote), _page_text) if _page_text else 0
                    _host = urlsplit(_feature.url).hostname or ""
                    vendor_rows.append(
                        {
                            "company": _slug,
                            "task": _task.task,
                            "already sold": _task.already_sold,
                            "action": _task.action,
                            "system": _feature.system,
                            "feature": _feature.feature,
                            "url": _feature.url,
                            "vendor's own site": any(_host.endswith(d) for d in _domains.values()),
                            "page status": _status,
                            "quote found": _score >= 95,
                        }
                    )
                    time.sleep(1)
    mo.ui.table(vendor_rows, selection=None)
    return vendor_checks, vendor_rows, vendor_runs


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Step 8. The reports, and a review file for a person

    Each report is written to `output/<company>.md`, with every quote linked to its page and every
    assumption labeled. A quote Step 4 couldn't find is marked. The review file has one row per claim
    and one per task, with the automatic checks filled in and empty columns for a reviewer:
    `reviewer_correct` (yes/no for a claim), `reviewer_specific` (yes/no for a task) and
    `reviewer_would_talk` (yes/no: would this task make an owner want a call). An existing review file
    is never overwritten, so a filled-in review survives a rerun.
    """)


@app.cell
def _(
    OUT_DIR,
    companies,
    quote_rows,
    reports,
    vendor_checks,
    vendor_rows,
):
    def render_report(name: str, slug: str) -> str:
        report = reports[slug]
        vendor_found = {(r["task"], r["url"]): r["quote found"] for r in vendor_rows if r["company"] == slug}
        found = {(r["quote"], r["url"]): r["found"] for r in quote_rows if r["company"] == slug}

        def cite(quotes: list) -> str:
            marks = [
                f'"{e.quote}" ([source]({e.url}))'
                + ("" if found[(e.quote, e.url)] else " **(quote not found)**")
                for e in quotes
            ]
            return "\n".join(f"> {m}" for m in marks)

        lines = [
            f"# Where AI could help first at {name}",
            "",
            "_Written by a model from the company's public pages only, then fact-checked. Spike output: not "
            "reviewed by a person, not sent to anyone._",
            "",
            report.summary,
            "",
            cite(report.summary_evidence),
            "",
        ]
        for number, task in enumerate(report.tasks, start=1):
            vendor = vendor_checks[slug].tasks[number - 1]
            lines += [f"## {number}. {task.title}", ""]
            if vendor.already_sold:
                lines += [
                    f"**{'Dropped' if vendor.action == 'drop' else 'Reframed'}: their software already sells "
                    f"this.** {vendor.reframed_task}",
                    "",
                ]
                lines += [
                    f'> {f.system}, {f.feature}: "{f.quote}" ([vendor page]({f.url}))'
                    + ("" if vendor_found[(number, f.url)] else " **(quote not found)**")
                    for f in vendor.features
                ]
                lines += ["", "_The original pitch, for reference:_", ""]
            lines += [
                f"**What the AI does.** {task.what_the_ai_does}",
                "",
                f"**What a person checks.** {task.what_a_person_checks}",
                "",
                f"**Rough cost.** {task.rough_cost}",
                "",
                f"**Why here.** {task.why_them}",
                "",
                cite(task.evidence),
                "",
            ]
            if task.systems_named:
                lines += [f"Systems named on their pages: {', '.join(task.systems_named)}.", ""]
            lines += [f"- Assumption: {a}" for a in task.assumptions] + [""]
        lines += ["## What we'd want to learn on a call", ""]
        lines += [f"- {q}" for q in report.questions_for_the_call]
        return "\n".join(lines) + "\n"

    for _company in companies:
        (OUT_DIR / f"{_company.slug}.md").write_text(render_report(_company.name, _company.slug))


@app.cell
def _(
    REVIEW_FILE,
    checks,
    csv,
    mo,
    overlaps,
    quote_rows,
    reports,
):
    REVIEW_COLUMNS = [
        "company",
        "level",
        "where",
        "text",
        "auto_verdict",
        "auto_note",
        "agent_correct",
        "agent_specific",
        "agent_not_already_done",
        "agent_note",
        "reviewer_correct",
        "reviewer_specific",
        "reviewer_would_talk",
        "reviewer_note",
    ]
    if not REVIEW_FILE.exists():
        _rows = []
        for _slug, _result in checks.items():
            for _overlap in overlaps[_slug].overlaps:
                _task = reports[_slug].tasks[_overlap.task - 1]
                _quotes_ok = all(
                    r["found"]
                    for r in quote_rows
                    if r["company"] == _slug and r["where"] == f"task {_overlap.task}"
                )
                _rows.append(
                    {
                        "company": _slug,
                        "level": "task",
                        "where": f"task {_overlap.task}",
                        "text": f"{_task.title}: {_task.what_the_ai_does} "
                        f"Person checks: {_task.what_a_person_checks}",
                        "auto_verdict": _overlap.verdict,
                        "auto_note": "all quotes found" if _quotes_ok else "a quote was not found",
                    }
                )
            for _claim in _result.claims:
                _rows.append(
                    {
                        "company": _slug,
                        "level": "claim",
                        "where": _claim.where,
                        "text": _claim.claim,
                        "auto_verdict": _claim.verdict,
                        "auto_note": _claim.reason,
                    }
                )
        with REVIEW_FILE.open("w", newline="") as _f:
            _writer = csv.DictWriter(_f, fieldnames=REVIEW_COLUMNS)
            _writer.writeheader()
            _writer.writerows(_rows)

    with REVIEW_FILE.open(newline="") as _f:
        review_rows = list(csv.DictReader(_f))
    mo.md(f"`{REVIEW_FILE}`: {len(review_rows)} rows.")
    return (review_rows,)


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## Results

    Every number below is computed in this run from the saved model answers, the pages fetched today
    and the review file. `agent_*` columns are a first pass by the agent that built this spike, reading
    each claim against the pages; `reviewer_*` columns are for a founder and stay empty until one fills
    them in.
    """)


@app.cell
def _(
    OUT_DIR,
    baseline_runs,
    check_runs,
    checks,
    companies,
    json,
    mo,
    overlaps,
    pages_by_company,
    quote_rows,
    report_runs,
    review_rows,
    vendor_checks,
    vendor_rows,
    vendor_runs,
):
    def share(part: int, whole: int) -> str:
        return f"{part}/{whole} ({part / whole:.0%})" if whole else "n/a"

    def graded(rows: list[dict], column: str) -> tuple[int, int]:
        answered = [r for r in rows if r[column].strip().lower() in ("yes", "no")]
        return sum(r[column].strip().lower() == "yes" for r in answered), len(answered)

    summary_rows = []
    for _company in companies:
        _slug = _company.slug
        _pages = pages_by_company[_slug]
        _quotes = [r for r in quote_rows if r["company"] == _slug]
        _task_quotes = [r for r in _quotes if r["where"] != "summary"]
        _claims = checks[_slug].claims
        _tests = checks[_slug].tests
        _test_fields = [
            "not_already_done",
            "work_we_would_do",
            "worth_their_attention",
            "not_against_their_interests",
            "reads_as_addition",
            "plain_words",
        ]
        _calls = [report_runs[_slug], check_runs[_slug], *baseline_runs[_slug], vendor_runs[_slug]]
        _vendor = [r for r in vendor_rows if r["company"] == _slug and r["already sold"]]
        summary_rows.append(
            {
                "company": _slug,
                "pages read": share(sum(bool(p.text) and not p.note for p in _pages), len(_pages)),
                "quotes found": share(sum(r["found"] for r in _quotes), len(_quotes)),
                "task quotes from job post": share(
                    sum(r["from"] == "job post" for r in _task_quotes), len(_task_quotes)
                ),
                "claims supported": share(sum(c.verdict == "supported" for c in _claims), len(_claims)),
                "claims assumption": sum(c.verdict == "assumption" for c in _claims),
                "claims unsupported": sum(c.verdict == "unsupported" for c in _claims),
                "Ideas tests 2-7 passed": share(
                    sum(getattr(t, f) for t in _tests for f in _test_fields), len(_tests) * len(_test_fields)
                ),
                "tasks not in generic list": share(
                    sum(o.verdict != "same task" for o in overlaps[_slug].overlaps), 3
                ),
                "tasks flagged already sold": sum(t.already_sold for t in vendor_checks[_slug].tasks),
                "flag citations on vendor site, quote found": share(
                    sum(r["vendor's own site"] and r["quote found"] for r in _vendor), len(_vendor)
                ),
                "vendor check seconds": vendor_runs[_slug]["seconds"],
                "vendor check cost $": round(vendor_runs[_slug]["cost_usd"] or 0, 4),
                "report seconds": report_runs[_slug]["seconds"],
                "report cost $": round(report_runs[_slug]["cost_usd"] or 0, 4),
                "all calls cost $": round(sum(c["cost_usd"] or 0 for c in _calls), 4),
            }
        )

    _claim_rows = [r for r in review_rows if r["level"] == "claim"]
    _task_rows = [r for r in review_rows if r["level"] == "task"]
    # The answer key for Step 7: tasks the agent's review marked as already sold by their software.
    _known = {(r["company"], r["where"]) for r in _task_rows if r["agent_not_already_done"].strip() == "no"}
    _flagged = {
        (slug, f"task {t.task}") for slug, c in vendor_checks.items() for t in c.tasks if t.already_sold
    }
    vendor_score = {
        "known overlaps flagged": share(len(_known & _flagged), len(_known)),
        "other tasks flagged": share(len(_flagged - _known), len(_task_rows) - len(_known)),
        "flagged": sorted(" ".join(f) for f in _flagged),
    }
    review_summary = {
        "agent: claims correct": share(*graded(_claim_rows, "agent_correct")),
        "agent: tasks specific": share(*graded(_task_rows, "agent_specific")),
        "agent: tasks not already in their software": share(*graded(_task_rows, "agent_not_already_done")),
        "reviewer: claims correct": share(*graded(_claim_rows, "reviewer_correct")),
        "reviewer: tasks specific": share(*graded(_task_rows, "reviewer_specific")),
        "reviewer: would talk": share(*graded(_task_rows, "reviewer_would_talk")),
    }
    _summary = {"companies": summary_rows, "review": review_summary, "vendor check": vendor_score}
    (OUT_DIR / "summary.json").write_text(json.dumps(_summary, indent=2))
    print(json.dumps(_summary, indent=2))
    mo.vstack(
        [
            mo.ui.table(summary_rows, selection=None),
            mo.ui.table([review_summary], selection=None),
            mo.ui.table([vendor_score], selection=None),
        ]
    )


@app.cell
def _(
    mo,
):
    mo.md(r"""
    ## What didn't work, and what this doesn't show

    - **Proposing what their software already sells.** In the first run, the writer named Suralink and
      AppFolio but only hedged, and the checker passed "not already done" on all nine tasks: neither
      model knows what a vendor sells. Step 7 fixes that with a web search of the vendor's own pages. It
      is still a model judging "most of the work": AppFolio's Narrative Highlights, a beta feature that
      drafts owner-packet summaries, sits on the line for the property manager's task 3, and one of three
      runs flagged it. A founder should read each flag's vendor page before the call.
    - **Article text extraction misses vendor features.** Vendor pages put features in cards and side
      panels. Matching the vendor's quotes against the Step 1 extract missed 3 of 4 real quotes in one
      repeat run, so Step 7 matches against all the text on the page instead.
    - **Text extraction dropped the links that name their systems.** The first run read text only and
      never saw Suralink or AppFolio at all. That run is kept in `runs-text-only/` and
      `output-text-only/`; this run adds each page's outbound link hosts.
    - **The job post does most of the work.** Most task quotes come from the job post, not the site
      (see "task quotes from job post"). The report mostly turns the post's duties into tasks.
    - **Facts the model fills in.** About one claim in ten states as fact something no page says (a
      risk grade, regional managers, recorded walkthroughs). The checker catches these, but only a
      person can say whether they matter.
    - **Blocked sites.** One company's main site sits behind a bot check that a plain fetch (and, in
      our tests, a headless browser) can't pass. Its report rests on the showroom site and the job post.
    - **The checker is a model too.** "Supported" means a second model found the claim on a page. The
      agent's first pass in the review file agrees with it on every factual claim, but that is not a
      founder's review.
    - **Three different industries make the generic test easy to pass.** Two companies in the same
      industry would be a harder test of whether the pages add anything.
    - **Whether an owner wants to talk** is not something a notebook can measure. `reviewer_would_talk`
      is a founder's judgment, and the real test is a reply rate, which needs sending.
    """)


if __name__ == "__main__":
    app.run()
