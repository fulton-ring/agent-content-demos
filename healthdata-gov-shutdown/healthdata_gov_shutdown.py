import marimo

__generated_with = "0.25.2"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    mo.md(r"""
    # What broke when HealthData.gov shut down, and where do its datasets live now?

    HHS retired HealthData.gov on **December 10, 2026**. Its notice says the legacy addresses and APIs stop working
    and do not redirect, that current HHS datasets "remain available" on Data.gov, that the Data.gov catalog API "is
    not a drop-in replacement for HealthData.gov data APIs", and that historical, superseded or inactive datasets go
    to "official HHS digital archives" instead of the active catalog.

    This notebook counts what that means, dataset by dataset:

    1. **The list.** What HealthData.gov carried before December 10, from two public archives (the Wayback Machine
       was out of reach from where we ran this; see the end).
    2. **Old addresses.** What the old landing pages and API URLs return today.
    3. **Data.gov.** Whether Data.gov's HHS catalog has a record for each dataset today.
    4. **Links and APIs.** Whether the record's resource links work, and whether one of them is a queryable API.
    5. **Historical copies.** Whether a public copy of the data or its old record exists anywhere we can find.

    Everything is fetched at run time from public sites. Nothing is committed but the code and the outputs.
    """)
    return (mo,)


@app.cell
def _():
    import csv
    import gzip
    import hashlib
    import io
    import json
    import os
    import random
    import re
    import time
    import zipfile
    from collections import Counter
    from collections.abc import Callable
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from typing import Any

    import pandas as pd
    import requests
    from rapidfuzz import fuzz, process

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("HD_OUT_DIR", HERE / "outputs"))
    CACHE = Path(os.environ.get("HD_CACHE_DIR", HERE / "cache"))
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    WORKERS = min(int(os.environ.get("HD_WORKERS", "6")), 8)
    DELAY = max(float(os.environ.get("HD_DELAY", "0.5")), 0.2)
    SEED = int(os.environ.get("HD_SEED", "376"))
    WAYBACK_SAMPLE = int(os.environ.get("HD_WAYBACK_SAMPLE", "60"))
    DATASET_CAP = int(os.environ.get("HD_DATASET_CAP", "100000"))
    CC_CRAWLS = os.environ.get("HD_CC_CRAWLS", "CC-MAIN-2026-51,CC-MAIN-2026-47").split(",")
    CUTOFF = "20261210000000"  # captures before 00:00 UTC on the shutdown day count as "before"
    LIL = os.environ.get("HD_LIL_URL", "https://data.source.coop/harvard-lil/gov-data")
    DATAGOV = os.environ.get("HD_DATAGOV_URL", "https://catalog.data.gov")
    CC_INDEX = os.environ.get("HD_CC_INDEX_URL", "https://index.commoncrawl.org")
    CC_DATA = os.environ.get("HD_CC_DATA_URL", "https://data.commoncrawl.org")
    SOCRATA = os.environ.get("HD_SOCRATA_URL", "https://api.us.socrata.com/api/catalog/v1")
    WAYBACK = os.environ.get("HD_WAYBACK_URL", "https://archive.org/wayback/available")
    OLD = "https://healthdata.gov"
    UA = "agent-content-demos/healthdata-gov-shutdown (research; github.com/fulton-ring/agent-content-demos)"
    assert WORKERS >= 1 and DATASET_CAP >= 1
    started = time.time()
    print(f"workers={WORKERS} delay={DELAY}s crawls={CC_CRAWLS} cap={DATASET_CAP}")
    return (
        Any,
        CACHE,
        Callable,
        CC_CRAWLS,
        CC_DATA,
        CC_INDEX,
        CUTOFF,
        Counter,
        DATAGOV,
        DATASET_CAP,
        DELAY,
        LIL,
        OLD,
        OUT,
        SEED,
        SOCRATA,
        ThreadPoolExecutor,
        UA,
        WAYBACK,
        WAYBACK_SAMPLE,
        WORKERS,
        csv,
        fuzz,
        gzip,
        hashlib,
        io,
        json,
        pd,
        process,
        random,
        re,
        requests,
        started,
        time,
        zipfile,
    )


@app.cell
def _(
    Any,
    CACHE,
    Callable,
    DELAY,
    ThreadPoolExecutor,
    UA,
    WORKERS,
    hashlib,
    re,
    requests,
    time,
):
    from dataclasses import dataclass

    @dataclass
    class Got:
        """One HTTP answer. status 0 means no answer at all (timeout, reset, DNS)."""

        status: int
        body: bytes
        location: str
        error: str

    def fetch(
        url: str,
        params: dict[str, str] | None = None,
        *,
        headers: dict[str, str] | None = None,
        tries: int = 3,
        max_bytes: int = 4_000_000,
        redirects: bool = True,
        timeout: float = 60,
    ) -> Got:
        """GET with a polite pause, bounded retries on 0/429/5xx (and CloudFront's 403 throttle)."""
        assert 1 <= tries <= 6
        last = Got(0, b"", "", "not tried")
        for attempt in range(tries):
            try:
                with requests.get(
                    url,
                    params=params,
                    headers={"User-Agent": UA, **(headers or {})},
                    timeout=timeout,
                    stream=True,
                    allow_redirects=redirects,
                ) as r:
                    body = r.raw.read(max_bytes, decode_content=True) or b""
                    last = Got(r.status_code, body, r.headers.get("Location", ""), "")
            except (requests.RequestException, OSError) as e:
                last = Got(0, b"", "", type(e).__name__)
            time.sleep(DELAY)
            throttled = last.status == 403 and b"could not be satisfied" in last.body
            if last.status not in (0, 429) and last.status < 500 and not throttled:
                return last
            time.sleep(2 ** (attempt + 1))
        return last

    def cached(
        url: str,
        params: dict[str, str] | None = None,
        *,
        headers: dict[str, str] | None = None,
        tries: int = 3,
        max_bytes: int = 4_000_000,
        timeout: float = 60,
        check: Callable[[bytes], bool] | None = None,
    ) -> bytes | None:
        """fetch() for sources that don't change between runs (archives, old crawls).

        Keeps only 2xx answers that pass `check`: a server can cut a body short and still say 200."""
        key = hashlib.sha1((url + repr(sorted((params or {}).items())) + repr(headers)).encode()).hexdigest()
        path = CACHE / key
        if path.exists():
            return path.read_bytes()
        for _attempt in range(3):
            got = fetch(url, params, headers=headers, tries=tries, max_bytes=max_bytes, timeout=timeout)
            if not 200 <= got.status < 300:
                return None
            if check is None or check(got.body):
                break
        else:
            return None
        path.write_bytes(got.body)
        return got.body

    def parallel(fn: Callable[[Any], Any], items: list) -> list:
        with ThreadPoolExecutor(WORKERS) as ex:
            return list(ex.map(fn, items))

    def norm(title: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()

    return Got, cached, fetch, norm, parallel


@app.cell
def _(mo):
    mo.md(r"""
    ## 1. The list

    **List A: HealthData.gov as Data.gov carried it (early 2025).** Until this year, Data.gov's HHS records were
    harvested from HealthData.gov's own `data.json`. Harvard Library Innovation Lab archived every Data.gov record,
    with copies of its files, between November 2024 and February 2025. We take the HHS records from that archive and
    keep those whose landing page was on healthdata.gov: the datasets whose address broke on December 10. The others
    already pointed at data.cdc.gov, data.cms.gov and similar sites.
    """)
    return


@app.cell
def _(DATASET_CAP, LIL, cached, csv, io, json, norm, parallel, pd, re, zipfile):
    _zip = cached(f"{LIL}/metadata.csv.zip", timeout=300, max_bytes=200_000_000)
    assert _zip is not None, "could not download Harvard LIL's metadata.csv.zip"
    with zipfile.ZipFile(io.BytesIO(_zip)) as _z:
        _text = _z.read(_z.namelist()[0]).decode("utf-8")
    _hhs = [
        r
        for r in csv.DictReader(io.StringIO(_text))
        if r["organization"] == "U.S. Department of Health & Human Services"
    ]
    print(f"Harvard LIL archive: {len(_hhs):,} HHS records")

    def _lil_row(row: dict[str, str]) -> dict | None:
        raw = cached(f"{LIL}/{row['metadata_path']}")
        if raw is None:
            return None
        meta = json.loads(raw)
        m = meta["signed_metadata"]["data_gov_metadata"]
        extras = {e["key"]: e["value"] for e in m.get("extras", [])}
        landing = str(extras.get("landingPage", ""))
        hd_id = re.search(r"healthdata\.gov/(?:d/|.+/)([a-z0-9]{4}-[a-z0-9]{4})$", landing)
        formats = {(r.get("format") or "").lower() for r in m.get("resources", [])}
        files = [
            z["filename"]
            for z in meta["zip_entries"]
            if z["filename"].startswith("data/files/") and not z["filename"].endswith((".html", ".htm"))
        ]
        return {
            "hd_id": hd_id.group(1) if hd_id else None,
            "title": m["title"],
            "landing": landing,
            "hosted": "healthdata.gov" in landing,
            "formats": formats,
            "lil_files": len(files),
            "lil_url": f"{LIL}/{row['collection_path'].replace('.json', '.zip')}",
        }

    _rows = parallel(_lil_row, _hhs[:DATASET_CAP])
    list_a_all = pd.DataFrame([r for r in _rows if r is not None])
    print(f"read {len(list_a_all):,} records ({sum(r is None for r in _rows)} unreadable)")

    _data_fmts = {"csv", "json", "xml", "rdf", "xls", "xlsx", "zip", "api"}

    def _kind(formats: set[str]) -> str:
        if formats & _data_fmts:
            return "data"
        if formats & {"pdf", "doc", "docx", "text"}:
            return "document"
        return "page or link"

    list_a_all["kind"] = list_a_all["formats"].map(_kind)
    list_a = list_a_all[list_a_all["hosted"]].copy()
    list_a["key"] = list_a["hd_id"].fillna(list_a["landing"])
    list_a = list_a.drop_duplicates("key")
    list_a["norm"] = list_a["title"].map(norm)
    _table = pd.crosstab(list_a_all["hosted"], list_a_all["kind"], margins=True)
    print("List A, by landing page on healthdata.gov (rows) and kind:\n" + _table.to_string())
    _table
    return list_a, list_a_all


@app.cell
def _(mo):
    mo.md(r"""
    **List B: what was live on healthdata.gov in late 2026.** Common Crawl's November and December crawls captured
    healthdata.gov pages. The December crawl ran from December 1 to 14, so it caught the site on both sides of the
    shutdown. We keep dataset pages captured **before** December 10, then read each page's archived copy, which
    carries Socrata's own record: title, asset type, publisher and, for link-only assets, the external address.
    Common Crawl samples a site rather than taking all of it, so List B is a sample of the late-2026 catalog.
    """)
    return


@app.cell
def _(CC_CRAWLS, CC_INDEX, CUTOFF, cached, json, pd, re, time):
    _captures = []
    crawl_failures = []
    _index = {"url": "healthdata.gov/*", "output": "json"}

    def _whole_jsonl(body: bytes) -> bool:
        try:
            return all(json.loads(line) is not None for line in body.decode().splitlines() if line)
        except (ValueError, UnicodeDecodeError):
            return False

    for _crawl in CC_CRAWLS:
        _pages_raw = cached(
            f"{CC_INDEX}/{_crawl}-index", _index | {"showNumPages": "true"}, tries=6, timeout=150, check=_whole_jsonl
        )
        if _pages_raw is None:
            crawl_failures.append(f"{_crawl}: page count")
            continue
        _pages = json.loads(_pages_raw)["pages"]
        assert 0 < _pages < 50
        _todo = list(range(_pages))
        # The index server is often overloaded (502/504). Retry failed pages in up to 4 rounds, a minute apart.
        for _round in range(4):
            _failed = []
            for _p in _todo:
                _raw = cached(
                    f"{CC_INDEX}/{_crawl}-index", _index | {"page": str(_p)}, tries=6, timeout=150, check=_whole_jsonl
                )
                if _raw is None:
                    _failed.append(_p)
                    continue
                _captures += [dict(json.loads(line), crawl=_crawl) for line in _raw.decode().splitlines() if line]
            _todo = _failed
            if not _todo:
                break
            time.sleep(60)
        crawl_failures += [f"{_crawl}: index page {_p}" for _p in _todo]
    captures = pd.DataFrame(_captures)
    captures["before"] = captures["timestamp"] < CUTOFF
    _id = r"healthdata\.gov/(?!api/|d/|download/|resource/)[^/]+/[^/?]+/([a-z0-9]{4}-[a-z0-9]{4})(?:[/?]|$)"
    captures["page_id"] = captures["url"].str.extract(_id, flags=re.I)[0]
    _api = r"healthdata\.gov/(?:api/(?:v3/)?views/|resource/|download/)([a-z0-9]{4}-[a-z0-9]{4})"
    captures["data_id"] = captures["url"].str.extract(_api)[0]
    print(f"{len(captures):,} captures in {CC_CRAWLS}; failed index pages: {crawl_failures or 'none'}")
    captures.groupby(["crawl", "before", "status"]).size().unstack(fill_value=0)
    return captures, crawl_failures


@app.cell
def _(mo):
    mo.md(r"""
    The same crawl after the shutdown shows the switch. Every healthdata.gov page Common Crawl fetched on or after
    December 10 is counted by its status:
    """)
    return


@app.cell
def _(captures):
    _after = captures[~captures["before"]]
    switch = _after.groupby(_after["timestamp"].str[:8])["status"].value_counts().unstack(fill_value=0)
    _before = captures[captures["before"] & captures["crawl"].eq("CC-MAIN-2026-51")]["status"].value_counts().to_dict()
    print(f"December crawl before Dec 10, by status: {_before}\nOn or after Dec 10, by day and status:\n{switch}")
    switch
    return (switch,)


@app.cell
def _(CC_DATA, DATASET_CAP, cached, captures, gzip, json, norm, parallel, pd):
    _ok = captures[captures["before"] & captures["page_id"].notna() & (captures["status"] == "200")]
    _latest = _ok.sort_values("timestamp").groupby("page_id").tail(1).head(DATASET_CAP)

    def _core_view(html: str) -> dict | None:
        """Socrata embeds the asset's record as a JSON object after "coreView":. Read it with a JSON decoder."""
        i = html.find('"coreView":{')
        if i < 0:
            return None
        return json.JSONDecoder().raw_decode(html, i + len('"coreView":'))[0]

    def _whole_gzip(body: bytes) -> bool:
        try:
            return len(gzip.decompress(body)) > 0
        except (OSError, EOFError):
            return False

    def _page_record(cap: dict) -> dict:
        start, length = int(cap["offset"]), int(cap["length"])
        raw = cached(
            f"{CC_DATA}/{cap['filename']}",
            headers={"Range": f"bytes={start}-{start + length - 1}"},
            tries=5,
            check=_whole_gzip,
        )
        out = {"hd_id": cap["page_id"], "cc_url": cap["url"], "cc_timestamp": cap["timestamp"], "read": False}
        if raw is None:
            return out
        html = gzip.decompress(raw).decode("utf-8", "replace")
        view = _core_view(html)
        if view is None:
            return out
        meta = view.get("metadata") or {}
        points = [u for p in meta.get("additionalAccessPoints") or [] for u in (p.get("urls") or {}).values()]
        common = (meta.get("custom_fields") or {}).get("Common Core") or {}
        return out | {
            "read": True,
            "title": view.get("name", ""),
            "asset_type": view.get("assetType", ""),
            "category": view.get("category", ""),
            "publisher": common.get("Publisher", ""),
            "external_url": points[0] if points else "",
        }

    list_b = pd.DataFrame(parallel(_page_record, _latest.to_dict("records")))
    _unread = int((~list_b["read"]).sum())
    list_b = list_b[list_b["read"]].copy()
    list_b["norm"] = list_b["title"].map(norm)
    list_b["key"] = list_b["hd_id"]
    print(f"List B: {len(list_b):,} dataset pages read from Common Crawl ({_unread} could not be read)")
    _table = pd.crosstab(list_b["category"], list_b["asset_type"], margins=True).sort_values("All", ascending=False)
    print("List B, by category and asset type:\n" + _table.head(12).to_string())
    _table
    return (list_b,)


@app.cell
def _(mo):
    mo.md(r"""
    In Socrata's terms, `dataset` is a table HealthData.gov served itself, `file` is an uploaded document,
    `href` is a catalog entry that only points somewhere else, and `story` is a web page. Only the first two kept
    their content on healthdata.gov.

    **How much the two lists overlap** says how much the catalog changed between early 2025 and late 2026:
    """)
    return


@app.cell
def _(list_a, list_b, pd):
    _a = set(list_a["hd_id"].dropna())
    _b = set(list_b["hd_id"])
    overlap = pd.DataFrame(
        {
            "count": [len(list_a), len(_a), len(_b), len(_a & _b)],
        },
        index=[
            "List A records with a healthdata.gov landing page",
            "  ... of which carry a healthdata.gov ID",
            "List B pages (late 2026)",
            "IDs in both lists",
        ],
    )
    print(overlap.to_string())
    overlap
    return (overlap,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 2. Old addresses today

    For every dataset with a healthdata.gov ID we request two addresses a script or bookmark would have used: the
    landing page `/d/<id>` and the SODA API `/resource/<id>.json`. We don't follow redirects, so a redirect shows up
    as one.
    """)
    return


@app.cell
def _(OLD, fetch, list_a, list_b, parallel, pd):
    _ids = sorted(set(list_a["hd_id"].dropna()) | set(list_b["hd_id"]))

    def _probe(hd_id: str) -> dict:
        page = fetch(f"{OLD}/d/{hd_id}", redirects=False, max_bytes=20_000)
        api = fetch(f"{OLD}/resource/{hd_id}.json", redirects=False, max_bytes=20_000)
        return {
            "hd_id": hd_id,
            "page_status": page.status,
            "page_redirect": page.location,
            "api_status": api.status,
            "api_redirect": api.location,
            "api_retired_code": b"healthdata.endpoint.retired" in api.body,
        }

    old_urls = pd.DataFrame(parallel(_probe, _ids))
    old_summary = pd.DataFrame(
        {
            "IDs checked": [len(old_urls)],
            "landing page 404": [int((old_urls["page_status"] == 404).sum())],
            "API 404": [int((old_urls["api_status"] == 404).sum())],
            "API says 'endpoint retired'": [int(old_urls["api_retired_code"].sum())],
            "any redirect": [int(((old_urls["page_redirect"] != "") | (old_urls["api_redirect"] != "")).sum())],
            "no answer": [int(((old_urls["page_status"] == 0) | (old_urls["api_status"] == 0)).sum())],
        }
    )
    old_summary
    return old_summary, old_urls


@app.cell
def _(mo):
    mo.md(r"""
    ## 3. Does Data.gov have a record?

    We download Data.gov's whole HHS catalog through its search API (about 11,000 records) and match each dataset
    by title. An exact match after lower-casing and dropping punctuation counts first; otherwise the closest HHS title
    counts if it scores 90 or more on rapidfuzz's `token_sort_ratio`. A dataset with no HHS match is then searched
    across all of Data.gov, which finds copies that state and city portals keep. Data.gov drops identifiers from
    HealthData.gov, so title is the only key; the hand check at the end measures how often that misses.
    """)
    return


@app.cell
def _(DATAGOV, fetch, json, norm, pd):
    _records = []
    _after = None
    for _page in range(30):
        _params = {"org_slug": "hhs", "per_page": "1000", "sort": "last_harvested_date"}
        if _after:
            _params["after"] = _after
        _got = fetch(f"{DATAGOV}/api/v1/search", _params, timeout=180, max_bytes=200_000_000)
        assert _got.status == 200, f"Data.gov search failed: {_got.status} {_got.error}"
        _d = json.loads(_got.body)
        _records += _d["results"]
        _after = _d.get("after")
        if not _after or not _d["results"]:
            break
    datagov = pd.DataFrame(
        {
            "dg_slug": [r["slug"] for r in _records],
            "dg_title": [r["dcat"].get("title", "") for r in _records],
            "dg_distributions": [r["dcat"].get("distribution") or [] for r in _records],
        }
    )
    datagov["norm"] = datagov["dg_title"].map(norm)
    _mentions = sum("healthdata.gov" in json.dumps(r["dcat"]) for r in _records)
    print(f"Data.gov HHS records today: {len(datagov):,}; records that still mention healthdata.gov: {_mentions}")
    return (datagov,)


@app.cell
def _(DATAGOV, datagov, fetch, fuzz, json, list_a, list_b, norm, parallel, pd, process):
    _by_norm = dict(zip(datagov["norm"], datagov.index, strict=False))
    _choices = datagov["norm"].tolist()

    def _match(title_norm: str) -> tuple[str, int | None, float]:
        if title_norm in _by_norm:
            return "exact", _by_norm[title_norm], 100.0
        best = process.extractOne(title_norm, _choices, scorer=fuzz.token_sort_ratio, score_cutoff=90)
        if best:
            return "close title", best[2], float(best[1])
        return "none", None, 0.0

    def _elsewhere(title: str) -> str:
        got = fetch(f"{DATAGOV}/api/v1/search", {"q": title, "per_page": "5"}, timeout=90)
        if got.status != 200:
            return f"search failed ({got.status})"
        for r in json.loads(got.body).get("results", []):
            if fuzz.token_sort_ratio(norm(title), norm(r["dcat"].get("title", ""))) >= 90:
                return (r.get("organization") or {}).get("slug", "?")
        return ""

    _rows = []
    for _name, _list in (("A: early 2025", list_a), ("B: late 2026", list_b)):
        for _r in _list.to_dict("records"):
            _how, _idx, _score = _match(_r["norm"])
            _rows.append(
                {
                    "list": _name,
                    "key": _r["key"],
                    "hd_id": _r["hd_id"],
                    "title": _r["title"],
                    "kind": _r.get("kind") or _r.get("asset_type"),
                    "match": _how,
                    "score": _score,
                    "dg_slug": datagov.at[_idx, "dg_slug"] if _idx is not None else "",
                    "dg_title": datagov.at[_idx, "dg_title"] if _idx is not None else "",
                    "dg_distributions": datagov.at[_idx, "dg_distributions"] if _idx is not None else [],
                }
            )
    matched = pd.DataFrame(_rows)
    _todo = matched.index[matched["match"] == "none"].tolist()
    matched["elsewhere_org"] = ""
    matched.loc[_todo, "elsewhere_org"] = parallel(_elsewhere, matched.loc[_todo, "title"].tolist())
    _table = pd.crosstab(matched["list"], matched["match"], margins=True)
    print(_table.to_string())
    _table
    return (matched,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 4. Do the links work, and is there an API?

    For each dataset Data.gov matched, we request up to three of the record's resource links (the download URL, or
    the access URL when there is none). Each answer falls in one of four groups: **works** (2xx or 3xx), **blocked**
    (403, 401, 429, or a 202 bot-check page: the server refused a script, which says nothing about whether a person
    gets through), **dead** (404 or 410), or **error** (anything else, or no answer). A dataset takes the best group
    among its links. A link counts as an
    **API** if it is a queryable endpoint rather than a file: a Socrata `/resource/` or `/api/` address, an `api.`
    host, or a distribution whose format says API. That is the replacement a script would need.

    For List B's link-only (`href`) assets the data never lived on healthdata.gov, so we also test the external
    address the old record pointed to.
    """)
    return


@app.cell
def _(fetch, list_b, matched, parallel, pd, re):
    _api = re.compile(r"/resource/[a-z0-9]{4}-[a-z0-9]{4}|/api/|//api\.|/query\b|odata|graphql", re.I)

    def _links(dists: object) -> list[tuple[str, bool]]:
        out = []
        for d in dists if isinstance(dists, list) else []:
            url = d.get("downloadURL") or d.get("accessURL") or ""
            fmt = f"{d.get('format', '')} {d.get('mediaType', '')}".lower()
            if url.startswith("http"):
                out.append((url, bool(_api.search(url)) or "api" in fmt))
        return out[:3]

    _rank = ["works", "blocked", "dead", "error", "no link"]

    def _outcome(status: int) -> str:
        if status in (202, 401, 403, 429):
            return "blocked"
        if 200 <= status < 400:
            return "works"
        return "dead" if status in (404, 410) else "error"

    def _check(dists: object) -> dict:
        links = _links(dists)
        answers = [(_outcome(fetch(u, max_bytes=65_536, tries=2).status), is_api) for u, is_api in links]
        return {
            "links": len(links),
            "link": min((o for o, _ in answers), key=_rank.index, default="no link"),
            "api_listed": any(a for _, a in links),
            "api_works": any(o == "works" and a for o, a in answers),
        }

    _hit = matched["match"] != "none"
    _checks = parallel(_check, matched.loc[_hit, "dg_distributions"].tolist())
    links = matched.copy()
    for _col, _empty in (("links", 0), ("link", "no record"), ("api_listed", False), ("api_works", False)):
        links[_col] = _empty
        links.loc[_hit, _col] = [c[_col] for c in _checks]

    _href = list_b[(list_b["asset_type"] == "href") & (list_b["external_url"].str.startswith("http"))]
    _ext = parallel(lambda u: fetch(u, max_bytes=65_536, tries=2).status, _href["external_url"].tolist())
    href_check = pd.DataFrame({"hd_id": _href["hd_id"], "external_url": _href["external_url"], "status": _ext})
    href_check["outcome"] = href_check["status"].map(_outcome)
    href_check["host"] = href_check["external_url"].str.extract(r"https?://([^/]+)")[0]
    print(f"link-only assets in List B: {len(href_check)}; external: {href_check['outcome'].value_counts().to_dict()}")
    _top = href_check["host"].value_counts().index[:10]
    _table = pd.crosstab(href_check["host"], href_check["outcome"], margins=True).loc[[*_top, "All"]]
    print("External targets of link-only records, top hosts:\n" + _table.to_string())
    _table
    return href_check, links


@app.cell
def _(mo):
    mo.md(r"""
    ## 5. Historical copies

    Three public places might still hold a copy:

    - **Harvard LIL's Data.gov archive** (List A only): the files it downloaded in early 2025, not counting saved
      HTML pages.
    - **Common Crawl**: a capture of the dataset's data endpoint (`/api/views/<id>/rows.*`, `/resource/<id>`,
      `/api/v3/views/<id>/query.*` or `/download/<id>`) in the crawls above. List B's archived page is itself a copy of
      the metadata, so we count only data endpoints here.
    - **The Wayback Machine**: its availability API, for a seeded sample of datasets that kept a table on
      healthdata.gov, asked for `rows.csv` as of December 9. It answers slowly and sometimes not at all, so this is a
      sample, and "no answer" is reported as its own row.
    """)
    return


@app.cell
def _(
    SEED,
    WAYBACK,
    WAYBACK_SAMPLE,
    captures,
    fetch,
    href_check,
    json,
    links,
    list_a,
    list_b,
    random,
):
    _cc_data = set(captures.loc[captures["before"] & (captures["status"] == "200"), "data_id"].dropna())
    history = links.copy()
    _lil_files = dict(zip(list_a["key"], list_a["lil_files"], strict=False))
    history["lil_copy"] = history["key"].map(_lil_files).fillna(0).astype(int) > 0
    history["cc_data_copy"] = history["hd_id"].isin(_cc_data)
    history["external"] = history["hd_id"].map(dict(zip(href_check["hd_id"], href_check["outcome"], strict=False)))
    history["external"] = history["external"].fillna("")

    _tables = sorted(
        set(list_a.loc[list_a["kind"] == "data", "hd_id"].dropna())
        | set(list_b.loc[list_b["asset_type"] == "dataset", "hd_id"])
    )
    _sample = random.Random(SEED).sample(_tables, min(WAYBACK_SAMPLE, len(_tables)))

    def _wayback(hd_id: str) -> str:
        got = fetch(WAYBACK, {"url": f"healthdata.gov/api/views/{hd_id}/rows.csv", "timestamp": "20261209"}, timeout=60)
        if got.status != 200 or not got.body.lstrip().startswith(b"{"):
            return "no answer"
        d = json.loads(got.body)
        snap = (d.get("archived_snapshots") or {}).get("closest") or {}
        if snap.get("status") == "200":
            return f"copy {snap['timestamp'][:8]}"
        return "no answer" if d.get("error") else "none"

    wayback = {i: _wayback(i) for i in _sample}
    history["wayback"] = history["hd_id"].map(wayback).fillna("not sampled")
    print({k: sum(v.startswith(k) for v in wayback.values()) for k in ("copy", "none", "no answer")})
    return history, wayback


@app.cell
def _(mo):
    mo.md(r"""
    ## Results
    """)
    return


@app.cell
def _(href_check, history, old_summary, pd, wayback):
    def _pct(n: int, d: int) -> str:
        return f"{n:,} of {d:,} ({100 * n / d:.0f}%)" if d else "0"

    def _summary(df: pd.DataFrame) -> dict[str, str]:
        n = len(df)
        hit = df["match"] != "none"
        ext = df["external"].isin(["works", "blocked"])
        nowhere = ~hit & (df["elsewhere_org"] == "") & ~df["lil_copy"] & ~df["cc_data_copy"] & ~ext
        return {
            "datasets": f"{n:,}",
            "Data.gov HHS record": _pct(int(hit.sum()), n),
            "  exact title": _pct(int((df["match"] == "exact").sum()), n),
            "  a resource link works": _pct(int((df["link"] == "works").sum()), n),
            "  links only blocked our script": _pct(int((df["link"] == "blocked").sum()), n),
            "  an API link is listed": _pct(int(df["api_listed"].sum()), n),
            "  an API link works": _pct(int(df["api_works"].sum()), n),
            "no HHS record, copy on another Data.gov publisher": _pct(int((df["elsewhere_org"] != "").sum()), n),
            "Harvard LIL file copy (early 2025)": _pct(int(df["lil_copy"].sum()), n),
            "Common Crawl data copy": _pct(int(df["cc_data_copy"].sum()), n),
            "link-only record, external target works": _pct(int((df["external"] == "works").sum()), n),
            "link-only record, external target blocked our script": _pct(int((df["external"] == "blocked").sum()), n),
            "found nowhere we looked": _pct(int(nowhere.sum()), n),
        }

    results = pd.DataFrame({name: _summary(g) for name, g in history.groupby("list")})
    _kinds = {f"{name} / {kind}": _summary(g) for (name, kind), g in history.groupby(["list", "kind"])}
    results_by_kind = pd.DataFrame(_kinds).T[
        [
            "datasets",
            "Data.gov HHS record",
            "  a resource link works",
            "Harvard LIL file copy (early 2025)",
            "found nowhere we looked",
        ]
    ]
    _w = list(wayback.values())
    wayback_summary = {
        "sampled": len(_w),
        "Wayback copy on or before Dec 9": sum(v.startswith("copy") for v in _w),
        "no copy": sum(v == "none" for v in _w),
        "no answer": sum(v == "no answer" for v in _w),
    }
    print("=== HEADLINE ===")
    print(results.to_string())
    print("\n=== BY KIND ===")
    print(results_by_kind.to_string())
    print("\n=== OLD ADDRESSES ===")
    print(old_summary.to_string(index=False))
    print("\n=== WAYBACK SAMPLE ===", wayback_summary)
    print("=== LINK-ONLY (href) ASSETS: external address", href_check["outcome"].value_counts().to_dict())
    results
    return results, results_by_kind, wayback_summary


@app.cell
def _(results_by_kind):
    results_by_kind
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Hand check

    Title matching can miss a dataset that Data.gov renamed. `hand_check.csv` holds a seeded sample of datasets
    the matcher found no HHS record for, each searched by hand on Data.gov with shorter keywords, the publisher's own
    site, and the agency name. `found` is `yes` (an HHS record under another title), `elsewhere` (another
    publisher's record on Data.gov) or `no`.
    """)
    return


@app.cell
def _(Counter, OUT, SEED, history, pd):
    from pathlib import Path as _Path

    _misses = history[history["match"] == "none"]
    _sample = _misses.sample(min(30, len(_misses)), random_state=SEED)[["list", "key", "hd_id", "title", "kind"]]
    _sample.to_csv(OUT / "hand_check_sample.csv", index=False)
    _sheet = _Path(__file__).parent / "hand_check.csv"
    hand = pd.read_csv(_sheet) if _sheet.exists() else pd.DataFrame(columns=["key", "found", "where"])
    print(f"hand check of {len(hand)} misses:", dict(Counter(hand["found"].astype(str))))
    hand
    return (hand,)


@app.cell
def _(
    OUT,
    captures,
    crawl_failures,
    history,
    href_check,
    old_urls,
    started,
    switch,
    time,
):
    _cols = [
        "list", "key", "hd_id", "title", "kind", "match", "score", "dg_slug", "dg_title", "elsewhere_org",
        "links", "link", "api_listed", "api_works", "lil_copy", "cc_data_copy", "external", "wayback",
    ]  # fmt: skip
    history[_cols].to_csv(OUT / "datasets.csv", index=False)
    old_urls.to_csv(OUT / "old_urls.csv", index=False)
    href_check.to_csv(OUT / "href_external_links.csv", index=False)
    switch.to_csv(OUT / "common_crawl_after_shutdown.csv")
    captures.drop(columns=["before"]).to_csv(OUT / "common_crawl_captures.csv", index=False)
    print(f"crawl index pages that failed: {crawl_failures or 'none'}")
    print(f"done in {(time.time() - started) / 60:.1f} min; outputs in {OUT}")
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## What didn't work

    - **The Wayback Machine's capture of the catalog.** The issue asked for HealthData.gov's dataset list from a
      Wayback capture. `web.archive.org` reset every connection from the sandbox we ran in (an earlier spike,
      `agent-native-wayback/`, hit the same thing), so we used Harvard LIL's Data.gov archive and Common Crawl instead.
      `archive.org/wayback/available` did work, slowly, so Wayback appears only as a sample in step 5.
    - **A complete late-2026 list.** HealthData.gov's own catalog API is gone, and `catalog-old.data.gov` (which
      had a "healthdata-gov" harvest source) no longer answers. Common Crawl samples pages, so List B is partial.
    - **Matching by ID.** Neither Data.gov's new HHS records nor the HHS Data Inventory carry the old
      healthdata.gov IDs, so a renamed dataset can only be found by title or by hand.
    - **HHS's "official digital archives".** We found no public address for them, so they are not checked.
    """)
    return


if __name__ == "__main__":
    app.run()
