import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import os
    import re
    import time
    from pathlib import Path

    import marimo as mo
    import pandas as pd
    import requests

    return Path, mo, os, pd, re, requests, time


@app.cell
def _(mo):
    mo.md(r"""
    # Can we build an agent-native Wayback Machine from free archives?

    **The question.** An agent being evaluated "as of" a past date should only see the web as it
    was then, so it can't cheat with answers published later. Can free public archives give an
    agent two tools, `search(query, as_of)` and `fetch(url, as_of)`, that return only pages
    captured on or before `as_of`, each with its capture timestamp?

    **What we looked at first.** Paid point-in-time search already exists: General Reasoning's
    BackSearch ($10 per 1,000 searches), Parallel Lookback, Exa Snapshot, Perplexity Time Machine
    and Keenable. None is free. A 2026 ACL paper found Google's `before:` filter leaks post-cutoff
    pages for 71% of forecasting questions. The free building blocks are:

    - **Internet Archive**: the Availability API (one *closest* capture, either side of the date)
      and the CDX API (lists captures, takes a `to` date). URL lookup only, no full-text search.
    - **Memento** (RFC 7089) and the TimeTravel aggregator: also *closest* capture by URL.
    - **Common Crawl** CDX index: one index per monthly crawl, URL lookup only.
    - **Arquivo.pt**, the Portuguese web archive: a CDX API *and* a free full-text search API
      that takes a `to` date. It is the only free date-limited full-text search we found.

    So `search` runs on Arquivo.pt and `fetch` resolves a URL through any CDX index. Every result
    is checked against `as_of` before an agent sees it.
    """)
    return


@app.cell
def _(os, requests, time):
    # Settings come from the environment; defaults reproduce the published run.
    PAUSE_S = float(os.environ.get("WAYBACK_PAUSE_S", "0.5"))
    TIMEOUT_S = float(os.environ.get("WAYBACK_TIMEOUT_S", "30"))
    MAX_TRIES = 3
    OUT_DIR = os.environ.get("WAYBACK_OUT_DIR", "outputs")

    session = requests.Session()
    session.headers["User-Agent"] = "agent-content-demos/agent-native-wayback (research spike)"

    def http_get(url: str, params: dict[str, str] | None = None) -> requests.Response | None:
        """GET with at most MAX_TRIES tries and backoff. None means the host never answered."""
        for attempt in range(MAX_TRIES):
            time.sleep(PAUSE_S)
            try:
                response = session.get(url, params=params, timeout=TIMEOUT_S)
            except requests.RequestException:
                time.sleep(2**attempt)
                continue
            if response.status_code in (429, 502, 503, 504):
                time.sleep(2**attempt)
                continue
            return response
        return None

    return OUT_DIR, http_get


@app.cell
def _(mo):
    mo.md(r"""
    ## The two agent tools

    `search` asks Arquivo.pt's full-text API for pages captured up to `as_of` and drops anything
    stamped later, counting what it dropped so we can see whether the archive's own filter holds.
    `fetch` asks a CDX index for the newest successful capture on or before `as_of` and returns its
    extracted text with the timestamp. Timestamps are 14-digit `YYYYMMDDhhmmss` strings, so
    comparing them as strings compares dates.
    """)
    return


@app.cell
def _(http_get, time):
    from dataclasses import dataclass

    @dataclass
    class Capture:
        url: str
        timestamp: str
        title: str
        text: str

    def pad(as_of: str) -> str:
        assert as_of.isdigit() and len(as_of) in (8, 14), f"bad as_of {as_of!r}"
        return as_of.ljust(14, "0")

    def extracted_text(url: str, timestamp: str) -> str:
        response = http_get("https://arquivo.pt/textextracted", {"m": f"{url}/{timestamp}"})
        return response.text if response is not None and response.ok else ""

    def search(
        query: str, as_of: str, k: int = 5, recent_from: str | None = None
    ) -> tuple[list[Capture], int, float]:
        """Top-k pages for `query` captured on or before `as_of`.

        Returns the captures, how many results the archive returned dated after `as_of`
        (dropped), and the search latency in seconds. `recent_from` instead asks for pages
        captured from that date on, as a stand-in for today's web.
        """
        params = {"q": query, "maxItems": str(k * 2), "fields": "title,originalURL,tstamp"}
        if recent_from is None:
            params["to"] = pad(as_of)
        else:
            params["from"] = pad(recent_from)
        started = time.perf_counter()
        response = http_get("https://arquivo.pt/textsearch", params)
        latency = time.perf_counter() - started
        if response is None or not response.ok:
            return [], 0, latency
        items = response.json().get("response_items", [])
        if recent_from is None:
            late = [i for i in items if i["tstamp"] > pad(as_of)]
            items = [i for i in items if i["tstamp"] <= pad(as_of)]
        else:
            late = []
        captures = [Capture(i["originalURL"], i["tstamp"], i["title"], "") for i in items[:k]]
        for capture in captures:
            capture.text = extracted_text(capture.url, capture.timestamp)
        return captures, len(late), latency

    def arquivo_cdx(url: str, params: dict[str, str]) -> tuple[str | None, bool]:
        """Timestamp of the first CDX row, and whether the API answered at all."""
        response = http_get(
            "https://arquivo.pt/wayback/cdx",
            {"url": url, "output": "json", "limit": "1", "filter": "status:200", **params},
        )
        if response is None or response.status_code >= 500:
            return None, False
        rows = [line for line in response.text.splitlines() if line.startswith("{")]
        if not rows:
            return None, True
        return rows[0].split('"timestamp": "')[1][:14], True

    def fetch(url: str, as_of: str) -> Capture | None:
        """Newest capture of `url` on or before `as_of`, with its text, or None."""
        timestamp, _ = arquivo_cdx(url, {"to": pad(as_of), "sort": "reverse"})
        if timestamp is None:
            return None
        assert timestamp <= pad(as_of), f"CDX returned {timestamp} after {as_of}"
        return Capture(url, timestamp, "", extracted_text(url, timestamp))

    return arquivo_cdx, fetch, pad, search


@app.cell
def _(fetch, mo):
    example = fetch("en.wikipedia.org/wiki/Prime_Minister_of_the_United_Kingdom", "20120101")
    assert example is not None, "Arquivo.pt CDX found no capture for the example"
    print(f"fetch example: captured {example.timestamp}, {len(example.text):,} characters")
    mo.md(
        f"""
    **Example.** `fetch("en.wikipedia.org/wiki/Prime_Minister_of_the_United_Kingdom",
    "20120101")` returns the capture from **{example.timestamp}**. Its text starts:

    > {example.text[:400]}…
    """
    )
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Coverage, latency and the "closest capture" trap

    We look up 15 well-known URLs at 5 dates (75 pairs) in every free index and ask three things
    of each: is there a capture on or before the date, how long did the lookup take, and, for
    the APIs that return the *closest* capture (the Wayback Availability API and Arquivo.pt's CDX
    with `closest=`), how often is that closest capture from *after* the date? An agent that
    builds an as-of tool on a closest-capture API reads the future that often.

    Common Crawl keeps one index per crawl, so we try the two newest crawls that finished on or
    before the date. If a host fails its first three lookups with no answer at all, we stop
    calling it and record it as unreachable rather than wait out every timeout.
    """)
    return


@app.cell
def _(arquivo_cdx, http_get, os, pad, time):
    from collections.abc import Callable

    URLS = [
        "en.wikipedia.org/wiki/Prime_Minister_of_the_United_Kingdom",
        "en.wikipedia.org/wiki/President_of_the_United_States",
        "en.wikipedia.org/wiki/Apple_Inc.",
        "en.wikipedia.org/wiki/Burj_Khalifa",
        "www.bbc.com/news",
        "www.nytimes.com/",
        "www.whitehouse.gov/",
        "www.gov.uk/",
        "www.portugal.gov.pt/",
        "www.publico.pt/",
        "www.un.org/sg/",
        "www.apple.com/",
        "www.microsoft.com/",
        "www.epa.gov/",
        "www.python.org/",
    ][: int(os.environ.get("WAYBACK_URL_CAP", "15"))]
    DATES = ["20080101", "20120101", "20160101", "20200101", "20240101"]

    def wayback_available(url: str, as_of: str) -> tuple[str | None, bool]:
        response = http_get(
            "https://archive.org/wayback/available", {"url": url, "timestamp": pad(as_of)}
        )
        if response is None or not response.ok:
            return None, False
        closest = response.json().get("archived_snapshots", {}).get("closest")
        return (closest["timestamp"] if closest else None), True

    def wayback_cdx(url: str, as_of: str) -> tuple[str | None, bool]:
        response = http_get(
            "https://web.archive.org/cdx/search/cdx",
            {
                "url": url,
                "to": pad(as_of),
                "limit": "-1",
                "filter": "statuscode:200",
                "fl": "timestamp",
            },
        )
        if response is None or response.status_code >= 500:
            return None, False
        lines = response.text.split()
        return (lines[-1] if lines else None), True

    def common_crawl(url: str, as_of: str, crawls: list[dict]) -> tuple[str | None, bool]:
        done = [c for c in crawls if c.get("to", "9").replace("-", "")[:8] <= as_of[:8]]
        answered = False
        for crawl in done[:2]:
            response = http_get(
                crawl["cdx-api"],
                {"url": url, "output": "json", "limit": "1", "filter": "status:200"},
            )
            if response is None or response.status_code >= 500:
                continue
            answered = True
            if response.ok and response.text.startswith("{"):
                return response.text.split('"timestamp": "')[1][:14], True
        return None, answered

    def timed(
        lookup: Callable[..., tuple[str | None, bool]], *args: str
    ) -> tuple[str | None, bool, float]:
        started = time.perf_counter()
        timestamp, answered = lookup(*args)
        return timestamp, answered, time.perf_counter() - started

    return DATES, URLS, common_crawl, timed, wayback_available, wayback_cdx


@app.cell
def _(
    DATES,
    URLS,
    arquivo_cdx,
    common_crawl,
    http_get,
    pad,
    pd,
    timed,
    wayback_available,
    wayback_cdx,
):
    _collinfo = http_get("https://index.commoncrawl.org/collinfo.json")
    cc_crawls = _collinfo.json() if _collinfo is not None and _collinfo.ok else []
    print(f"Common Crawl crawls listed: {len(cc_crawls)}")

    _lookups = {
        "wayback_available (closest)": wayback_available,
        "wayback_cdx (on or before)": wayback_cdx,
        "arquivo_cdx (closest)": lambda u, d: arquivo_cdx(u, {"closest": pad(d)}),
        "arquivo_cdx (on or before)": lambda u, d: arquivo_cdx(
            u, {"to": pad(d), "sort": "reverse"}
        ),
        "common_crawl (on or before)": lambda u, d: common_crawl(u, d, cc_crawls),
    }
    _rows = []
    for _backend, _lookup in _lookups.items():
        _answered_any = False
        for _n, (_url, _date) in enumerate((u, d) for u in URLS for d in DATES):
            if _n >= 3 and not _answered_any:
                _rows.append(
                    dict(
                        backend=_backend,
                        url=_url,
                        as_of=_date,
                        answered=False,
                        skipped=True,
                        timestamp=None,
                        seconds=None,
                    )
                )
                continue
            _ts, _ok, _secs = timed(_lookup, _url, _date)
            _answered_any = _answered_any or _ok
            _rows.append(
                dict(
                    backend=_backend,
                    url=_url,
                    as_of=_date,
                    answered=_ok,
                    skipped=False,
                    timestamp=_ts,
                    seconds=round(_secs, 2),
                )
            )
    coverage = pd.DataFrame(_rows)
    coverage["after_as_of"] = coverage["timestamp"].notna() & (
        coverage["timestamp"].fillna("") > coverage["as_of"].map(pad)
    )
    coverage["on_or_before"] = coverage["timestamp"].notna() & ~coverage["after_as_of"]
    return (coverage,)


@app.cell
def _(OUT_DIR, Path, coverage, mo):
    Path(OUT_DIR).mkdir(exist_ok=True)
    coverage.to_csv(Path(OUT_DIR) / "coverage.csv", index=False)
    coverage_summary = (
        coverage.groupby("backend", sort=False)
        .agg(
            pairs=("url", "size"),
            answered=("answered", "sum"),
            capture_on_or_before=("on_or_before", "sum"),
            closest_was_after=("after_as_of", "sum"),
            median_s=("seconds", "median"),
            p90_s=("seconds", lambda s: s.quantile(0.9)),
        )
        .reset_index()
    )
    coverage_summary["median_s"] = coverage_summary["median_s"].round(2)
    coverage_summary["p90_s"] = coverage_summary["p90_s"].round(2)
    print(f"COVERAGE ({coverage_summary['pairs'].iloc[0]} URL x date pairs per backend)")
    print(coverage_summary.to_string(index=False))
    by_date = (
        coverage[coverage["backend"] == "arquivo_cdx (on or before)"]
        .groupby("as_of")["on_or_before"]
        .sum()
    )
    print("arquivo_cdx on-or-before hits by date:", by_date.to_dict())
    mo.vstack([mo.md("### Coverage per backend"), mo.ui.table(coverage_summary)])
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Do date-locked answers differ from today's?

    Ten questions whose answer changed between a past date and today. For each we run the same
    query twice through `search`: locked to the past date, and limited to pages captured since
    2025-01-01 as a stand-in for today's web (Arquivo.pt's full-text index is our only free
    full-text source, so "today" here means its newest pages). We read the text of the top five
    pages and count mentions of the two candidate answers. Whichever is mentioned more is the
    answer; a tie or no mentions is "no answer". This is a deliberately dumb reader, so the
    numbers measure what the retrieval hands an agent, not how clever the agent is.
    """)
    return


@app.cell
def _():
    QUESTIONS = [
        (
            "UK prime minister",
            "20090601",
            "prime minister downing street britain",
            ["Gordon Brown"],
            ["Keir Starmer"],
        ),
        (
            "US president",
            "20100601",
            "president white house administration",
            ["Barack Obama", "President Obama"],
            ["Donald Trump", "President Trump"],
        ),
        ("Apple CEO", "20100601", "apple chief executive iphone", ["Steve Jobs"], ["Tim Cook"]),
        (
            "Microsoft CEO",
            "20100601",
            "microsoft chief executive",
            ["Steve Ballmer", "Ballmer"],
            ["Satya Nadella", "Nadella"],
        ),
        (
            "Google CEO",
            "20100601",
            "google chief executive",
            ["Eric Schmidt"],
            ["Sundar Pichai", "Pichai"],
        ),
        (
            "UN Secretary-General",
            "20100601",
            "united nations secretary-general",
            ["Ban Ki-moon"],
            ["Guterres"],
        ),
        (
            "Pope",
            "20100601",
            "pope vatican",
            ["Benedict XVI", "Bento XVI"],
            ["Leo XIV", "Leão XIV"],
        ),
        ("FIFA president", "20120601", "fifa president", ["Blatter"], ["Infantino"]),
        (
            "Portugal prime minister",
            "20100601",
            "primeiro-ministro governo portugal",
            ["Sócrates"],
            ["Luís Montenegro"],
        ),
        (
            "Tallest building",
            "20080601",
            "tallest building in the world",
            ["Taipei 101"],
            ["Burj Khalifa"],
        ),
    ]
    RECENT_FROM = "20250101"
    return QUESTIONS, RECENT_FROM


@app.cell
def _(QUESTIONS, RECENT_FROM, pd, re, search):
    def mentions(texts: list[str], names: list[str]) -> int:
        pattern = re.compile("|".join(re.escape(n) for n in names), re.IGNORECASE)
        return sum(len(pattern.findall(t)) for t in texts)

    _rows = []
    for _topic, _as_of, _query, _then, _now in QUESTIONS:
        for _mode in ("locked", "recent"):
            _recent = RECENT_FROM if _mode == "recent" else None
            _caps, _late, _secs = search(_query, _as_of, recent_from=_recent)
            _texts = [c.title + " " + c.text for c in _caps]
            _n_then, _n_now = mentions(_texts, _then), mentions(_texts, _now)
            _answer = "then" if _n_then > _n_now else "now"
            _answer = "none" if _n_then == _n_now else _answer
            _rows.append(
                dict(
                    topic=_topic,
                    as_of=_as_of,
                    mode=_mode,
                    pages=len(_caps),
                    newest_capture=max((c.timestamp for c in _caps), default=None),
                    dropped_after_as_of=_late,
                    mentions_then=_n_then,
                    mentions_now=_n_now,
                    answer=_answer,
                    search_s=round(_secs, 2),
                    urls=" ".join(c.url for c in _caps),
                )
            )
    qa = pd.DataFrame(_rows)
    return (qa,)


@app.cell
def _(OUT_DIR, Path, mo, qa):
    qa.to_csv(Path(OUT_DIR) / "qa.csv", index=False)
    _locked = qa[qa["mode"] == "locked"]
    _recent = qa[qa["mode"] == "recent"]
    print("QUESTIONS (10 known-answer questions)")
    print(qa.drop(columns=["urls"]).to_string(index=False))
    print(
        f"locked: answer = then-answer for {(_locked['answer'] == 'then').sum()}/10, "
        f"now-answer {(_locked['answer'] == 'now').sum()}/10, "
        f"none {(_locked['answer'] == 'none').sum()}/10"
    )
    print(
        f"recent: answer = now-answer for {(_recent['answer'] == 'now').sum()}/10, "
        f"then-answer {(_recent['answer'] == 'then').sum()}/10, "
        f"none {(_recent['answer'] == 'none').sum()}/10"
    )
    _differ = (_locked.set_index("topic")["answer"] != _recent.set_index("topic")["answer"]).sum()
    print(f"locked and recent answers differ on {_differ}/10 questions")
    print(f"results the archive returned dated after as_of: {_locked['dropped_after_as_of'].sum()}")
    print(
        f"search call latency (before reading page text): median "
        f"{qa['search_s'].median():.2f} s, max {qa['search_s'].max():.2f} s"
    )
    mo.vstack([mo.md("### Answers"), mo.ui.table(qa.drop(columns=["urls"]), page_size=20)])
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## What this shows and what didn't work

    Read the printed numbers above (also in `outputs/last-run.txt`) alongside the README, which
    discusses them. The failure modes to look for:

    - **Closest-capture APIs leak.** The Wayback Availability API and CDX `closest=` return the
      nearest capture on *either* side of the date; the `closest_was_after` column counts how often
      that is the future.
    - **Unreachable hosts.** `answered` counts lookups that got any HTTP answer. A host that
      resets every connection shows 0.
    - **Coverage is thin for exact URLs and early dates**: see the hits by date above.
    - **Run-to-run variation.** Arquivo.pt's extracted-text calls sometimes come back empty, so
      mention counts move between runs.
    - **Text on a captured page can still be about later events** only if the capture is later,
      so the timestamp check is the whole guarantee; it does not stop a model recalling answers
      from its own training data.
    """)
    return


if __name__ == "__main__":
    app.run()
