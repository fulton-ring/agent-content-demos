import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    mo.md(
        r"""
        # Which NOAA and NWS data products end in the next six months, and can you still get them?

        The question: which federal weather and climate data products have a published end date between today and
        **30 June 2027**, and for each one, does the replacement NOAA names serve the same data, and does a copy exist
        anywhere else?

        Two official lists answer the first half. The National Weather Service posts every **Service Change Notice
        (SCN)** and **Public Information Statement (PNS)** at [weather.gov/notification](https://www.weather.gov/notification),
        and NCEI posts its outages and product changes at [ncei.noaa.gov/alerts](https://www.ncei.noaa.gov/alerts).
        This notebook downloads both pages at run time, keeps the notices dated inside the window, sorts them by
        hand into retirements and everything else, reads each notice to check the replacement it names, then tests
        that replacement and looks for copies held by the Internet Archive, the Data Rescue Project and HIFLD Next.

        Run it with `./run.sh`. Every number in the README comes from `outputs/summary.json`, which this notebook
        writes.
        """
    )
    return (mo,)


@app.cell
def _():
    import concurrent.futures
    import datetime as dt
    import hashlib
    import io
    import json
    import os
    import random
    import re
    import time
    import zipfile
    from pathlib import Path

    import httpx
    import polars as pl
    import pypdf
    import shapefile

    RUN_DATE = dt.date.fromisoformat(os.environ.get("RUN_DATE", dt.datetime.now(dt.UTC).date().isoformat()))
    WINDOW_END = dt.date.fromisoformat(os.environ.get("WINDOW_END", "2027-06-30"))
    OUT = Path(os.environ.get("OUT_DIR", Path(__file__).parent / "outputs"))
    OUT.mkdir(parents=True, exist_ok=True)
    # NOMADS refuses curl's and httpx's default user agents, so send a plain one that says who we are.
    client = httpx.Client(
        headers={"User-Agent": "Mozilla/5.0 (compatible; noaa-nws-retirements/0.1; +https://github.com/fulton-ring/agent-content-demos)"},
        timeout=60,
        follow_redirects=True,
    )

    def get(url: str, ok: tuple[int, ...] = (200,), tries: int = 3, method: str = "GET") -> httpx.Response:
        """Fetch a URL, retrying network errors and 5xx up to `tries` times with backoff; fail loudly otherwise."""
        last: Exception | None = None
        for attempt in range(tries):
            try:
                r = client.request(method, url)
                if r.status_code in ok:
                    return r
                if r.status_code < 500 and r.status_code != 429:
                    raise RuntimeError(f"{url} returned {r.status_code}")
                last = RuntimeError(f"{url} returned {r.status_code}")
            except httpx.HTTPError as e:
                last = e
            time.sleep(5 * (attempt + 1))
        raise RuntimeError(f"{url} failed after {tries} tries: {last}")

    def status(url: str) -> int:
        """HTTP status of a HEAD request (0 if the host can't be reached), for existence checks."""
        try:
            return client.head(url).status_code
        except httpx.HTTPError:
            return 0

    print(f"window: {RUN_DATE} to {WINDOW_END}")
    return (
        OUT,
        Path,
        RUN_DATE,
        WINDOW_END,
        concurrent.futures,
        dt,
        get,
        hashlib,
        io,
        json,
        os,
        pl,
        pypdf,
        random,
        re,
        shapefile,
        status,
        time,
        zipfile,
    )


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 1. The NWS notice list

        The notification page is one long HTML list, newest first, with a heading per year. Each entry is a link to
        a PDF whose title ends with the effective date, for example *"SCN26-110: Experimental NWS Graphics site ...
        discontinued effective on or about January 26,2027"*. We take the 2026 SCN and PNS lists, read the last date
        in each title as its effective date, and keep the newest entry for each notice number (updates repeat it).
        """
    )
    return


@app.cell
def _(RUN_DATE, WINDOW_END, dt, get, pl, re):
    import html as _html

    _page = get("https://www.weather.gov/notification").text
    _months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    _month_no = {m[:3].lower(): i + 1 for i, m in enumerate(_months)}
    _date_re = re.compile(r"\b(" + "|".join(m[:3] for m in _months) + r")[a-z]*\.?\s+(\d{1,2}),\s*(\d{4})")
    _month_re = re.compile(r"\b(" + "|".join(_months) + r")\s+(\d{4})\b")

    def _effective(title: str) -> dt.date | None:
        days = _date_re.findall(title)
        if days:
            mon, day, year = days[-1]
            return dt.date(int(year), _month_no[mon[:3].lower()], int(day))
        months = _month_re.findall(title)
        if months:
            mon, year = months[-1]
            return dt.date(int(year), _month_no[mon[:3].lower()], 1)
        return None

    _rows = []
    for _heading in ("Public Information Statements 2026", "Service Change Notices 2026"):
        _start = _page.find(_heading)
        assert _start > 0, f"heading {_heading!r} not found: the page layout changed"
        _end = _page.find("<h2", _start + 50)
        for _li in re.findall(r"<li>(.*?)</li>", _page[_start:_end], re.S):
            _text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", _html.unescape(_li))).strip()
            _id = re.search(r"\b((?:SCN|PNS)\d{2}-\d+)", _text)
            _pdf = re.search(r'href="([^"]+\.pdf)"', _li)
            if not _id or not _pdf:
                continue
            _rows.append(
                {
                    "id": _id.group(1),
                    "title": _text.split(":", 1)[1].strip() if ":" in _text else _text,
                    "effective": _effective(_text),
                    "pdf": "https://www.weather.gov" + _pdf.group(1) if _pdf.group(1).startswith("/") else _pdf.group(1),
                }
            )

    notices = pl.DataFrame(_rows).unique("id", keep="first", maintain_order=True)
    in_window = notices.filter(pl.col("effective").is_between(RUN_DATE, WINDOW_END))
    print(f"2026 notices listed: {notices.height}; with an effective date {RUN_DATE} to {WINDOW_END}: {in_window.height}")
    in_window.select("id", "effective", "title")
    return in_window, notices


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 2. The NCEI alerts page

        NCEI's alerts are an HTML table: title, start, end and message. We keep every alert that hasn't ended
        before the run date.
        """
    )
    return


@app.cell
def _(RUN_DATE, dt, get, pl, re):
    import html as _html

    _page = get("https://www.ncei.noaa.gov/alerts").text
    _rows = []
    for _tr in re.findall(r"<tr[^>]*>(.*?)</tr>", _page, re.S):
        _cells = [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", _html.unescape(c))).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", _tr, re.S)
        ]
        if len(_cells) < 4:
            continue
        _dates = [re.search(r"(\d{2})/(\d{2})/(\d{4})", c) for c in _cells[1:3]]
        if not all(_dates):
            continue
        _start, _end = (dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))) for m in _dates if m)
        _rows.append({"id": "NCEI: " + _cells[0], "title": _cells[0], "start": _start, "effective": _end, "message": _cells[3]})
    assert _rows, "no NCEI alerts parsed: the page layout changed"
    ncei_alerts = pl.DataFrame(_rows).filter(pl.col("effective") >= RUN_DATE)
    print(f"NCEI alerts still open on {RUN_DATE}: {ncei_alerts.height}")
    ncei_alerts.select("title", "start", "effective")
    return (ncei_alerts,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 3. Which of these are retirements?

        Most notices in the window add or upgrade something. We sorted each one by hand after reading its PDF, into:

        - **retirement**: a product, file, site or access path stops;
        - **pause**: it stops for a stated period and is due back;
        - **access change**: the data stays but the way to reach it changes;
        - **not a retirement**: a new product, an upgrade or a format change.

        For each retirement we copy the replacement the notice names and a short quote that must appear in the
        notice's own text. The next cell downloads every PDF and checks the quote, so a misread notice fails here.
        Two notices dated before the window are added because they are pauses that end inside it. A notice in the
        window that isn't in this table is printed as **untriaged** for the next run to sort.
        """
    )
    return


@app.cell
def _(in_window, ncei_alerts, notices, pl):
    triage = {
        # id: (kind, product, replacement the notice names, quote from the notice)
        "SCN26-93": (
            "retirement",
            "NHC Tropical Cyclone Surface Wind Field Graphic",
            "TC Track Forecast Cone graphic and NHC GIS files",
            "can be found on the TC Track Forecast Cone Graphic",
        ),
        "SCN26-110": (
            "retirement",
            "Experimental NWS Graphics site (weather.gov/erh/gis)",
            "NWS GIS Viewer, NDFD, NWS data catalog, WPC graphics",
            "All other existing sources and graphics for weather hazards",
        ),
        "SCN26-113": (
            "retirement",
            "HRRR/HRRRDAS 08 UTC 1-hour files on NOMADS",
            "the same files for the 17 UTC cycle",
            "terminating the corresponding daily files for the 0800 UTC cycle",
        ),
        "SCN26-111": (
            "retirement",
            "WPC Significant River Flood Outlook (SRFO)",
            "Flood Hazard Outlook (FHO)",
            "The SRFO will no longer be available after January 20, 2027",
        ),
        "SCN26-106": (
            "retirement",
            "Central Pacific Tropical Weather Outlook text, graphic and GIS file",
            "Eastern Pacific TWO and its GIS file",
            "The separate GIS file for the Central Pacific basin TWO will no longer be available",
        ),
        "PNS26-78": (
            "pause",
            "NHC Atlantic and East Pacific Tropical Weather Discussions",
            "none; resumes about May 3, 2027",
            "expected to resume on or about May 3, 2027",
        ),
        "PNS26-77": (
            "pause",
            "WPC Hawaii Extended Forecast Discussion",
            "NWS Honolulu Area Forecast Discussion",
            "Honolulu (HFO) Area Forecast",
        ),
        "PNS26-81": (
            "access change",
            "NOMADS at nomads.ncep.noaa.gov",
            "nomads.hpc.noaa.gov",
            "from nomads.ncep.noaa.gov to nomads.hpc.noaa.gov",
        ),
        "SCN26-80": (
            "access change",
            "Older TLS 1.2 cipher suites on 26 NWS web hosts",
            "clients that support the newer ciphers",
            "will no longer support less secure cipher suites",
        ),
        "SCN26-54": (
            "not a retirement",
            "NEXRAD Level II adds Long-Term average Reflectivity",
            "",
            "will be disseminated in the Level 2 data stream",
        ),
        "SCN26-104": (
            "not a retirement",
            "Aviation products switch VOR to airport reference points",
            "",
            "to three-letter FAA airport identifiers",
        ),
        "SCN26-105": ("not a retirement", "Red Flag Warning format change", "", ""),
        "SCN26-114": ("not a retirement", "New TAF at Ford Airport", "", ""),
        "SCN26-112": ("not a retirement", "National Hydrologic Discussion goes operational", "", ""),
        "SCN26-109": ("not a retirement", "EDDI goes operational", "", ""),
        "SCN26-102": ("not a retirement", "CPC teleconnection products upgrade", "", ""),
        "PNS19-36": ("not a retirement", "Comment period on the experimental Winter Storm Outlook", "", ""),
        "PNS21-68": ("not a retirement", "Comment period on the experimental avalanche weather page", "", ""),
        "NCEI: SED Updates Paused": (
            "pause",
            "NCEI Storm Events Database updates",
            "none named; NWS says no data lost",
            "SED data will not be updated until early 2027",
        ),
        "NCEI: GOES-R SEISS Data Migration": (
            "retirement",
            "GOES-R SEISS legacy access at data.ngdc.noaa.gov",
            "Space Weather Portal (SPOT)",
            "Legacy access through data.ngdc.noaa.gov will continue until December 31st, 2026",
        ),
        "NCEI: GOES-Mag Data Migration": (
            "retirement",
            "GOES-R magnetometer legacy access",
            "Space Weather Portal (SPOT)",
            "All GOES-R series MAG data have been migrated",
        ),
        "NCEI: HDGM Transition": (
            "retirement",
            "High Definition Geomagnetic Model (HDGM, HDGRT)",
            "Monarch Magnetics (commercial)",
            "available through Monarch Magnetics, a private commercial entity",
        ),
        "NCEI: Data Access Delays": (
            "access change",
            "NCEI portals, maps and folders during cloud move",
            "none; temporary",
            "Many access portals, interactive maps, and data folders are currently unavailable",
        ),
        "NCEI: Explore new homepage": ("not a retirement", "NCEI beta homepage", "", ""),
    }
    _ongoing = notices.filter(pl.col("id").is_in(["PNS26-78", "PNS26-77"]))
    candidates = pl.concat(
        [
            pl.concat([in_window, _ongoing]).select("id", "effective", "title", "pdf"),
            ncei_alerts.select("id", "effective", "title", pl.lit(None, pl.String).alias("pdf")),
        ]
    ).unique("id", keep="first", maintain_order=True)
    candidates = candidates.with_columns(
        kind=pl.col("id").replace_strict({k: v[0] for k, v in triage.items()}, default="untriaged"),
        product=pl.col("id").replace_strict({k: v[1] for k, v in triage.items()}, default=pl.col("title")),
        replacement_named=pl.col("id").replace_strict({k: v[2] for k, v in triage.items()}, default=""),
        quote=pl.col("id").replace_strict({k: v[3] for k, v in triage.items()}, default=""),
    )
    print(candidates.group_by("kind").len().sort("kind"))
    print("untriaged:", candidates.filter(pl.col("kind") == "untriaged")["id"].to_list())
    candidates.select("id", "effective", "kind", "product", "replacement_named")
    return (candidates,)


@app.cell
def _(candidates, get, io, ncei_alerts, pl, pypdf, re):
    # Check each quote against the notice's own text: the PDF for NWS notices, the alert message for NCEI.
    def _norm(s: str) -> str:
        return re.sub(r"\s+", " ", s.replace("-\n", "")).lower()

    _ncei_text = dict(zip(ncei_alerts["id"], ncei_alerts["message"], strict=True))
    _found = []
    for _row in candidates.iter_rows(named=True):
        if not _row["quote"]:
            _found.append(None)
            continue
        if _row["pdf"]:
            _reader = pypdf.PdfReader(io.BytesIO(get(_row["pdf"]).content))
            _text = " ".join(p.extract_text() or "" for p in _reader.pages)
        else:
            _text = _ncei_text.get(_row["id"], "")
        _found.append(_norm(_row["quote"]) in _norm(_text))
    checked = candidates.with_columns(quote_in_notice=pl.Series(_found, dtype=pl.Boolean))
    _bad = checked.filter(pl.col("quote_in_notice").not_())
    print(f"quotes checked: {checked['quote_in_notice'].is_not_null().sum()}, found in the notice: {checked['quote_in_notice'].sum()}")
    if _bad.height:
        print("NOT FOUND (re-read these notices):", _bad["id"].to_list())
    checked.select("id", "kind", "quote_in_notice")
    return (checked,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 4. Does the replacement serve the same data?

        One test per product that ends or pauses. Each returns **yes** (same data from the named replacement),
        **partial** (some of it, or in a different form), **no** (nothing public), or **not yet** (the
        replacement isn't live), with the evidence.

        ### 4a. Tropical Cyclone Surface Wind Field Graphic (ends about 1 Jan 2027)

        NHC says the graphic's content is on the cone graphic and in its GIS files. The graphic shows the current
        wind field and past track, so we take the latest 2026 advisory in NHC's GIS archive and check it has the
        initial wind radii layer, and that the storm's best-track file has its track and wind radii.
        """
    )
    return


@app.cell
def _(get, io, re, zipfile):
    _listing = get("https://www.nhc.noaa.gov/gis/forecast/archive/").text
    _fcst = sorted(set(re.findall(r"((?:al|ep|cp)\d{2}2026)_fcst_(\d{3})\.zip", _listing)))
    assert _fcst, "no 2026 advisories in the NHC GIS archive"
    _storm, _adv = _fcst[-1]
    _fz = zipfile.ZipFile(io.BytesIO(get(f"https://www.nhc.noaa.gov/gis/forecast/archive/{_storm}_fcst_{_adv}.zip").content))
    _bz = zipfile.ZipFile(io.BytesIO(get(f"https://www.nhc.noaa.gov/gis/best_track/{_storm}_best_track.zip").content))
    _layers = [n for n in _fz.namelist() + _bz.namelist() if n.endswith(".shp")]
    _has = {k: any(k in n.lower() for n in _layers) for k in ("initialradii", "_lin", "_radii", "windswath")}
    tc_test = {
        "id": "SCN26-93",
        "works": "yes" if all(_has.values()) else "partial",
        "evidence": f"{len({s for s, _ in _fcst})} storms of 2026 in NHC GIS archive; {_storm} adv {_adv} layers: {', '.join(_layers)}",
    }
    tc_test
    return (tc_test,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ### 4b. Experimental NWS Graphics, weather.gov/erh/gis (ends about 26 Jan 2027)

        The site is a set of pre-drawn PNG maps, one per office, state, river forecast center, region and a few
        special areas, for a fixed list of forecast and observed elements. We rebuild the full list of map URLs from
        the site's own pages, check which ones answer today and how big they are (that is what a capture before
        26 January would have to save), then map each element to the data source the notice names and check it
        answers.
        """
    )
    return


@app.cell
def _(Path, concurrent, get, os, re, time):
    _base = "https://www.weather.gov/erh/"
    _index = get(_base + "gis").text
    _pages = sorted(set(re.findall(r'href="(gis_[A-Za-z0-9_]+(?:/|\?id=\w+)?)"', _index)))
    _by_type: dict[str, list[str]] = {}
    for _p in _pages:
        _m = re.match(r"gis_(wfo|state|rfc|ar)\?id=(\w+)", _p)
        if _m:
            _by_type.setdefault(_m.group(1), []).append(_m.group(2))

    _urls: set[str] = set()
    _img = "https://www.weather.gov/images/erh/gis/"
    for _kind, _ids in _by_type.items():
        _html = get(f"{_base}gis_{_kind}?id={_ids[0]}").text
        _id_suffixes = set(re.findall(r"/images/erh/gis/'\+id\+'(_[A-Za-z0-9_]+\.png)", _html))
        _region_suffixes = set(re.findall(r"/images/erh/gis/'\+metaData\.region\+'(_[A-Za-z0-9_]+\.png)", _html))
        _regions = set(re.findall(r"""["']region["']\s*:\s*["'](\w+)["']""", _html))
        _urls |= {_img + i + s for i in _ids for s in _id_suffixes}
        _urls |= {_img + r + s for r in _regions for s in _region_suffixes}
    for _p in _pages:
        if not re.match(r"gis_(wfo|state|rfc|ar)\?", _p):
            _urls |= {_img + n for n in re.findall(r"/images/erh/gis/([A-Za-z0-9_]+\.png)", get(_base + _p).text)}

    def _head(u: str) -> tuple[str, int, int, str]:
        try:
            r = get(u, ok=(200, 404, 403), method="HEAD")
            return u, r.status_code, int(r.headers.get("content-length", 0)), r.headers.get("last-modified", "")
        except RuntimeError:
            return u, 0, 0, ""

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as _pool:
        erh_maps = list(_pool.map(_head, sorted(_urls)))
    _live = [m for m in erh_maps if m[1] == 200]
    erh_capture = {
        "pages": len(_pages),
        "map_urls": len(erh_maps),
        "maps_live": len(_live),
        "capture_mb": round(sum(m[2] for m in _live) / 1e6, 1),
    }
    # Set CAPTURE_ERH_DIR to download every live map: the capture the site needs before it goes.
    _dest = os.environ.get("CAPTURE_ERH_DIR")
    if _dest:
        Path(_dest).mkdir(parents=True, exist_ok=True)
        _t0 = time.monotonic()

        def _save(u: str) -> int:
            body = get(u).content
            (Path(_dest) / u.rsplit("/", 1)[1]).write_bytes(body)
            return len(body)

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as _pool:
            _sizes = list(_pool.map(_save, [m[0] for m in _live]))
        erh_capture |= {
            "captured_files": len(_sizes),
            "captured_mb": round(sum(_sizes) / 1e6, 1),
            "capture_seconds": round(time.monotonic() - _t0),
        }
    print(erh_capture)
    return erh_capture, erh_maps


@app.cell
def _(erh_maps, get, re, status):
    # Each element on the site, mapped to the data source the notice points to (NDFD for forecast grids, NWPS
    # Stage IV for observed precipitation, SPC for outlooks, NWS map services for radar). Derived maps (change
    # since yesterday, flight category) count as covered when their inputs are.
    _ndfd = get("https://tgftp.nws.noaa.gov/SL.us008001/ST.opnl/DF.gr2/DC.ndfd/AR.conus/VP.001-003/").text
    _ndfd_elements = set(re.findall(r"ds\.([a-z0-9]+)\.bin", _ndfd))
    _precip_day = "https://water.noaa.gov/resources/downloads/precip/stageIV/"
    _other = {
        "stage IV precip": status(_precip_day) == 200,
        "SPC outlook GIS": status("https://www.spc.noaa.gov/products/outlook/day1otlk_cat.lyr.geojson") == 200,
        "NWS radar map service": status(
            "https://mapservices.weather.noaa.gov/eventdriven/rest/services/radar/radar_base_reflectivity_time/ImageServer?f=json"
        )
        == 200,
    }
    _rules = [
        (r"obs_precip|mtdobs|30obs|depobs", "stage IV precip"),
        (r"convectiveoutlook", "SPC outlook GIS"),
        (r"radar", "NWS radar map service"),
        (r"maxt", "ndfd:maxt"),
        (r"mint", "ndfd:mint"),
        (r"minrh", "ndfd:minrh"),
        (r"apt", "ndfd:apt"),
        (r"wgust", "ndfd:wgust"),
        (r"wspeed|_wind", "ndfd:wspd"),
        (r"snow", "ndfd:snow"),
        (r"ice", "ndfd:iceaccum"),
        (r"qpf", "ndfd:qpf"),
        (r"waves|waveh", "ndfd:waveh"),
        (r"dewpoint", "ndfd:td"),
        (r"flightcat", "ndfd:cig+vis"),
        (r"cloudbase", "ndfd:cig"),
        (r"visibility", "ndfd:vis"),
    ]

    def _source(url: str) -> str:
        name = url.rsplit("/", 1)[1].lower()
        return next((src for pat, src in _rules if re.search(pat, name)), "unmapped")

    def _available(src: str) -> bool:
        if src.startswith("ndfd:"):
            return all(e in _ndfd_elements for e in src[5:].split("+"))
        return _other.get(src, False)

    erh_elements: dict[str, dict] = {}
    for _u, _code, _size, _ in erh_maps:
        if _code != 200:
            continue
        _src = _source(_u)
        _e = erh_elements.setdefault(_src, {"maps": 0, "available": _available(_src)})
        _e["maps"] += 1
    _covered = sum(e["maps"] for e in erh_elements.values() if e["available"])
    _total = sum(e["maps"] for e in erh_elements.values())
    erh_test = {
        "id": "SCN26-110",
        # The data behind every map is still published, but nobody else draws these maps: that's partial.
        "works": "partial" if _covered else "no",
        "evidence": f"{_covered} of {_total} live maps have their data at a named replacement; nobody else publishes the maps",
    }
    print(erh_elements)
    print("unmapped maps:", sorted({u.rsplit("/", 1)[1] for u, c, _, _ in erh_maps if c == 200 and _source(u) == "unmapped"}))
    erh_test
    return (erh_test,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ### 4c. HRRR/HRRRDAS 08 UTC files on NOMADS (end 26 Jan 2027)

        NOMADS keeps these first-guess files for 12 hours. From 26 January the 08 UTC files stop and 17 UTC files
        start. We check that today's 08 UTC files exist, that 17 UTC files don't yet, and whether the AWS open-data
        HRRR bucket holds the same files (it holds the regular forecast output, not these first-guess files).
        """
    )
    return


@app.cell
def _(RUN_DATE, get, re, status):
    _d = RUN_DATE.strftime("%Y%m%d")
    _nomads = "https://nomads.ncep.noaa.gov/pub/data/nccf/com/hrrr/prod/nwges/"
    _hrrr = {hh: status(f"{_nomads}hrrrges_sfc/conus/hrrr_{_d}{hh}f001") for hh in ("08", "17")}
    _das = sum(status(f"{_nomads}hrrrdasges/hrrrdas_small_d02_{_d}0800f01_mem{m:04d}") == 200 for m in range(1, 37))
    _aws = get(f"https://noaa-hrrr-bdp-pds.s3.amazonaws.com/?list-type=2&prefix=hrrr.{_d}/&delimiter=/").text
    _aws_dirs = re.findall(r"<Prefix>hrrr\.\d{8}/([^<]+)/</Prefix>", _aws)
    hrrr_test = {
        "id": "SCN26-113",
        # The 17 UTC files are the same product at another hour; anyone using 08 UTC guesses loses that hour.
        "works": "partial",
        "evidence": f"08Z HRRR f001 HTTP {_hrrr['08']}, 17Z HTTP {_hrrr['17']} (expected 404 before 26 Jan); "
        f"08Z HRRRDAS members live {_das}/36; AWS HRRR bucket folders for today: {_aws_dirs} (no nwges first-guess files)",
    }
    hrrr_test
    return (hrrr_test,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ### 4d. Significant River Flood Outlook → Flood Hazard Outlook (20 Jan 2027)

        Both are published as NWS map services. We compare their attribute fields and the categories in today's
        issuance. The notice doesn't mention the SRFO map service, only the graphic, so we also report it.
        """
    )
    return


@app.cell
def _(get):
    _srfo = "https://mapservices.weather.noaa.gov/vector/rest/services/outlooks/sig_riv_fld_outlk/MapServer/0"
    _fho = "https://mapservices.weather.noaa.gov/experimental/rest/services/owp_fho/MapServer/2"
    _meta = ("idp_", "objectid", "shape", "st_area", "st_perimeter")

    def _fields(layer: str) -> set[str]:
        return {f["name"] for f in get(layer + "?f=json").json()["fields"] if not f["name"].lower().startswith(_meta)}

    def _values(layer: str, field: str) -> list[str]:
        feats = get(f"{layer}/query?where=1%3D1&outFields={field}&returnGeometry=false&f=json").json()["features"]
        return sorted({f["attributes"][field] for f in feats})

    _sf, _ff = _fields(_srfo), _fields(_fho)
    srfo_test = {
        "id": "SCN26-111",
        "works": "partial",
        "evidence": f"SRFO fields {sorted(_sf)} (classes today: {_values(_srfo, 'outlook')}); "
        f"FHO fields {sorted(_ff)} (categories today: {_values(_fho, 'category')}); shared non-system fields: {sorted(_sf & _ff)}. "
        "Different scheme (possible/likely/occurring over 5 days vs. impact levels over 7), so no one-to-one mapping.",
    }
    srfo_test
    return (srfo_test,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ### 4e. Central Pacific Tropical Weather Outlook GIS file → East Pacific file (1 Feb 2027)

        The separate Central Pacific GIS archive is the evidence: we find its newest file, then check that the
        combined outlook files NHC issued during the 2026 season carry Central Pacific genesis areas (west of 140°W)
        with the same attribute fields. We sample every tenth 2026 file from June to November, at most 40.
        """
    )
    return


@app.cell
def _(get, io, re, shapefile, zipfile):
    _cp_list = get("https://www.nhc.noaa.gov/gis/archive_cpac_gtwo.php").text
    _cp_files = sorted(re.findall(r'href="(gtwo/archive/CPHC//?gtwo_cphc_shapefiles_(\d{12})\.zip)"', _cp_list), key=lambda t: t[1])
    _all_list = get("https://www.nhc.noaa.gov/gis/archive_gtwo.php").text
    _season = sorted(f for f in re.findall(r'href="gtwo/archive/(2026(?:0[6-9]|1[01])\d{6}_gtwo\.zip)"', _all_list))

    def _areas(url: str) -> tuple[list[str], list[float]]:
        z = zipfile.ZipFile(io.BytesIO(get(url).content))
        shp = next((n for n in z.namelist() if re.search(r"areas.*\.shp$", n)), None)
        if shp is None:
            return [], []
        stem = shp[:-4]
        r = shapefile.Reader(shp=io.BytesIO(z.read(shp)), dbf=io.BytesIO(z.read(stem + ".dbf")), shx=io.BytesIO(z.read(stem + ".shx")))
        lons = [p[0] for s in r.shapes() for p in s.points]
        return [f[0] for f in r.fields[1:]], lons

    _cp_fields, _ = _areas("https://www.nhc.noaa.gov/gis/" + _cp_files[-1][0]) if _cp_files else ([], [])
    _sample = _season[::10][:40]
    _with_cp, _fields_2026 = 0, set()
    for _f in _sample:
        _fields, _lons = _areas("https://www.nhc.noaa.gov/gis/gtwo/archive/" + _f)
        _fields_2026 |= set(_fields)
        _with_cp += any(lon < -140 for lon in _lons)
    cp_test = {
        "id": "SCN26-106",
        "works": "yes" if _with_cp and set(_cp_fields) <= _fields_2026 else "partial",
        "evidence": f"newest separate CP GIS file: {_cp_files[-1][1] if _cp_files else 'none'}; "
        f"{_with_cp} of {len(_sample)} sampled 2026 combined files have areas west of 140W; "
        f"CP fields missing from combined files: {sorted(set(_cp_fields) - _fields_2026)}",
    }
    cp_test
    return (cp_test,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ### 4f. The two paused discussions

        NHC names no stand-in for the Tropical Weather Discussions. WPC points Hawaii users to the Honolulu office's
        Area Forecast Discussion, so we check that the Honolulu discussion is still being issued.
        """
    )
    return


@app.cell
def _(RUN_DATE, dt, get):
    _afd = get("https://api.weather.gov/products/types/AFD/locations/HFO").json()["@graph"]
    _latest = dt.datetime.fromisoformat(_afd[0]["issuanceTime"]).date() if _afd else None
    pause_tests = [
        {"id": "PNS26-78", "works": "no", "evidence": "no stand-in named; NHC expects the discussions back about 3 May 2027"},
        {
            "id": "PNS26-77",
            "works": "partial" if _latest and (RUN_DATE - _latest).days <= 2 else "no",
            "evidence": f"Honolulu AFD issued {len(_afd)} times in the API's window, latest {_latest}; it is a short-range "
            "office discussion, not WPC's extended one",
        },
    ]
    pause_tests
    return (pause_tests,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ### 4g. Storm Events Database updates paused (21 Dec 2026 to 14 Feb 2027)

        NCEI names no alternative. The nearest public federal source is SPC's daily storm reports, which cover only
        tornado, wind and hail. We read the newest Storm Events file and count how many 2026 events fall in those
        three types, which is the share SPC reports could stand in for during the pause.
        """
    )
    return


@app.cell
def _(get, io, pl, re):
    _dir = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
    _files = sorted(set(re.findall(r"StormEvents_details-ftp_v1\.0_d2026_c(\d{8})\.csv\.gz", get(_dir).text)))
    assert _files, "no 2026 Storm Events file"
    _sed = pl.read_csv(io.BytesIO(get(f"{_dir}StormEvents_details-ftp_v1.0_d2026_c{_files[-1]}.csv.gz").content), infer_schema_length=0)
    _spc_types = {"Tornado", "Thunderstorm Wind", "Hail"}
    _share = _sed.filter(pl.col("EVENT_TYPE").is_in(list(_spc_types))).height / _sed.height
    _spc_cols = get("https://www.spc.noaa.gov/climo/reports/today.csv", ok=(200,)).text.splitlines()[0].split(",")
    _last_event = _sed.select(pl.col("BEGIN_YEARMONTH").cast(pl.Int64).max()).item()
    sed_test = {
        "id": "NCEI: SED Updates Paused",
        "works": "partial",
        "evidence": f"newest 2026 file created {_files[-1]}, {_sed.height} events, latest month {_last_event}; "
        f"{_share:.0%} of events are tornado/wind/hail (SPC types); SED has {len(_sed.columns)} columns, "
        f"SPC reports have {len(_spc_cols)} ({', '.join(_spc_cols)}), with no deaths, injuries or damage",
    }
    sed_test
    return (sed_test,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ### 4h. GOES-R SEISS and magnetometer legacy access (ends 31 Dec 2026)

        NCEI moved these files to an S3 bucket behind archive.data.noaa.gov. We compare the product folders for
        GOES-16 in the legacy directory and the bucket, and check that one file is byte-identical in both.
        """
    )
    return


@app.cell
def _(get, hashlib, re):
    _legacy = "https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes16/"
    _bucket = "https://archive.data.noaa.gov/satellite-spaceweather/"

    def _legacy_dirs(level: str) -> set[str]:
        return set(re.findall(r'href="([a-z0-9_-]+)/"', get(f"{_legacy}{level}/data/" if level == "l2" else f"{_legacy}{level}/").text))

    def _bucket_dirs(inst: str) -> set[str]:
        xml = get(f"{_bucket}?list-type=2&delimiter=/&prefix=GOES-R/GOES-16/{inst}/").text
        return set(re.findall(rf"<Prefix>GOES-R/GOES-16/{inst}/([^<]+)/</Prefix>", xml))

    _seiss_legacy = {d for d in _legacy_dirs("l2") | _legacy_dirs("l1b") if d.startswith(("seis", "mpsh", "sgps"))}
    _mag_legacy = {d for d in _legacy_dirs("l2") | _legacy_dirs("l1b") if d.startswith("mag")}
    _seiss_new, _mag_new = _bucket_dirs("SEISS"), _bucket_dirs("MAG")
    _name = "mpsh-l2-avg5m/2020/01/sci_mpsh-l2-avg5m_g16_d20200101_v1-0-2.nc"
    _same = (
        hashlib.sha256(get(f"{_legacy}l2/data/{_name}").content).digest()
        == hashlib.sha256(get(f"{_bucket}GOES-R/GOES-16/SEISS/{_name}").content).digest()
    )
    goes_tests = [
        {
            "id": "NCEI: GOES-R SEISS Data Migration",
            "works": "yes" if _seiss_legacy <= _seiss_new and _same else "partial",
            "evidence": f"legacy SEISS folders {len(_seiss_legacy)}, in new bucket {len(_seiss_legacy & _seiss_new)}; "
            f"missing: {sorted(_seiss_legacy - _seiss_new)}; sample file identical: {_same}",
        },
        {
            "id": "NCEI: GOES-Mag Data Migration",
            "works": "yes" if _mag_new else "no",
            "evidence": f"legacy MAG folders left for GOES-16: {len(_mag_legacy)}; new bucket MAG folders: {sorted(_mag_new)}",
        },
    ]
    goes_tests
    return (goes_tests,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ### 4i. Geomagnetic model and the access changes

        HDGM now comes only from a commercial vendor, so there is no public replacement to test. For the NOMADS
        move we check whether the new host serves the HRRR directory yet. The cipher change keeps the data and only
        cuts off old clients, so it gets no test.
        """
    )
    return


@app.cell
def _(get):
    _r = get("https://nomads.hpc.noaa.gov/pub/data/nccf/com/hrrr/prod/", ok=(200, 302, 403, 404))
    _live = _r.status_code == 200 and str(_r.url).rstrip("/").endswith("prod")
    other_tests = [
        {"id": "NCEI: HDGM Transition", "works": "no", "evidence": "replacement is a commercial vendor; no public copy of current models"},
        {
            "id": "PNS26-81",
            "works": "yes" if _live else "not yet",
            "evidence": f"nomads.hpc.noaa.gov HRRR directory: HTTP {_r.status_code}, ends at {_r.url}",
        },
        {"id": "SCN26-80", "works": "yes", "evidence": "same data; only clients without the newer ciphers lose access"},
        {
            "id": "NCEI: Data Access Delays",
            "works": "partial",
            "evidence": "NCEI says portals and folders are intermittently unavailable until the move ends",
        },
    ]
    other_tests
    return (other_tests,)


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 5. Does a copy exist elsewhere?

        Three places, all public:

        - the **Internet Archive**, through its availability API (the CDX search API refused our connections, so we
          only learn the snapshot closest to today, not how many there are);
        - the **Data Rescue Project** portal's full dataset list (`datasets.json`);
        - **HIFLD Next**, through its public STAC catalog.

        For the erh/gis maps we also check a random sample of 20 map URLs in the Internet Archive.
        """
    )
    return


@app.cell
def _(RUN_DATE, erh_maps, get, random, time):
    product_urls = {
        "SCN26-93": "https://www.nhc.noaa.gov/aboutnhcgraphics.shtml",
        "SCN26-110": "https://www.weather.gov/erh/gis",
        "SCN26-113": "https://nomads.ncep.noaa.gov/pub/data/nccf/com/hrrr/prod/nwges/hrrrges_sfc/conus/",
        "SCN26-111": "https://www.wpc.ncep.noaa.gov/nationalfloodoutlook/index.html",
        "SCN26-106": "https://www.nhc.noaa.gov/xgtwo/gtwo_cpac.kmz",
        "PNS26-78": "https://www.nhc.noaa.gov/text/MIATWDAT.shtml",
        "PNS26-77": "https://www.wpc.ncep.noaa.gov/discussions/hpcdiscussions.php?disc=pmdhi",
        "NCEI: SED Updates Paused": "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/",
        "NCEI: GOES-R SEISS Data Migration": "https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes16/l2/data/",
        "NCEI: GOES-Mag Data Migration": "https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes16/l2/data/",
        "NCEI: HDGM Transition": "https://www.ngdc.noaa.gov/geomag/HDGM/",
    }
    _stamp = RUN_DATE.strftime("%Y%m%d")

    def wayback(url: str) -> str:
        """Date of the snapshot closest to the run date, "" if none, "error" if the API kept timing out."""
        bare = url.split("://", 1)[-1]  # with the scheme the API often times out
        for _ in range(3):
            time.sleep(1)  # the availability API rate-limits bursts
            try:
                answer = get(f"https://archive.org/wayback/available?url={bare}&timestamp={_stamp}").json()
            except RuntimeError:
                return "error"
            if "error" not in answer:
                snap = answer["archived_snapshots"]
                return snap["closest"]["timestamp"][:8] if snap.get("closest") else ""
        return "error"

    wayback_latest = {k: wayback(u) for k, u in product_urls.items()}
    _rng = random.Random(373)
    _sample = _rng.sample([m[0] for m in erh_maps if m[1] == 200], 20)
    _answers = [wayback(u) for u in _sample]
    erh_wayback = sum(a not in ("", "error") for a in _answers)
    print(f"erh/gis sample lookups that errored: {_answers.count('error')}")
    print(wayback_latest)
    print(f"erh/gis maps with any Internet Archive snapshot: {erh_wayback} of 20 sampled")
    return erh_wayback, product_urls, wayback_latest


@app.cell
def _(get, product_urls, re):
    # Search terms per product: product names, plus their distinctive file or site names.
    _terms = {
        "SCN26-93": r"surface wind field|tropical cyclone.*wind",
        "SCN26-110": r"erh/gis|experimental nws graphics",
        "SCN26-113": r"\bhrrr\b|rapid refresh",
        "SCN26-111": r"significant river flood|flood outlook",
        "SCN26-106": r"tropical weather outlook|central pacific",
        "PNS26-78": r"tropical weather discussion",
        "PNS26-77": r"hawaii extended",
        "NCEI: SED Updates Paused": r"storm events",
        "NCEI: GOES-R SEISS Data Migration": r"seiss|space environment in.situ",
        "NCEI: GOES-Mag Data Migration": r"goes.*magnetometer|\bgoes-r mag",
        "NCEI: HDGM Transition": r"geomagnetic model|\bhdgm\b",
    }
    assert set(_terms) == set(product_urls)
    _drp = get("https://portal.datarescueproject.org/datasets.json").json()
    _drp_text = [(d["title"], f"{d['title']} {d.get('description') or ''}") for d in _drp]

    _stac: list[tuple[str, str]] = []
    _url = "https://hifld.publicenvirodata.org/stac/collections?limit=500"
    for _ in range(50):
        _page = get(_url).json()
        _stac += [(c["id"], f"{c.get('title', '')} {c.get('description', '')}") for c in _page["collections"]]
        _next = [link["href"] for link in _page.get("links", []) if link["rel"] == "next"]
        if not _next:
            break
        _url = _next[0]

    drp_hits = {k: [t for t, txt in _drp_text if re.search(p, txt, re.I)] for k, p in _terms.items()}
    hifld_hits = {k: [i for i, txt in _stac if re.search(p, txt, re.I)] for k, p in _terms.items()}
    print(f"DRP datasets searched: {len(_drp)}; HIFLD Next collections searched: {len(_stac)}")
    print({k: v for k, v in drp_hits.items() if v})
    print({k: v for k, v in hifld_hits.items() if v})
    return drp_hits, hifld_hits


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 6. The table

        One row per product that ends, pauses or changes access in the window. A Data Rescue Project or HIFLD Next
        match is a title match only; we list the matches so a reader can judge them.
        """
    )
    return


@app.cell
def _(
    OUT,
    RUN_DATE,
    WINDOW_END,
    checked,
    cp_test,
    drp_hits,
    erh_capture,
    erh_test,
    erh_wayback,
    goes_tests,
    hifld_hits,
    hrrr_test,
    json,
    notices,
    other_tests,
    pause_tests,
    pl,
    sed_test,
    srfo_test,
    tc_test,
    wayback_latest,
):
    _tests = pl.DataFrame([tc_test, erh_test, hrrr_test, srfo_test, cp_test, sed_test, *pause_tests, *goes_tests, *other_tests])
    table = (
        checked.filter(pl.col("kind").is_in(["retirement", "pause", "access change"]))
        .join(_tests, on="id", how="left")
        .with_columns(
            wayback=pl.col("id").replace_strict(wayback_latest, default=""),
            drp=pl.col("id").replace_strict({k: "; ".join(v[:3]) for k, v in drp_hits.items()}, default=""),
            hifld_next=pl.col("id").replace_strict({k: "; ".join(v[:3]) for k, v in hifld_hits.items()}, default=""),
        )
        .sort("effective")
    )
    table.drop("pdf", "quote", "title").write_csv(OUT / "retirements.csv")

    _ret = table.filter(pl.col("kind") == "retirement")
    summary = {
        "run_date": RUN_DATE.isoformat(),
        "window_end": WINDOW_END.isoformat(),
        "nws_2026_notices_listed": notices.height,
        "notices_and_alerts_considered": checked.height,
        "by_kind": dict(checked.group_by("kind").len().iter_rows()),
        "quotes_found_in_notice": int(checked["quote_in_notice"].sum()),
        "quotes_checked": int(checked["quote_in_notice"].is_not_null().sum()),
        "retirements": _ret.height,
        "retirement_replacement_works": dict(_ret.group_by("works").len().iter_rows()),
        "all_rows_replacement_works": dict(table.group_by("works").len().iter_rows()),
        "rows_with_wayback_snapshot": int(table["wayback"].is_in(["", "error"]).not_().sum()),
        "rows_in_drp": int((table["drp"] != "").sum()),
        "rows_in_hifld_next": int((table["hifld_next"] != "").sum()),
        "erh_gis": erh_capture | {"wayback_sample_hits_of_20": erh_wayback},
        "untriaged": checked.filter(pl.col("kind") == "untriaged")["id"].to_list(),
        "rows": table.select(
            "id", "effective", "kind", "product", "replacement_named", "works", "evidence", "wayback", "drp", "hifld_next"
        ).to_dicts(),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2, default=str))
    table.select("effective", "kind", "product", "replacement_named", "works", "wayback", "drp", "hifld_next")
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        ## What didn't work, and what this doesn't show

        - The Internet Archive's CDX search refused our connections, so we know only the snapshot closest to the run
          date for each URL, not how often it was captured.
        - The HRRR 17 UTC files can't be tested until NOAA starts them on 26 January.
        - NOAAPort and the NWWS satellite feed (PNS26-63) are proposed for retirement *as early as 31 August 2027*,
          outside the window, and NOAA hasn't named the replacement yet. It is the largest change on the list and isn't
          in the table.
        - The Data Rescue Project and HIFLD Next checks are title searches. A copy filed under an unexpected name
          would be missed.
        - "Works" is about the same fields being published, not about the same look, file paths or update times.
        """
    )
    return


if __name__ == "__main__":
    app.run()
