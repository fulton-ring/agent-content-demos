import marimo

__generated_with = "0.25.2"
app = marimo.App(width="medium")


@app.cell
def _():
    import hashlib
    import io
    import logging
    import os
    import re
    import time
    import zipfile
    from pathlib import Path

    import geopandas as gpd
    import marimo as mo
    import pandas as pd
    import requests
    import us

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    log = logging.getLogger("aspect")
    here = Path(mo.notebook_dir() or ".")
    cache = Path(
        os.environ.get(
            "CHEM_PLANE_CACHE", Path.home() / ".cache" / "chemical-plane-skipped-incidents"
        )
    )
    results = here / "results"
    for _d in (cache, results):
        _d.mkdir(parents=True, exist_ok=True)
    started = time.time()
    session = requests.Session()
    # csb.gov refuses requests without a browser-like user agent.
    session.headers["User-Agent"] = "Mozilla/5.0 (research script)"

    def fetch(url: str, name: str) -> Path:
        """Download a file once into the cache, with a bounded number of retries."""
        path = cache / name
        if path.exists():
            return path
        for attempt in range(5):
            try:
                response = session.get(url, timeout=600)
                response.raise_for_status()
                path.write_bytes(response.content)
                log.info("downloaded %s (%d bytes)", url, len(response.content))
                return path
            except requests.RequestException as error:
                log.warning("%s attempt %d: %s", url, attempt + 1, error)
                time.sleep(2**attempt)
        raise RuntimeError(f"{url} failed 5 times")

    def sha(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:12]

    return (
        fetch,
        gpd,
        io,
        log,
        mo,
        pd,
        re,
        results,
        session,
        sha,
        started,
        time,
        us,
        zipfile,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Which hospitals and schools sit near the chemical accidents EPA's plane didn't fly to?

    EPA's ASPECT plane is the federal government's only aircraft that measures chemicals in
    the air over an emergency. Floodlight ([Nov 16, 2026](https://floodlightnews.org/aspect-plane-epa-chemical-emergencies))
    reports it has responded to 7 emergencies since early 2021, and that an October chemical
    leak in Toledo "was one of at least 80 chemical emergencies this year that the plane did
    not respond to."

    The question: can public records say **which** incidents those were, and who lives and
    learns near them? We go in three steps, as the issue asks:

    1. Does Floodlight or EPA publish the list of skipped incidents?
    2. If not, can the public incident databases (the Chemical Safety Board's accidental
       release list and the National Response Center's reports) rebuild it, and how well?
    3. Join what we can place on a map to HIFLD Next hospitals, nursing homes and schools at
       1, 3 and 5 miles. **Distance is not exposure**: a school 1 mile upwind breathed nothing.

    Issue [#390](https://github.com/fulton-ring/agent-content-demos/issues/390),
    [proposal card](https://app.notion.com/p/446cc69045cb8154afaadba5be895416).
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Step 1: is there a published list? No.

    We read Floodlight's story and its hyperlinks (on 2026-12-31). It gives no source,
    method or list for "at least 80". It names four incidents the plane didn't fly to: an
    ammonia leak at a hotel in Weatherford, Okla. ("last November", so 2025), a Valero refinery
    fire in Port Arthur, Texas (March), explosions at a Toledo recycling plant (August), and the
    Toledo tank leak (October). Its one chart, "The growing number of chemical emergencies",
    shows 83 incidents in 2021 and 133 in 2025, "Source: U.S. Chemical Safety Board data". EPA's
    [ASPECT page](https://www.epa.gov/emergency-response/aspect) gives only lifetime totals and
    lists no 2026 deployment, and EPA did not answer Floodlight's questions. EPA's Inspector
    General [management alert](https://www.epa.gov/office-inspector-general/report-management-alert-evaluation-aspect-aircrafts-chemical-sensing)
    is about the sensors, not about which calls the plane declined.

    So the list isn't public. The incidents Floodlight named for 2026 are the only ones we
    can call "skipped" on its authority:
    """)
    return


@app.cell
def _(pd):
    # From Floodlight's text; dates from the CSB list and AP/local coverage it links to.
    named = pd.DataFrame(
        [
            ("Valero refinery fire", "Port Arthur", "TX", "2026-03-23"),
            ("Recycling plant explosions (Brent Industries)", "Toledo", "OH", "2026-08-18"),
            ("Glycidyl methacrylate tank leak (MC Tank Transport)", "Toledo", "OH", "2026-10-20"),
        ],
        columns=["incident", "city", "state", "date"],
    )
    named["date"] = pd.to_datetime(named["date"])
    named
    return (named,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Step 2a: the Chemical Safety Board's list

    Since March 2020 the CSB's [Accidental Release Reporting Rule](https://www.csb.gov/news/incident-report-rule-form-/)
    makes stationary facilities report releases that kill, seriously injure or cause
    substantial property damage. The CSB posts the list as a spreadsheet: date, company, city,
    state and which of the three outcomes happened. No address, no coordinates, no chemical.
    We download the version dated 2026-12-01.

    If the yearly counts match Floodlight's chart, this is the file Floodlight used.
    """)
    return


@app.cell
def _(fetch, pd, sha):
    _csb_path = fetch(
        "https://www.csb.gov/assets/1/6/Copy_of_Accidental_Release_Events_2026-12-01.xlsx",
        "csb_accidental_release_events_2026-12-01.xlsx",
    )
    csb_all = pd.read_excel(_csb_path, header=1)
    csb_all.columns = [str(c).replace("\n", " ").strip() for c in csb_all.columns]
    csb_all["date"] = pd.to_datetime(csb_all["Incident Date"], errors="coerce")
    csb_all = csb_all[csb_all["date"].notna()].copy()
    csb_by_year = csb_all.groupby(csb_all["date"].dt.year).size().rename("events")
    assert csb_by_year[2021] == 83 and csb_by_year[2025] == 133, csb_by_year
    print("CSB file sha256", sha(_csb_path))
    csb_by_year.to_frame().T
    return csb_all, csb_by_year


@app.cell(hide_code=True)
def _(csb_all, csb_by_year, mo, pd):
    pub_date = pd.Timestamp("2026-11-16")  # Floodlight's publication date
    csb = csb_all[(csb_all["date"] >= "2026-01-01") & (csb_all["date"] < pub_date)].copy()
    csb["state"] = csb["State"].astype(str).str.strip()
    csb["city"] = csb["City"].astype(str).str.strip()
    mo.md(f"""
    2021 and 2025 match Floodlight's chart exactly ({csb_by_year[2021]} and
    {csb_by_year[2025]}), so the CSB list is Floodlight's frame for chemical emergencies.
    It holds **{len(csb)} events dated 2026-01-01 to 2026-11-15**, before Floodlight
    published, and {csb_by_year[2026]} for 2026 through November. That is more than 80, so
    "at least 80" is consistent with it, but no subset of 80 can be picked out: the list
    doesn't say which calls reached EPA or the plane.
    """)
    return csb, pub_date


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Step 2b: the National Response Center's reports

    Anyone who spills or releases a reportable quantity of a hazardous substance must call the
    [National Response Center](https://nrc.uscg.mil/), and EPA's on-scene coordinators work from
    these calls, so this is the closest public record of what reached EPA. The Coast Guard
    posts every 2026 report in one workbook (`CY26.xlsx`), updated through the year. A report
    has a free-text description, the caller's address, the medium (air, water, land),
    evacuations, injuries and deaths, and the material named by the caller.

    Our reading of "chemical emergency": a release **to air**, from 2026-01-01 to
    2026-11-15, with an **evacuation, injury or death**, and not only a natural gas or propane
    leak (fuel gas leaks are common, and the plane was never sent to them). The NRC records
    what callers say in the first hours, unverified.
    """)
    return


@app.cell
def _(fetch, pd, pub_date, sha):
    _nrc_path = fetch("https://nrc.uscg.mil/FOIAFiles/CY26.xlsx", "nrc_CY26.xlsx")
    print("NRC file sha256", sha(_nrc_path), "(the Coast Guard updates this file weekly)")
    _sheets = pd.read_excel(
        _nrc_path,
        sheet_name=["CALLS", "INCIDENT_COMMONS", "INCIDENT_DETAILS", "MATERIAL_INVOLVED"],
        dtype=str,
    )
    _materials = (
        _sheets["MATERIAL_INVOLVED"]
        .groupby("SEQNOS")["NAME_OF_MATERIAL"]
        .agg(lambda s: "; ".join(sorted(set(s.dropna()))))
        .rename("materials")
    )
    nrc_all = (
        _sheets["INCIDENT_COMMONS"]
        .merge(_sheets["INCIDENT_DETAILS"].drop_duplicates("SEQNOS"), on="SEQNOS", how="left")
        .merge(_sheets["CALLS"][["SEQNOS", "RESPONSIBLE_COMPANY"]], on="SEQNOS", how="left")
        .merge(_materials, on="SEQNOS", how="left")
    )
    nrc_all["date"] = pd.to_datetime(
        nrc_all["INCIDENT_DATE_TIME"], format="%m/%d/%Y %H:%M", errors="coerce"
    )
    nrc_all["materials"] = nrc_all["materials"].fillna("")
    nrc_2026 = nrc_all[(nrc_all["date"] >= "2026-01-01") & (nrc_all["date"] < pub_date)]
    print(f"{len(nrc_all):,} reports in the file, {len(nrc_2026):,} dated 2026-01-01 to 11-15")
    return nrc_2026, nrc_all


@app.cell
def _(nrc_2026, pd, re):
    _fuel_gas = re.compile(r"^(NATURAL GAS|PROPANE|METHANE)[^;]*$")
    _air = nrc_2026[nrc_2026["MEDIUM_DESC"] == "AIR"]
    _harm = _air[
        (_air["ANY_EVACUATIONS"] == "Y")
        | (_air["ANY_INJURIES"] == "Y")
        | (_air["ANY_FATALITIES"] == "Y")
    ]
    _only_fuel = _harm["materials"].map(
        lambda m: bool(m) and all(_fuel_gas.match(x.strip()) for x in m.split(";"))
    )
    _chem = _harm[~_only_fuel]
    # Several callers often report one event: keep one report per city per day.
    nrc = _chem.assign(day=_chem["date"].dt.date).drop_duplicates(
        ["LOCATION_STATE", "LOCATION_NEAREST_CITY", "day"]
    )
    nrc_funnel = pd.DataFrame(
        {
            "step": [
                "All NRC reports, 2026-01-01 to 11-15",
                "Medium is air",
                "With an evacuation, injury or death",
                "Not only natural gas or propane",
                "One per city per day",
            ],
            "reports": [len(nrc_2026), len(_air), len(_harm), len(_chem), len(nrc)],
        }
    )
    nrc_funnel
    return nrc, nrc_funnel


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### Are Floodlight's named incidents in either frame?

    A named incident counts as found in the NRC if a report in the same state and city falls
    within two days of its date; in the CSB list, if an event has the same state, city and
    date.
    """)
    return


@app.cell
def _(csb, named, nrc, nrc_all, pd, us):
    def nrc_matches(frame: pd.DataFrame, city: str, state: str, day: pd.Timestamp) -> pd.DataFrame:
        """NRC reports in the same state and city within two days of a date."""
        return frame[
            (frame["LOCATION_STATE"] == state)
            & (frame["LOCATION_NEAREST_CITY"].str.upper() == city.upper())
            & ((frame["date"] - day).abs() <= pd.Timedelta(days=2))
        ]

    _rows = []
    for _r in named.itertuples():
        _state_name = us.states.lookup(_r.state).name
        _any = nrc_matches(nrc_all, _r.city, _r.state, _r.date)
        _in_frame = nrc_matches(nrc, _r.city, _r.state, _r.date)
        _in_csb = csb[
            (csb["state"] == _state_name) & (csb["city"] == _r.city) & (csb["date"] == _r.date)
        ]
        _rows.append(
            {
                "incident": _r.incident,
                "in CSB list": len(_in_csb) > 0,
                "NRC reports that day ±2": len(_any),
                "in our NRC frame": len(_in_frame) > 0,
                "NRC medium / material": "; ".join(
                    f"{m} / {mat}"
                    for m, mat in zip(_any["MEDIUM_DESC"], _any["materials"], strict=True)
                ),
            }
        )
    named_check = pd.DataFrame(_rows)
    named_check
    return named_check, nrc_matches


@app.cell(hide_code=True)
def _(mo, named_check):
    mo.md(f"""
    **{int(named_check["in CSB list"].sum())} of 3** named incidents are in the CSB list and
    **{int(named_check["in our NRC frame"].sum())} of 3** in our NRC frame. Read the material
    column: for the Toledo tank leak, which news reports and the city describe as glycidyl
    methacrylate, the NRC report records what the caller said in the first hour. This is
    the issue's second expectation in miniature: the public record of an incident is not a
    record of what was in the air. The CSB list has no chemical at all, and the NRC has the
    caller's guess.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Step 2c: putting incidents on a map

    The CSB list gives only a city. We look each CSB event up in the NRC (same state and city,
    within two days, preferring a report naming the same company) and use that report's
    street address. NRC addresses go through the free
    [Census Bureau batch geocoder](https://geocoding.geo.census.gov/geocoder/). Where there is
    no address or the geocoder finds none, we use the report's latitude and longitude if it has
    one, then the centroid of the city from the Census
    [Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html).
    A city centroid can be miles from the plant, so we keep the precision with every point and
    report counts for street-level points on their own.
    """)
    return


@app.cell
def _(csb, nrc, nrc_all, nrc_matches, pd, us):
    def _nrc_frame_match(events: pd.DataFrame, frame: pd.DataFrame) -> pd.Series:
        """Whether each CSB event has a report in the NRC frame (same state, city, ±2 days)."""
        hits = []
        for r in events.itertuples():
            state = us.states.lookup(r.state)
            hits.append(
                state is not None and not nrc_matches(frame, r.city, state.abbr, r.date).empty
            )
        return pd.Series(hits, index=events.index)

    _links = []
    for _r in csb.itertuples():
        _state = us.states.lookup(_r.state)
        if _state is None:
            _links.append(None)
            continue
        _cands = nrc_matches(nrc_all, _r.city, _state.abbr, _r.date)
        if _cands.empty:
            _links.append(None)
            continue
        _word = str(_r.Company).split()[0].upper().strip("(),")
        _same_co = _cands["RESPONSIBLE_COMPANY"].fillna("").str.upper().str.contains(
            _word, regex=False
        ) | _cands["DESCRIPTION_OF_INCIDENT"].fillna("").str.upper().str.contains(
            _word, regex=False
        )
        _pick = _cands[_same_co] if _same_co.any() else _cands
        _links.append(
            _pick.assign(gap=(_pick["date"] - _r.date).abs()).sort_values("gap")["SEQNOS"].iloc[0]
        )
    csb["nrc_seqnos"] = _links
    csb["state_abbr"] = [(s.abbr if (s := us.states.lookup(x)) else None) for x in csb["state"]]
    csb_linked = int(csb["nrc_seqnos"].notna().sum())
    _in_frame = _nrc_frame_match(csb, nrc)
    csb_in_nrc_frame = int(_in_frame.sum())
    print(f"{csb_linked} of {len(csb)} CSB events matched to an NRC report;")
    print(f"{csb_in_nrc_frame} of {len(csb)} also have a report in our NRC frame")
    return csb_in_nrc_frame, csb_linked


@app.cell
def _(csb, io, log, nrc, nrc_all, pd, session, time):
    # One row per incident in either frame, with the address we will geocode.
    _nrc_by_id = nrc_all.set_index("SEQNOS")

    def address_of(seqnos: str | None) -> dict[str, str | float | None]:
        if seqnos is None or seqnos not in _nrc_by_id.index:
            return {"street": None, "zip": None, "lat": None, "lon": None}
        r = _nrc_by_id.loc[seqnos]
        lat = dms(r["LAT_DEG"], r["LAT_MIN"], r["LAT_SEC"], r["LAT_QUAD"])
        lon = dms(r["LONG_DEG"], r["LONG_MIN"], r["LONG_SEC"], r["LONG_QUAD"])
        return {"street": r["LOCATION_ADDRESS"], "zip": r["LOCATION_ZIP"], "lat": lat, "lon": lon}

    def dms(d: str | None, m: str | None, s: str | None, quad: str | None) -> float | None:
        """Degrees, minutes, seconds from the NRC's split columns; None when absent."""
        parts = pd.to_numeric(pd.Series([d, m, s]), errors="coerce").fillna(0)
        if pd.isna(pd.to_numeric(d, errors="coerce")) or parts.iloc[0] == 0:
            return None
        value = parts.iloc[0] + parts.iloc[1] / 60 + parts.iloc[2] / 3600
        return -value if str(quad).upper() in ("S", "W") else value

    _rows = [
        {
            "frame": "CSB",
            "id": f"CSB-{int(r.Number)}",
            "date": r.date,
            "city": r.city,
            "state": r.state_abbr,
            "company": r.Company,
            **address_of(r.nrc_seqnos),
        }
        for r in csb.itertuples()
    ] + [
        {
            "frame": "NRC",
            "id": f"NRC-{r.SEQNOS}",
            "date": r.date,
            "city": r.LOCATION_NEAREST_CITY,
            "state": r.LOCATION_STATE,
            "company": r.RESPONSIBLE_COMPANY,
            **address_of(r.SEQNOS),
        }
        for r in nrc.itertuples()
    ]
    incidents = pd.DataFrame(_rows)

    # Census batch geocoder: CSV of id, street, city, state, zip; at most 10,000 rows a call.
    _todo = incidents[incidents["street"].notna() & incidents["city"].notna()]
    assert len(_todo) < 10_000
    _csv = (
        _todo[["id", "street", "city", "state", "zip"]].fillna("").to_csv(index=False, header=False)
    )
    _text = None
    for _attempt in range(4):
        try:
            _resp = session.post(
                "https://geocoding.geo.census.gov/geocoder/locations/addressbatch",
                files={"addressFile": ("a.csv", _csv)},
                data={"benchmark": "Public_AR_Current"},
                timeout=600,
            )
            _resp.raise_for_status()
            _text = _resp.text
            break
        except Exception as error:  # noqa: BLE001 - network errors of any kind are retried
            log.warning("census geocoder attempt %d: %s", _attempt + 1, error)
            time.sleep(5 * 2**_attempt)
    assert _text is not None, "Census geocoder failed 4 times"
    _geo = pd.read_csv(
        io.StringIO(_text),
        header=None,
        dtype=str,
        names=["id", "input", "match", "kind", "matched", "lonlat", "tiger", "side"],
    )
    _geo = _geo[_geo["match"] == "Match"].dropna(subset=["lonlat"])
    _geo[["g_lon", "g_lat"]] = _geo["lonlat"].str.split(",", expand=True).astype(float)
    incidents = incidents.merge(_geo[["id", "g_lat", "g_lon"]], on="id", how="left")
    print(f"Census geocoder matched {len(_geo)} of {len(_todo)} addresses")
    return (incidents,)


@app.cell
def _(fetch, gpd, incidents, pd, zipfile):
    _gaz_zip = fetch(
        "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_place_national.zip",
        "2024_Gaz_place_national.zip",
    )
    with zipfile.ZipFile(_gaz_zip) as _z:
        _gaz = pd.read_csv(_z.open(_z.namelist()[0]), sep="\t", dtype=str)
    _gaz.columns = [c.strip() for c in _gaz.columns]
    _gaz["key"] = (
        _gaz["NAME"]
        .str.replace(r"\s+(city|town|village|CDP|borough|municipality)$", "", regex=True)
        .str.upper()
        .str.replace(".", "", regex=False)
        + "|"
        + _gaz["USPS"]
    )
    _gaz = _gaz.drop_duplicates("key").set_index("key")
    _key = (
        incidents["city"].fillna("").str.upper().str.replace(".", "", regex=False).str.strip()
        + "|"
        + incidents["state"].fillna("")
    )
    _c_lat = pd.to_numeric(_key.map(_gaz["INTPTLAT"]), errors="coerce")
    _c_lon = pd.to_numeric(_key.map(_gaz["INTPTLONG"]), errors="coerce")

    _inc = incidents.copy()
    _inc["precision"] = "not placed"
    _inc["lat"] = pd.to_numeric(_inc["lat"], errors="coerce")
    _inc["lon"] = pd.to_numeric(_inc["lon"], errors="coerce")
    for _label, _la, _lo in [
        ("city centroid", _c_lat, _c_lon),
        ("NRC lat/long", _inc["lat"], _inc["lon"]),
        ("street address", _inc["g_lat"], _inc["g_lon"]),
    ]:
        _ok = _la.notna() & _lo.notna()
        _inc.loc[_ok, "precision"] = _label
        _inc.loc[_ok, "y"] = _la[_ok]
        _inc.loc[_ok, "x"] = _lo[_ok]
    placed = gpd.GeoDataFrame(
        _inc[_inc["precision"] != "not placed"],
        geometry=gpd.points_from_xy(
            _inc.loc[_inc["precision"] != "not placed", "x"],
            _inc.loc[_inc["precision"] != "not placed", "y"],
        ),
        crs=4326,
    ).to_crs(5070)
    precision = pd.crosstab(_inc["precision"], _inc["frame"], margins=True, margins_name="all")
    precision
    return placed, precision


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Step 3: HIFLD Next facilities within 1, 3 and 5 miles

    From [HIFLD Next](https://hifld.publicenvirodata.org) we take hospitals (status open),
    nursing homes (open, type nursing home; assisted living left out), public schools (NCES
    status open, new, added, changed agency or reopened) and private schools, each layer's
    newest version, found through the portal API as in our PG&E spike. Distances are straight
    lines in the CONUS Albers projection (EPSG:5070), which stretches distances in Alaska and
    Hawaii slightly.
    """)
    return


@app.cell
def _(fetch, gpd, pd, re, session):
    _api = "https://hifld.publicenvirodata.org/api/collections/hifld/datasets"
    _layers = [
        ("hospitals-3", "Hospitals", lambda d: d["STATUS"] == "OPEN"),
        (
            "nursing-homes",
            "Nursing homes",
            lambda d: (d["STATUS"] == "OPEN") & (d["TYPE"] == "NURSING HOME"),
        ),
        # NCES status 1 open, 3 new, 4 added, 5 changed agency, 8 reopened.
        ("public-schools", "Schools", lambda d: d["STATUS"].isin(["1", "3", "4", "5", "8"])),
        ("private-schools", "Schools", None),
    ]

    def newest_parquet(dataset: str) -> tuple[str, str]:
        """Newest version and GeoParquet URL of a HIFLD Next dataset, through the portal API."""
        response = session.get(f"{_api}/{dataset}", timeout=60)
        response.raise_for_status()
        child = next(link["href"] for link in response.json()["links"] if link["rel"] == "child")
        versions = session.get(child, timeout=60).json()["links"]
        hrefs = {link["href"] for link in versions if link["rel"] == "child"}
        assert hrefs, f"no versions for {dataset}"

        def version(href: str) -> tuple[int, ...]:
            found = re.search(r"/v(\d+)\.(\d+)\.(\d+)/", href)
            assert found, href
            return tuple(int(n) for n in found.groups())

        newest = max(hrefs, key=version)
        assets = session.get(newest, timeout=60).json()["assets"]
        url = next(a["href"] for k, a in assets.items() if k.startswith("geoparquet"))
        return "v" + ".".join(map(str, version(newest))), url

    _frames, _versions = [], []
    for _dataset, _label, _rule in _layers:
        _v, _url = newest_parquet(_dataset)
        _g = gpd.read_parquet(fetch(_url, f"{_dataset}-{_v}.parquet")).to_crs(5070)
        _kept = _g[_rule(_g)] if _rule else _g
        _frames.append(_kept[["geometry"]].assign(layer=_label))
        _versions.append(
            {"dataset": _dataset, "version": _v, "records": len(_g), "kept": len(_kept)}
        )
    facilities = pd.concat(_frames, ignore_index=True)
    hifld_versions = pd.DataFrame(_versions)
    hifld_versions
    return facilities, hifld_versions


@app.cell
def _(facilities, gpd, pd, placed):
    _mile = 1609.344
    _counts = []
    for _miles in (1, 3, 5):
        _j = gpd.sjoin(
            placed[["id", "geometry"]],
            facilities,
            predicate="dwithin",
            distance=_miles * _mile,
        )
        _c = _j.groupby(["id", "layer"]).size().unstack(fill_value=0)
        _c.columns = [f"{c} ≤{_miles} mi" for c in _c.columns]
        _counts.append(_c)
    near = placed.drop(columns="geometry").set_index("id").join(pd.concat(_counts, axis=1))
    _cols = [c for c in near.columns if "≤" in c]
    near[_cols] = near[_cols].fillna(0).astype(int)
    for _miles in (1, 3, 5):
        near[f"any ≤{_miles} mi"] = near[[c for c in _cols if c.endswith(f"≤{_miles} mi")]].sum(
            axis=1
        )
    return (near,)


@app.cell
def _(near, pd):
    def summary(frame: pd.DataFrame) -> dict[str, object]:
        row: dict[str, object] = {"incidents placed": len(frame)}
        for miles in (1, 3, 5):
            row[f"facilities ≤{miles} mi (median)"] = frame[f"any ≤{miles} mi"].median()
            row[f"facilities ≤{miles} mi (total)"] = int(frame[f"any ≤{miles} mi"].sum())
            row[f"share with none ≤{miles} mi"] = f"{(frame[f'any ≤{miles} mi'] == 0).mean():.0%}"
        return row

    _rows = []
    for _frame in ("CSB", "NRC"):
        _f = near[near["frame"] == _frame]
        _rows.append({"frame": _frame, "points": "all", **summary(_f)})
        _rows.append(
            {
                "frame": _frame,
                "points": "street address only",
                **summary(_f[_f["precision"] == "street address"]),
            }
        )
    headline = pd.DataFrame(_rows)
    headline.T
    return (headline,)


@app.cell
def _(near, pd):
    _layers = ["Hospitals", "Nursing homes", "Schools"]
    _rows = []
    for _frame in ("CSB", "NRC"):
        _f = near[near["frame"] == _frame]
        for _layer in _layers:
            _row = {"frame": _frame, "layer": _layer}
            for _m in (1, 3, 5):
                _col = f"{_layer} ≤{_m} mi"
                _vals = _f[_col] if _col in _f else pd.Series(0, index=_f.index)
                _row[f"incidents with ≥1 ≤{_m} mi"] = f"{(_vals > 0).mean():.0%}"
            _rows.append(_row)
    by_layer = pd.DataFrame(_rows)
    by_layer
    return (by_layer,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### The three named incidents, close up

    These are the only incidents we can call skipped on Floodlight's word. For each, the
    facilities within each distance:
    """)
    return


@app.cell
def _(named, near, pd):
    _rows = []
    for _r in named.itertuples():
        _m = near[
            (near["state"] == _r.state)
            & (near["city"].str.upper() == _r.city.upper())
            & ((near["date"] - _r.date).abs() <= pd.Timedelta(days=2))
        ]
        if _m.empty:
            _rows.append({"incident": _r.incident, "placed": False})
            continue
        _best = _m.sort_values("precision", key=lambda s: s != "street address").iloc[0]
        _rows.append(
            {
                "incident": _r.incident,
                "placed": True,
                "precision": _best["precision"],
                **{c: _best[c] for c in near.columns if "≤" in c and not c.startswith("any")},
            }
        )
    named_near = pd.DataFrame(_rows)
    named_near.T
    return (named_near,)


@app.cell(hide_code=True)
def _(csb, csb_in_nrc_frame, csb_linked, headline, mo, nrc, precision):
    _h = headline.set_index(["frame", "points"])
    mo.md(f"""
    ## Result

    - **Step 1.** Neither Floodlight nor EPA publishes the list of skipped incidents.
      Floodlight's 2021 and 2025 counts reproduce exactly from the CSB's accidental release
      list, which holds {len(csb)} events from January 1 to November 15, 2026. EPA lists no
      2026 flight, so none is known to have had the plane, but which 80 Floodlight meant
      can't be recovered.
    - **Step 2.** The public record names three 2026 skipped incidents (Floodlight's own).
      Two are in the CSB list; the Toledo tank leak isn't (the list doesn't say why; a
      terminal tank leak may fall outside the CSB's reporting rule). The broader NRC frame holds
      {len(nrc)} incidents (one per city per day). The two frames barely overlap: only
      {csb_in_nrc_frame} of {len(csb)} CSB events have a report in the NRC frame, and
      {csb_linked} of {len(csb)} could be tied to any NRC report at all, and so to an address.
      The Valero fire is in the NRC five times, but as air releases with no evacuation or
      injury flagged, so our NRC rule misses it.
    - **Step 3.** With points placed (precision table above), the median CSB event has
      {_h.loc[("CSB", "all"), "facilities ≤3 mi (median)"]:.0f} hospitals, nursing homes or
      schools within 3 miles, and {_h.loc[("CSB", "all"), "share with none ≤3 mi"]} have none;
      for the NRC frame the median is {_h.loc[("NRC", "all"), "facilities ≤3 mi (median)"]:.0f}
      and {_h.loc[("NRC", "all"), "share with none ≤3 mi"]} have none. At 5 miles, the share
      with none is {_h.loc[("CSB", "all"), "share with none ≤5 mi"]} (CSB) and
      {_h.loc[("NRC", "all"), "share with none ≤5 mi"]} (NRC).
    - Neither database says what was in the air. The CSB list has no chemical field, and
      the NRC records the caller's first guess.

    Precision of the points, by frame:
    """)
    _ = precision
    return


@app.cell
def _(
    by_layer,
    csb_by_year,
    headline,
    hifld_versions,
    named_check,
    named_near,
    near,
    nrc_funnel,
    precision,
    results,
    started,
    time,
):
    # The repo is public: NRC callers can be private people, so leave out names and street
    # addresses and round points to about 1 km. The NRC id looks up the full public report.
    near.reset_index().drop(
        columns=["company", "street", "zip", "lat", "lon", "g_lat", "g_lon"]
    ).round({"x": 2, "y": 2}).to_csv(results / "incidents_near_facilities.csv", index=False)
    headline.to_csv(results / "headline.csv", index=False)
    by_layer.to_csv(results / "by_layer.csv", index=False)
    named_check.to_csv(results / "named_incidents_in_frames.csv", index=False)
    named_near.to_csv(results / "named_incidents_near.csv", index=False)
    nrc_funnel.to_csv(results / "nrc_funnel.csv", index=False)
    precision.to_csv(results / "location_precision.csv")
    hifld_versions.to_csv(results / "hifld_versions.csv", index=False)
    csb_by_year.to_csv(results / "csb_events_by_year.csv")
    print(f"done in {time.time() - started:.0f} s; results in {results}")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## What didn't work, and what this doesn't show

    - **No list of the 80.** The spike can't name Floodlight's 80. The CSB frame is the file
      Floodlight charted, but it holds more 2026 events than 80, and it leaves out the Toledo
      tank leak Floodlight counted, so Floodlight's 80 isn't simply a subset of it.
    - **The CSB list has no location below city and no chemical.** Placement leans on
      finding the same event in the NRC; where that fails, a city centroid stands in, and
      counts at 1 mile from a centroid mean little.
    - **The NRC frame is our definition**, not Floodlight's or EPA's, and NRC reports are
      unverified first calls: wrong chemicals, wrong ZIP codes, duplicates for one event.
    - **Distance is not exposure.** Wind, release size, duration and chemical decide who
      breathed what. A count of schools within 3 miles says who an emergency manager would
      have needed to warn, not who was harmed.
    - **The NRC workbook changes weekly**, so a later run can give slightly different NRC
      counts. Hashes of every input are printed above.
    """)
    return


if __name__ == "__main__":
    app.run()
