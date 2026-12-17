import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import os
    import sqlite3
    import time
    import zipfile
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import closing
    from pathlib import Path

    import geopandas as gpd
    import marimo as mo
    import matplotlib.pyplot as plt
    import pandas as pd
    import requests

    return Path, ThreadPoolExecutor, closing, gpd, mo, os, pd, plt, requests, sqlite3, time, zipfile


@app.cell
def _(mo):
    mo.md(r"""
    # Which NSI 2026 critical facilities come from frozen HIFLD points?

    The Army Corps' National Structure Inventory (NSI) 2026 says it used HIFLD's hospital,
    nursing home, school, campus and prison layers, and tags each record with a `source`
    (P = Parcel, H = HIFLD). HIFLD Open went offline in 2025 and its layers stopped updating.
    **How many of NSI's hospitals, nursing homes, schools and prisons trace to HIFLD points, and
    how many of those no longer match a current facility?**
    """)
    return


@app.cell
def _(Path, os):
    CACHE = Path(os.environ.get("NSI_HIFLD_CACHE", Path.home() / ".cache" / "nsi-hifld"))
    CACHE.mkdir(parents=True, exist_ok=True)
    RESULTS = Path(__file__).parent / "results"
    RESULTS.mkdir(exist_ok=True)
    ALL_STATES = [
        "AL",
        "AK",
        "AZ",
        "AR",
        "CA",
        "CO",
        "CT",
        "DE",
        "DC",
        "FL",
        "GA",
        "HI",
        "ID",
        "IL",
        "IN",
        "IA",
        "KS",
        "KY",
        "LA",
        "ME",
        "MD",
        "MA",
        "MI",
        "MN",
        "MS",
        "MO",
        "MT",
        "NE",
        "NV",
        "NH",
        "NJ",
        "NM",
        "NY",
        "NC",
        "ND",
        "OH",
        "OK",
        "OR",
        "PA",
        "RI",
        "SC",
        "SD",
        "TN",
        "TX",
        "UT",
        "VT",
        "VA",
        "WA",
        "WV",
        "WI",
        "WY",
    ]
    _env = os.environ.get("NSI_STATES", "all")
    STATES = ALL_STATES if _env == "all" else _env.upper().split(",")
    assert set(STATES) <= set(ALL_STATES), f"unknown state in NSI_STATES={_env}"
    return CACHE, RESULTS, STATES


@app.cell
def _(mo):
    mo.md(r"""
    ## 1. The NSI records

    USACE serves NSI 2026 as one GeoPackage per state (`/nsiapi/files/<ST>.gpkg`; the GeoParquet
    files the documentation mentions aren't served yet). A state file runs from 100 MB to several
    GB, so we download one at a time, keep only the records whose occupancy type could be a
    critical facility, plus a count of every record by occupancy type and source, and delete the
    file. The rows we keep are cached, so a rerun doesn't download again.

    Occupancy types kept: COM6 (hospital), RES6 (nursing home), EDU1 (school), EDU2
    (college), RES5 (institutional dormitory) and GOV1 (government services). NSI has no prison
    occupancy type, so we keep RES5 and GOV1 to find out which one prisons got.
    """)
    return


@app.cell
def _(CACHE, STATES, ThreadPoolExecutor, closing, pd, requests, sqlite3, time):
    def fetch_state(st: str) -> str:
        """Download one state's GeoPackage, keep the rows we need, delete the file."""
        rows_file = CACHE / f"nsi_{st}_critical.parquet"
        counts_file = CACHE / f"nsi_{st}_counts.parquet"
        if rows_file.exists() and counts_file.exists():
            return f"{st}: cached"
        keep = ("COM6", "RES6", "EDU1", "EDU2", "RES5", "GOV1")
        cols = "fd_id, occtype, source, x, y, sqft, students, pop2amu65, pop2amo65, ftprntid"
        where = " or ".join(f"occtype like '{o}%'" for o in keep)
        gpkg = CACHE / f"{st}.gpkg"
        t0 = time.time()
        for attempt in range(4):
            try:
                with requests.get(
                    f"https://nsi.sec.usace.army.mil/nsiapi/files/{st}.gpkg",
                    stream=True,
                    timeout=120,
                ) as r:
                    r.raise_for_status()
                    with open(gpkg, "wb") as f:
                        for chunk in r.iter_content(chunk_size=1 << 22):
                            f.write(chunk)
                break
            except requests.RequestException as e:
                print(f"{st}: download attempt {attempt + 1} failed: {e}", flush=True)
                time.sleep(30 * (attempt + 1))
        else:
            raise RuntimeError(f"{st}: download failed four times")
        # closing(): sqlite3's own context manager commits but leaves the file open.
        with closing(sqlite3.connect(gpkg)) as db:
            rows = pd.read_sql(f"select {cols} from nsi where {where}", db)
            counts = pd.read_sql(
                "select substr(occtype, 1, instr(occtype || '-', '-') - 1) as occ, source, "
                "count(*) as n from nsi group by 1, 2",
                db,
            )
        assert len(counts) > 0, f"{st}: empty NSI file"
        rows.insert(0, "state", st)
        counts.insert(0, "state", st)
        rows.to_parquet(rows_file)
        counts.to_parquet(counts_file)
        size_mb = gpkg.stat().st_size / 1e6
        gpkg.unlink()
        return (
            f"{st}: {size_mb:,.0f} MB, {counts.n.sum():,} records, {len(rows):,} kept, "
            f"{time.time() - t0:.0f}s"
        )

    # Four downloads at a time: one connection to the NSI server is often slower than four.
    with ThreadPoolExecutor(max_workers=4) as _pool:
        for _line in _pool.map(fetch_state, STATES):
            print(_line, flush=True)

    nsi = pd.concat([pd.read_parquet(CACHE / f"nsi_{s}_critical.parquet") for s in STATES])
    nsi_counts = pd.concat([pd.read_parquet(CACHE / f"nsi_{s}_counts.parquet") for s in STATES])
    nsi["occ"] = nsi.occtype.str.split("-").str[0]
    print(f"{len(STATES)} states, {nsi_counts.n.sum():,} NSI records, {len(nsi):,} kept")
    return nsi, nsi_counts


@app.cell
def _(mo):
    mo.md(r"""
    ## 2. What does `source = 'H'` cover?

    The 2026 documentation defines `source` as "the source of the initial iteration of the
    structure (i.e. P = Parcel, H = HIFLD)". The 2022 documentation had more codes: P = Parcel,
    E = ESRI (business data), H = HIFLD Hospital, N = HIFLD Nursing Home, S = NCES, X = HAZUS. The
    2026 files contain only P and H. If H still meant "HIFLD", it would cover hospitals, nursing
    homes, schools and little else.
    """)
    return


@app.cell
def _(RESULTS, nsi_counts, pd):
    _c = nsi_counts.pivot_table(index="occ", columns="source", values="n", aggfunc="sum")
    _c = _c.fillna(0).astype(int)
    _c["total"] = _c.sum(axis=1)
    _c["share_H"] = (_c.H / _c.total).round(3)
    _critical = ["COM6", "RES6", "EDU1", "EDU2", "RES5", "GOV1"]
    source_table = pd.concat(
        [
            _c.loc[[o for o in _critical if o in _c.index]],
            _c.drop(_critical, errors="ignore").sort_values("H", ascending=False).head(6),
            _c.sum()
            .to_frame("all occupancy types")
            .T.assign(share_H=lambda d: (d.H / d.total).round(3)),
        ]
    )
    source_table.to_csv(RESULTS / "source_by_occupancy.csv")
    source_table
    return (source_table,)


@app.cell
def _(mo, source_table):
    _all = source_table.loc["all occupancy types"]
    _non_critical_h = source_table.drop(
        ["COM6", "RES6", "EDU1", "EDU2", "RES5", "GOV1", "all occupancy types"], errors="ignore"
    ).H.sum()
    mo.md(f"""
    **H is not "HIFLD".** {int(_all.H):,} of {int(_all.total):,} records ({_all.share_H:.1%})
    are tagged H, and the largest H groups are retail, farm and office buildings, which HIFLD
    has no layer for. In 2026 H reads as "not from a parcel": business data and facility layers
    together. Almost every hospital, nursing home and school record is H, so the tag can't tell
    a HIFLD point from a business-data point. To find which records trace to HIFLD, we match them
    to HIFLD's own points instead.
    (The six largest non-critical H groups shown above alone hold {int(_non_critical_h):,}
    H records.)
    """)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 3. HIFLD's points and today's rosters

    **HIFLD Next** keeps copies of the HIFLD Open layers as they were when HIFLD Open shut down.
    We use hospitals (v1.1.1), nursing homes (which also hold assisted living), public and
    private schools, colleges and prison boundaries.

    **Current rosters** to check them against:

    - Nursing homes: CMS Provider Information, November 2026, with coordinates.
    - Hospitals: CMS Hospital General Information, October 2026. It has no coordinates, so we
      match on name and ZIP, and only for general acute and critical access hospitals, the types
      CMS lists almost completely.
    - Public schools: NCES EDGE school locations, 2024–25, matched on the NCES ID.
    - Private schools: NCES EDGE private school locations, 2023–24 (PSS), matched on the PPIN.

    Prisons and colleges have no national roster here, so for them we only use HIFLD's own
    status field.
    """)
    return


@app.cell
def _(CACHE, STATES, gpd, pd, requests):
    def cached(url: str, name: str) -> str:
        """Download url into the cache once and return the local path."""
        path = CACHE / name
        if not path.exists():
            r = requests.get(url, timeout=300)
            r.raise_for_status()
            path.write_bytes(r.content)
        return str(path)

    _bucket = "https://storage.googleapis.com/hifld-next-datasets-prod/hifld"
    _layers = {
        "hospital": "hospitals-3/hospitals-3/v1.1.1/geoparquet/hospitals-3.parquet",
        "nursing_home": "nursing-homes/nursing-homes/v1.0.0/geoparquet/nursing-homes.parquet",
        "public_school": "public-schools/public-schools/v1.0.0/geoparquet/public-schools.parquet",
        "private_school": "private-schools/private-schools/v1.0.0/geoparquet/"
        "private-schools.parquet",
        "college": "colleges-and-universities/colleges-and-universities/v1.0.0/geoparquet/"
        "colleges-and-universities.parquet",
        "prison": "prison-boundaries-1/prison-boundaries-1/v1.0.0/geoparquet/"
        "prison-boundaries-1.parquet",
    }
    _id_col = {
        "hospital": "source_ID",
        "nursing_home": "source_ID",
        "public_school": "NCESID",
        "private_school": "NCESID",
        "college": "IPEDSID",
        "prison": "FACILITYID",
    }
    _frames = []
    for _layer, _path in _layers.items():
        _g = gpd.read_parquet(cached(f"{_bucket}/{_path}", _path.split("/")[-1]))
        _g = _g[_g.STATE.isin(STATES)].to_crs(5070)
        _frames.append(
            gpd.GeoDataFrame(
                {
                    "layer": _layer,
                    "hid": _layer + ":" + _g[_id_col[_layer]].astype(str),
                    "native_id": _g[_id_col[_layer]].astype(str),
                    "name": _g.NAME,
                    "address": _g.ADDRESS,
                    "city": _g.CITY,
                    "state": _g.STATE,
                    "zip": _g.ZIP.astype(str).str[:5],
                    "kind": _g.TYPE.astype(str),
                    "status": _g.STATUS.astype(str),
                    "boundary": _g.geometry,
                },
                geometry=_g.geometry.representative_point(),
                crs=5070,
            )
        )
    # 85 colleges appear twice under one IPEDS ID; keep one row per facility.
    hifld = pd.concat(_frames, ignore_index=True).drop_duplicates("hid").reset_index(drop=True)
    hifld.groupby("layer").size()
    return cached, hifld


@app.cell
def _(STATES, cached, gpd, pd, zipfile):
    _cms = "https://data.cms.gov/provider-data/sites/default/files/resources"
    _nh = pd.read_csv(
        cached(
            f"{_cms}/9922f04cf94ba3989edb593db05b27b8_1795025715/NH_ProviderInfo_Nov2026.csv",
            "cms_nh.csv",
        ),
        dtype=str,
    )
    _nh = _nh[_nh.State.isin(STATES)].dropna(subset=["Latitude", "Longitude"])
    cms_nh = gpd.GeoDataFrame(
        {
            "ccn": _nh["CMS Certification Number (CCN)"],
            "name": _nh["Provider Name"],
            "state": _nh.State,
        },
        geometry=gpd.points_from_xy(_nh.Longitude.astype(float), _nh.Latitude.astype(float)),
        crs=4326,
    ).to_crs(5070)

    _h = pd.read_csv(
        cached(
            f"{_cms}/d3bf87c5505155f549d603688414f3c6_1793059553/Hospital_General_Information_2.csv",
            "cms_hosp.csv",
        ),
        dtype=str,
    )
    cms_hosp = _h[_h.State.isin(STATES)].rename(
        columns={"Facility Name": "name", "Address": "address", "State": "state"}
    )
    cms_hosp["zip"] = cms_hosp["ZIP Code"].str[:5]

    _edge = "https://nces.ed.gov/programs/edge/data"
    _pub = pd.read_csv(
        zipfile.ZipFile(
            cached(f"{_edge}/EDGE_GEOCODE_PUBLICSCH_2425.zip", "EDGE_PUBLIC_2425.zip")
        ).open("EDGE_GEOCODE_PUBLICSCH_2425.TXT"),
        sep="|",
        header=None,
        usecols=[0, 2, 6, 12, 13],
        names=["nces_id", "name", "state", "lat", "lon"],
        dtype={0: str},
        encoding="latin1",
    )
    _priv = gpd.read_file(
        f"zip://{cached(f'{_edge}/EDGE_GEOCODE_PRIVATESCH_2324.zip', 'EDGE_PRIVATE_2324.zip')}"
        "!EDGE_GEOCODE_PRIVATESCH_2324.shp",
        ignore_geometry=True,
    ).rename(
        columns={"PPIN": "nces_id", "NAME": "name", "STATE": "state", "LAT": "lat", "LON": "lon"}
    )
    _schools = pd.concat([_pub.assign(layer="public_school"), _priv.assign(layer="private_school")])
    _schools = _schools[_schools.state.isin(STATES)]
    nces = gpd.GeoDataFrame(
        _schools[["layer", "nces_id", "name"]],
        geometry=gpd.points_from_xy(_schools.lon.astype(float), _schools.lat.astype(float)),
        crs=4326,
    ).to_crs(5070)
    print(
        f"CMS nursing homes {len(cms_nh):,}, CMS hospitals {len(cms_hosp):,}, "
        f"NCES schools {len(nces):,}"
    )
    return cms_hosp, cms_nh, nces


@app.cell
def _(mo):
    mo.md(r"""
    ## 4. Which NSI records sit on a HIFLD point?

    For each NSI record we find the nearest HIFLD point of the matching kind: COM6 to hospitals,
    RES6 to nursing homes, EDU1 to public and private schools, EDU2 to colleges. NSI moves a
    facility's point onto a building footprint, and a big campus becomes several records, so the
    NSI point won't sit exactly on the HIFLD point. We count a record as **traced to HIFLD** if
    its nearest HIFLD point is within 250 m, and report 100 m and 500 m as the range.
    """)
    return


@app.cell
def _(gpd, hifld, nsi, pd):
    _pairs = {
        "COM6": ["hospital"],
        "RES6": ["nursing_home"],
        "EDU1": ["public_school", "private_school"],
        "EDU2": ["college"],
    }
    _pts = gpd.GeoDataFrame(nsi, geometry=gpd.points_from_xy(nsi.x, nsi.y), crs=4326).to_crs(5070)
    _out = []
    for _occ, _layers in _pairs.items():
        _left = _pts[_pts.occ == _occ]
        _right = hifld[hifld.layer.isin(_layers)][["hid", "layer", "geometry"]]
        _j = gpd.sjoin_nearest(_left, _right, how="left", max_distance=5000, distance_col="dist")
        _out.append(_j.drop_duplicates("fd_id").drop(columns="index_right"))
    nsi_matched = pd.concat(_out, ignore_index=True)
    nsi_matched["dist"] = nsi_matched.dist.fillna(float("inf"))
    nsi_pts = _pts
    return nsi_matched, nsi_pts


@app.cell
def _(RESULTS, nsi_matched, pd):
    _bands = [100, 250, 500]
    match_bands = pd.DataFrame(
        {
            f"within {b} m": nsi_matched.groupby(["occ", "source"]).dist.apply(
                lambda d, b=b: (d <= b).mean()
            )
            for b in _bands
        }
    ).round(3)
    match_bands.insert(0, "records", nsi_matched.groupby(["occ", "source"]).size())
    match_bands.to_csv(RESULTS / "nsi_records_near_hifld.csv")
    match_bands
    return (match_bands,)


@app.cell
def _(mo):
    mo.md(r"""
    **Prisons.** NSI has no prison occupancy type. To see what prisons became, we take every
    kept NSI record inside a HIFLD prison boundary and count its occupancy type.
    """)
    return


@app.cell
def _(gpd, hifld, nsi_pts):
    _prisons = hifld[hifld.layer == "prison"].set_geometry("boundary")
    _inside = gpd.sjoin(nsi_pts, _prisons[["hid", "status", "boundary"]], predicate="within")
    prison_occ = _inside.groupby(["occ", "source"]).size().unstack(fill_value=0)
    prisons_with_nsi = _inside.drop_duplicates("hid")
    print(
        f"{_prisons.hid.nunique():,} HIFLD prisons; {len(prisons_with_nsi):,} contain at least "
        "one NSI RES5, GOV1, EDU or COM6 record"
    )
    prison_occ
    return (prisons_with_nsi,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 5. Is each HIFLD facility still there?

    For every HIFLD facility we decide one of four things:

    - **current**: today's roster has it. Schools: the NCES ID is on the roster, or another
      NCES school sits within 250 m (a new ID at the same site). Nursing homes: a CMS home within
      250 m, or the same name in the state. Hospitals: the same name or street address in the
      same ZIP, or the same name in the state.
    - **gone**: HIFLD itself marks it closed, or a public school's NCES ID is off the roster
      with no NCES school within 250 m.
    - **not on roster**: a nursing home or general hospital that CMS doesn't list, or a private
      school missing from the private school survey. That isn't proof it closed: the hand check
      in section 8 found most of these still operating, often renamed, never Medicare-certified,
      billed under a parent hospital, or simply missing from a voluntary survey. We report it
      as an upper bound only.
    - **unchecked**: no roster covers it: assisted living, other hospital types (psychiatric,
      rehabilitation, military and so on), colleges and prisons HIFLD lists as open.
    """)
    return


@app.cell
def _(cms_hosp, cms_nh, gpd, hifld, nces, pd):
    from rapidfuzz import fuzz

    _drop = r"\b(the|of|inc|llc|center|centre|ctr|and|hospital|medical|health|healthcare)\b"

    def norm(s: pd.Series) -> pd.Series:
        return (
            s.fillna("")
            .str.lower()
            .str.replace(r"[^a-z0-9 ]", " ", regex=True)
            .str.replace(_drop, " ", regex=True)
            .str.split()
            .str.join(" ")
        )

    def name_found(names: pd.Series, groups: pd.Series, roster: pd.DataFrame, by: str) -> pd.Series:
        """True where a roster entry in the same group (state or ZIP) has a similar name."""
        lookup = roster.assign(n=norm(roster.name)).groupby(by).n.apply(list).to_dict()
        normed = norm(names)
        return pd.Series(
            [
                any(fuzz.token_set_ratio(n, c) >= 90 for c in lookup.get(g, []))
                for n, g in zip(normed, groups, strict=True)
            ],
            index=names.index,
        )

    fac = hifld.copy()
    fac["check"] = "unchecked"
    fac["why"] = ""

    # Hospitals: HIFLD's own status, then CMS by name within the ZIP, then within the state.
    _h = fac.layer == "hospital"
    _closed = _h & (fac.status == "CLOSED")
    fac.loc[_closed, ["check", "why"]] = ["gone", "closed per HIFLD"]
    _acute = _h & ~_closed & fac.kind.isin(["GENERAL ACUTE CARE", "CRITICAL ACCESS"])
    _a = fac[_acute]

    # Same ZIP and the same house number and first street word also counts as a match.
    def _street_key(zips: pd.Series, addresses: pd.Series) -> pd.Series:
        return zips + " " + addresses.fillna("").str.upper().str.split().str[:2].str.join(" ")

    _cms_keys = set(_street_key(cms_hosp.zip, cms_hosp.address))
    _same_street = _street_key(_a.zip, _a.address).isin(_cms_keys)
    _in_zip = name_found(_a.name, _a.zip, cms_hosp, "zip") | _same_street
    _in_state = name_found(_a.name, _a.state, cms_hosp, "state")
    fac.loc[_in_zip[_in_zip].index, ["check", "why"]] = ["current", "CMS, same ZIP"]
    _else = _in_state & ~_in_zip
    fac.loc[_else[_else].index, ["check", "why"]] = ["current", "CMS, same state"]
    _miss = ~_in_zip & ~_in_state
    fac.loc[_miss[_miss].index, ["check", "why"]] = ["not on roster", "not in CMS"]

    # Nursing homes (not assisted living): a CMS home within 250 m, or the same name in the state.
    _n = fac[(fac.layer == "nursing_home") & (fac.kind == "NURSING HOME")]
    _near = gpd.sjoin_nearest(
        _n[["hid", "geometry"]], cms_nh[["geometry"]], max_distance=250, how="left"
    ).drop_duplicates("hid")
    _near_ok = pd.Series(_near.index_right.notna().to_numpy(), index=_n.index)
    _named = name_found(_n.name, _n.state, cms_nh, "state")
    fac.loc[_near_ok[_near_ok].index, ["check", "why"]] = ["current", "CMS within 250 m"]
    _else = _named & ~_near_ok
    fac.loc[_else[_else].index, ["check", "why"]] = ["current", "CMS, same name in state"]
    _miss = ~_near_ok & ~_named
    fac.loc[_miss[_miss].index, ["check", "why"]] = ["not on roster", "not in CMS"]

    # Schools: the ID on NCES's current roster; failing that, another NCES school within 250 m
    # (a new ID at the same site); failing both, gone.
    for _layer in ["public_school", "private_school"]:
        _roster = nces[nces.layer == _layer]
        _s = fac[fac.layer == _layer]
        _on = _s.native_id.isin(set(_roster.nces_id))
        _j = gpd.sjoin_nearest(_s[["geometry"]], _roster[["geometry"]], max_distance=250)
        _site = _s.index.isin(_j.index) & ~_on
        _closed_flag = _s.status.isin(["2", "6"])
        fac.loc[_s.index[_on], ["check", "why"]] = ["current", "NCES ID on roster"]
        fac.loc[_s.index[_site], ["check", "why"]] = ["current", "new NCES ID at same site"]
        _gone = ~_on & ~_site
        fac.loc[_s.index[_gone & _closed_flag], ["check", "why"]] = ["gone", "closed per HIFLD"]
        # The private school survey drops schools that don't respond, so a missing private
        # school is "not on roster", not gone (the hand check in section 8 found 0 of 13 closed).
        fac.loc[_s.index[_gone & ~_closed_flag], ["check", "why"]] = [
            "gone" if _layer == "public_school" else "not on roster",
            "NCES ID not on roster",
        ]

    # Prisons and colleges: HIFLD's own status only.
    fac.loc[(fac.layer == "prison") & (fac.status == "CLOSED"), ["check", "why"]] = [
        "gone",
        "closed per HIFLD",
    ]
    fac.loc[(fac.layer == "college") & (fac.status != "A"), ["check", "why"]] = [
        "gone",
        "not active per HIFLD",
    ]
    fac.groupby(["layer", "check", "why"]).size().to_frame("facilities")
    return fac, name_found


@app.cell
def _(mo):
    mo.md(r"""
    ## 6. Does NSI still carry the facilities that are gone?

    For each HIFLD facility we measure the distance to the nearest NSI record of the matching
    occupancy type (for prisons: any kept record inside the boundary). A facility is **carried**
    if that record is within 250 m. If NSI had checked HIFLD's points against a current source,
    gone facilities would be carried less often than current ones.

    As a control we take facilities on today's roster that **HIFLD doesn't have**: NCES school
    IDs missing from HIFLD's school layers, and CMS nursing homes with no HIFLD point within
    250 m and no HIFLD nursing home of the same name in the state. If NSI found facilities on
    its own, it would carry these about as often as HIFLD's.
    """)
    return


@app.cell
def _(RESULTS, cms_nh, fac, gpd, name_found, nces, nsi_pts, pd, prisons_with_nsi):
    _occ_of = {
        "hospital": "COM6",
        "nursing_home": "RES6",
        "public_school": "EDU1",
        "private_school": "EDU1",
        "college": "EDU2",
    }

    def nearest_nsi(points: gpd.GeoDataFrame, occ: str) -> pd.Series:
        """Distance in metres from each point to the nearest NSI record of one occupancy type."""
        j = gpd.sjoin_nearest(
            points[["geometry"]],
            nsi_pts[nsi_pts.occ == occ][["geometry"]],
            how="left",
            max_distance=5000,
            distance_col="d",
        )
        return j.groupby(level=0).d.min().reindex(points.index).fillna(float("inf"))

    _fac = fac.assign(nsi_dist=float("inf"))
    for _layer, _occ in _occ_of.items():
        _m = _fac.layer == _layer
        _fac.loc[_m, "nsi_dist"] = nearest_nsi(_fac[_m], _occ)
    _fac.loc[_fac.hid.isin(prisons_with_nsi.hid), "nsi_dist"] = 0.0

    # Control: facilities on today's roster that HIFLD doesn't have.
    _new_pub = nces[(nces.layer == "public_school") & ~nces.nces_id.isin(fac.native_id)]
    _new_priv = nces[(nces.layer == "private_school") & ~nces.nces_id.isin(fac.native_id)]
    _hifld_nh = fac[fac.layer == "nursing_home"][["geometry"]]
    _nh_near = gpd.sjoin_nearest(cms_nh, _hifld_nh, how="left", max_distance=250)
    _no_point = ~cms_nh.index.isin(_nh_near[_nh_near.index_right.notna()].index)
    _hifld_names = fac[fac.layer == "nursing_home"]
    _no_name = ~name_found(cms_nh.name, cms_nh.state, _hifld_names, "state")
    _new_nh = cms_nh[_no_point & _no_name]
    new_fac = pd.concat(
        [
            pd.DataFrame({"layer": "public_school", "nsi_dist": nearest_nsi(_new_pub, "EDU1")}),
            pd.DataFrame({"layer": "private_school", "nsi_dist": nearest_nsi(_new_priv, "EDU1")}),
            pd.DataFrame({"layer": "nursing_home", "nsi_dist": nearest_nsi(_new_nh, "RES6")}),
        ]
    ).assign(check="new (not in HIFLD)")

    _all = pd.concat([_fac[["layer", "check", "nsi_dist"]], new_fac])
    carry = (
        _all.groupby(["layer", "check"])
        .nsi_dist.agg(
            facilities="size",
            carried_100m=lambda d: (d <= 100).mean(),
            carried_250m=lambda d: (d <= 250).mean(),
            carried_500m=lambda d: (d <= 500).mean(),
        )
        .round(3)
    )
    carry.to_csv(RESULTS / "carry_rates.csv")
    carry
    return (carry,)


@app.cell
def _(RESULTS, carry, plt):
    _layers = ["hospital", "nursing_home", "public_school", "private_school"]
    _checks = ["current", "gone", "not on roster", "new (not in HIFLD)"]
    _colors = {
        "current": "#2a6f97",
        "gone": "#c8553d",
        "not on roster": "#e0a458",
        "new (not in HIFLD)": "#9aa5ad",
    }
    _fig, _ax = plt.subplots(figsize=(8, 4.6))
    for _i, _check in enumerate(_checks):
        _vals = [carry.carried_250m.get((layer, _check), float("nan")) for layer in _layers]
        _ax.bar(
            [x + (_i - 1.5) * 0.2 for x in range(len(_layers))],
            _vals,
            width=0.2,
            label=_check,
            color=_colors[_check],
        )
    _ax.set_xticks(range(len(_layers)), [x.replace("_", " ") for x in _layers])
    _ax.set_ylabel("share with an NSI record within 250 m")
    _ax.set_ylim(0, 1)
    _ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=4)
    _ax.set_title("Share of facilities NSI 2026 carries, by what today's roster says")
    _ax.spines[["top", "right"]].set_visible(False)
    _fig.tight_layout()
    _fig.savefig(RESULTS / "carry_rates.png", dpi=150)
    _fig
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 7. The headline: NSI records that sit on gone facilities

    Each NSI record traced to a HIFLD point (nearest within 250 m; the range uses 100 m and
    500 m) takes that facility's check. Prison records take their prison's check.
    """)
    return


@app.cell
def _(RESULTS, fac, gpd, nsi_matched, nsi_pts, pd):
    _rows = []
    for _band in [100, 250, 500]:
        _t = nsi_matched[(nsi_matched.source == "H") & (nsi_matched.dist <= _band)]
        _t = _t.merge(fac[["hid", "check", "why"]], on="hid")
        _rows.append(_t.assign(band=_band))
    _prisons = fac[fac.layer == "prison"].set_geometry("boundary")
    _p = gpd.sjoin(
        nsi_pts[nsi_pts.source == "H"],
        _prisons[["hid", "check", "why", "boundary"]],
        predicate="within",
    ).drop_duplicates("fd_id")
    for _band in [100, 250, 500]:
        _rows.append(pd.DataFrame(_p.drop(columns="geometry")).assign(layer="prison", band=_band))
    traced = pd.concat(_rows, ignore_index=True)

    _h_total = nsi_pts[nsi_pts.source == "H"].groupby("occ").size()
    headline = traced.groupby(["band", "layer", "check"]).size().unstack("check", fill_value=0)
    headline["traced"] = headline.sum(axis=1)
    for _col in ["current", "gone", "not on roster", "unchecked"]:
        if _col not in headline:
            headline[_col] = 0
    headline["gone_share"] = (headline.gone / headline.traced).round(3)
    headline["upper_share"] = ((headline.gone + headline["not on roster"]) / headline.traced).round(
        3
    )
    headline.to_csv(RESULTS / "nsi_records_by_check.csv")

    _gone = traced[(traced.band == 250) & traced.check.isin(["gone", "not on roster"])]
    gone_list = (
        _gone.groupby("hid")
        .size()
        .rename("nsi_records")
        .to_frame()
        .join(fac.set_index("hid")[["layer", "name", "city", "state", "check", "why"]])
        .sort_values(["layer", "state", "name"])
    )
    gone_list.to_csv(RESULTS / "gone_facilities_in_nsi.csv")
    print(f"H records kept, by occupancy: {_h_total.to_dict()}")
    headline
    return gone_list, headline, traced


@app.cell
def _(mo, traced):
    _t = traced.drop_duplicates(["band", "fd_id"])
    _shares = {}
    for _b in [100, 250, 500]:
        _x = _t[_t.band == _b]
        _shares[_b] = (
            len(_x),
            int((_x.check == "gone").sum()),
            int((_x.check == "not on roster").sum()),
        )
    _n, _g, _nr = _shares[250]
    _lo = min(g / n for n, g, _ in _shares.values())
    _hi = max(g / n for n, g, _ in _shares.values())
    _up = max((g + r) / n for n, g, r in _shares.values())
    _text = f"""
    At 250 m, **{_n:,} NSI records trace to a HIFLD hospital, nursing home, school, college or
    prison. {_g:,} of them ({_g / _n:.1%}) sit on a facility that is gone** (HIFLD itself
    marks it closed, or the public school's NCES ID is gone with no school at the site). Across
    100–500 m that share runs from **{_lo:.1%} to {_hi:.1%}**. Another {_nr:,} records
    ({_nr / _n:.1%}) sit on a facility missing from an incomplete roster (CMS's hospital and
    nursing home lists, the private school survey), which makes
    **{_up:.1%}** the upper bound.
    """
    print(_text)
    mo.md(_text)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 8. Hand check: are the flagged facilities really gone?

    The flags above come from HIFLD's own status field and from roster lookups, and either can
    be wrong. We drew a random sample (seed 1) of 70 flagged facilities that NSI still carries,
    from the first 35 states processed: 20 hospitals HIFLD marks closed, 20 nursing homes and 15
    hospitals CMS doesn't list, and 15 schools whose NCES ID was off the roster (13 private, 2
    public). Each was looked up on the web (the facility's site, state licensing, CMS Care
    Compare, NCES, local news), and the verdict, source and a one-line note are in
    `hand_check.csv`.
    """)
    return


@app.cell
def _(Path, pd):
    hand = pd.read_csv(Path(__file__).parent / "hand_check.csv", dtype=str)
    hand_table = hand.groupby(["layer", "why", "verdict"]).size().unstack("verdict", fill_value=0)
    hand_table["checked"] = hand_table.sum(axis=1)
    hand_table
    return (hand,)


@app.cell
def _(hand, mo):
    def _gone_at_site(mask):  # closed, or moved away: either way the NSI point is stale
        sub = hand[mask]
        return int(sub.verdict.isin(["closed", "operating_moved"]).sum()), len(sub)

    _hc, _hn = _gone_at_site((hand.layer == "hospital") & (hand.why == "closed per HIFLD"))
    _cc, _cn = _gone_at_site(hand.why == "not in CMS")
    _pc, _pn = _gone_at_site(hand.layer == "private_school")
    _uc, _un = _gone_at_site(hand.layer == "public_school")
    _text = f"""
    - **Hospitals HIFLD marks closed: {_hc} of {_hn}** no longer run a hospital at that
      point (closed, or moved to a new building). HIFLD's flag is right, and NSI carries them.
    - **Hospitals and nursing homes CMS doesn't list: {_cc} of {_cn}** are gone. Most are
      operating, renamed, never Medicare-certified or billed under a parent hospital.
    - **Private schools missing from the survey: {_pc} of {_pn}**; **public schools with the
      NCES ID gone: {_uc} of {_un}**.

    So "gone" is a firm count, and "not on roster" overstates closures several times over.
    """
    print(_text)
    mo.md(_text)
    return


if __name__ == "__main__":
    app.run()
