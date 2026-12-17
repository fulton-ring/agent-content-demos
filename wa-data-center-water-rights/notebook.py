import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import json
    import os
    import time
    from pathlib import Path

    import geopandas as gpd
    import marimo as mo
    import pandas as pd
    import requests

    here = Path(mo.notebook_dir() or ".")
    cache = Path(os.environ.get("WADC_CACHE", Path.home() / ".cache" / "wa-data-center-water"))
    results = Path(os.environ.get("WADC_RESULTS", here / "results"))
    cache.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    started = time.time()

    def arcgis_query(layer_url: str, params: dict, cache_name: str, max_pages: int = 20) -> list:
        """Page through an ArcGIS FeatureServer query (bounded), cached on disk as JSON."""
        cache_file = cache / cache_name
        if cache_file.exists():
            return json.loads(cache_file.read_text())
        features: list = []
        for page in range(max_pages):
            body = {**params, "f": "json", "resultOffset": len(features), "resultRecordCount": 2000}
            for attempt in range(4):
                response = requests.post(f"{layer_url}/query", data=body, timeout=180)
                if response.ok and "error" not in response.json():
                    break
                print(f"{layer_url}: HTTP {response.status_code}, attempt {attempt + 1} of 4")
                time.sleep(2**attempt)
            else:
                raise RuntimeError(f"{layer_url} failed on page {page}: {response.text[:300]}")
            payload = response.json()
            features += payload["features"]
            if not payload.get("exceededTransferLimit"):
                cache_file.write_text(json.dumps(features))
                return features
        raise RuntimeError(f"{layer_url}: more than {max_pages} pages")

    return arcgis_query, cache, gpd, here, mo, pd, requests, results, started, time


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # How many data centers does Washington have, and which water rights serve them?

    In December 2026 the Department of Ecology sent the legislature
    [*Energy and Water Use by Data Centers in Washington State*](https://apps.ecology.wa.gov/publications/documents/2601015.pdf)
    (publication 26-01-015, required by the 2026 supplemental budget, ESSB 5998 §302(42)). Its count
    of data centers is one sentence: "Industry trackers suggest that there may be between 82 and 121
    data centers in Washington State", citing Cleanview (82) and Data Center Map (121). On water it
    found three active state water rights serving data centers, all in the Quincy Basin, from 55 to
    227.5 acre-feet a year. The two municipal suppliers it asked for data, the City of Quincy and
    the East Wenatchee Water District, did not answer.

    We test whether public records close that gap. Steps:

    1. Build a named list of Washington data-center campuses, each with a source record, and
       locate them through Ecology's own facility database.
    2. Check it against OpenStreetMap, an independent open map.
    3. Count campuses, with a low and a high bound.
    4. Search Ecology's open Water Rights Tracking System for rights held by data-center operators.
    5. Place each campus inside (or outside) a Department of Health public water system's service
       area, so each one has a named water supplier.
    6. Compare our count with the trackers the state used, market by market.
    7. Look for a second record of the Puget Sound campuses in air-agency data.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1. The named list

    `facilities.csv` is our research product: one row per campus (a campus with several buildings
    is one row), each with the public record that names it, such as an operator page, a county or
    city permit, a PUD filing, a port page or a news report quoting one of those. We built it by
    hand from those sources in December 2026. A row's `status` is what its source says:
    operating, construction, planned or closed. `status_confirmed` is false where the only record
    is old (a 2010 permit, a hazardous-materials filing) or the source itself hedges.
    `source_kind` sorts the source: operator, government, permit, press or tracker.

    Two columns come from Ecology itself, which the report's authors didn't use for the count:

    - `ecology_air_permit`: the approval orders on Ecology's
      [data-center air-quality page](https://ecology.wa.gov/air-climate/air-quality/data-centers),
      which permits backup diesel generators. Ecology says it "is not a complete list".
    - `ecology_fsid`: Ecology Facility/Site IDs whose record names the campus or sits at its
      address (air, stormwater, industrial wastewater and hazardous-materials records), from the
      open `WAECY_Geoservices/ECY` service. We found them by searching that service for
      data-center names and operator names.
    """)
    return


@app.cell
def _(here, pd):
    facilities = pd.read_csv(here / "facilities.csv", dtype={"ecology_fsid": str})
    assert facilities["name"].is_unique, "one row per campus"
    assert facilities["source_url"].str.startswith("http").all(), "every campus needs a source"
    assert set(facilities["status"]) <= {"operating", "construction", "planned", "closed"}
    print(
        f"{len(facilities)} campuses; {facilities['ecology_air_permit'].notna().sum()} with an "
        f"Ecology air permit, {facilities['ecology_fsid'].notna().sum()} with an Ecology facility "
        f"record, {facilities[['lat', 'lon']].notna().all(axis=1).sum()} located by their source"
    )
    pd.crosstab(facilities["county"].fillna("not stated"), facilities["status"], margins=True)
    return (facilities,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    **Locating campuses.** Water suppliers are found by location, so every campus needs a
    point. In order: the source's own coordinates; else Ecology's facility coordinates for the
    campus's first `ecology_fsid`; else the Census Bureau geocoder on a street address (accepted
    only when the matched street matches ours, since it otherwise falls back to a near-miss
    address).
    Campuses with no street address (a parcel description, a planned site) stay unlocated.
    """)
    return


@app.cell
def _(arcgis_query, facilities, pd, requests, time):
    _ids = sorted({i for v in facilities["ecology_fsid"].dropna() for i in v.split(";")})
    _fs = arcgis_query(
        "https://services.arcgis.com/6lCKYNJLvwTXqrmp/arcgis/rest/services/ECY/FeatureServer/0",
        {
            "where": f"FS_ID IN ({','.join(_ids)})",
            "outFields": "FS_ID,GIS_CALC_LAT_DECIMAL_NR,GIS_CALC_LONG_DECIMAL_NR",
            "returnGeometry": "false",
        },
        "ecology_facility_sites.json",
    )
    _ecy = {
        str(f["attributes"]["FS_ID"]): (
            f["attributes"]["GIS_CALC_LAT_DECIMAL_NR"],
            f["attributes"]["GIS_CALC_LONG_DECIMAL_NR"],
        )
        for f in _fs
    }
    campuses = facilities.copy()
    campuses["location_source"] = campuses["lat"].notna().map({True: "source", False: None})
    _first = campuses["ecology_fsid"].str.split(";").str[0]
    _use = campuses["lat"].isna() & _first.isin(_ecy)
    campuses.loc[_use, "lat"] = _first[_use].map(lambda i: _ecy[i][0])
    campuses.loc[_use, "lon"] = _first[_use].map(lambda i: _ecy[i][1])
    campuses.loc[_use, "location_source"] = "Ecology facility record"

    _street = campuses["address"].fillna("").str.extract(r"^(\d+ [^,;(]+),")[0]
    for _i in campuses.index[campuses["lat"].isna() & _street.notna()]:
        for _attempt in range(4):
            _r = requests.get(
                "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress",
                params={
                    "address": f"{_street[_i]}, {campuses.at[_i, 'city']}, WA",
                    "benchmark": "Public_AR_Current",
                    "format": "json",
                },
                timeout=60,
            )
            if _r.ok:
                break
            print(f"Census geocoder: HTTP {_r.status_code}, attempt {_attempt + 1} of 4")
            time.sleep(2**_attempt)
        _r.raise_for_status()
        _matches = _r.json()["result"]["addressMatches"]
        if _matches and _matches[0]["matchedAddress"].startswith(_street[_i].upper()):
            campuses.at[_i, "lat"] = _matches[0]["coordinates"]["y"]
            campuses.at[_i, "lon"] = _matches[0]["coordinates"]["x"]
            campuses.at[_i, "location_source"] = "Census geocoder"
    _ok = campuses["lat"].dropna()
    assert _ok.between(45.5, 49.1).all(), "a campus point fell outside Washington"
    pd.crosstab(campuses["location_source"].fillna("not located"), campuses["status"], margins=True)
    return (campuses,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    **What Ecology's facility database holds that our list doesn't.** Every Ecology Facility/Site
    record whose name says "data center" (any program), minus the ones tied to a campus above.
    These are leads, not campuses: a stormwater permit for a building that may never have been
    built, a hazardous-materials report for a server room inside an office.
    """)
    return


@app.cell
def _(arcgis_query, facilities, pd):
    _where = " OR ".join(
        f"UPPER({_f}) LIKE '%{_t}%'"
        for _f in ("FacilityCommonName", "FacilityAlternateName")
        for _t in ("DATA CENTER", "DATACENTER", "DATA CTR", "DATA CENTRE")
    )
    _rows = arcgis_query(
        "https://services.arcgis.com/6lCKYNJLvwTXqrmp/arcgis/rest/services/ECY/FeatureServer/1",
        {
            "where": _where,
            "outFields": "FSID,FacilityCommonName,FacilityStreet1,FacilityCity,EcologyProgram",
            "returnGeometry": "false",
        },
        "ecology_data_center_records.json",
    )
    _known = {i for v in facilities["ecology_fsid"].dropna() for i in v.split(";")}
    ecology_leads = (
        pd.DataFrame([r["attributes"] for r in _rows])
        .assign(FSID=lambda d: d["FSID"].astype(str))
        .groupby(["FSID", "FacilityCommonName", "FacilityStreet1", "FacilityCity"], dropna=False)
        .agg(programs=("EcologyProgram", lambda s: " ".join(sorted(set(s)))))
        .reset_index()
    )
    ecology_leads["tied_to_campus"] = ecology_leads["FSID"].isin(_known)
    print(
        f"{ecology_leads['FSID'].nunique()} Ecology facility records named 'data center'; "
        f"{ecology_leads.loc[ecology_leads['tied_to_campus'], 'FSID'].nunique()} tied to a "
        "campus in our list."
    )
    ecology_leads[~ecology_leads["tied_to_campus"]].drop(columns="tied_to_campus")
    return (ecology_leads,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2. Check against OpenStreetMap

    OpenStreetMap is the one open, independent map of data-center buildings (`telecom=data_center`
    or `building=data_center`). We pull every such feature in the world, with its centroid,
    through the University of Freiburg's public QLever endpoint (about 6,000 rows, a few seconds),
    and keep those inside the Census Bureau's Washington boundary. Our first query asked QLever for
    features intersecting Washington's OSM relation, but its current OSM build answers that with
    zero rows, so we clip the points ourselves. We match each feature to our nearest campus within
    1.5 km. OSM features with no campus nearby are candidates our list missed; campuses with no
    OSM feature are ones the map hasn't drawn.
    """)
    return


@app.cell
def _(cache, campuses, gpd, pd, requests, results):
    _query = """
    PREFIX osmkey: <https://www.openstreetmap.org/wiki/Key:>
    PREFIX geo: <http://www.opengis.net/ont/geosparql#>
    PREFIX geof: <http://www.opengis.net/def/function/geosparql/>
    SELECT ?osm ?name ?operator (geof:centroid(?geom) AS ?centroid) WHERE {
      { ?osm osmkey:telecom "data_center" } UNION { ?osm osmkey:building "data_center" }
      ?osm geo:hasGeometry/geo:asWKT ?geom .
      OPTIONAL { ?osm osmkey:name ?name }
      OPTIONAL { ?osm osmkey:operator ?operator }
    }
    """
    _states = cache / "cb_2023_us_state_500k.zip"
    if not _states.exists():
        _response = requests.get(
            "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_state_500k.zip", timeout=300
        )
        _response.raise_for_status()
        _states.write_bytes(_response.content)
    _washington = gpd.read_file(_states).query("STUSPS == 'WA'").to_crs(4326).geometry.iloc[0]
    _csv = cache / "osm_world_data_centers.csv"
    if not _csv.exists():
        _response = requests.get(
            "https://qlever.dev/api/osm-planet",
            params={"query": _query},
            headers={"Accept": "text/csv"},
            timeout=300,
        )
        # QLever meters query time per client; a shared egress can find the budget spent. That
        # refusal (HTTP 429) skips this check for the run rather than stopping it.
        if _response.status_code == 429:
            print("QLever refused the query (HTTP 429, query budget spent): OSM check skipped.")
        else:
            _response.raise_for_status()
            assert _response.text.startswith("osm,"), _response.text[:300]
            _csv.write_text(_response.text)
    osm_available = _csv.exists()
    _osm = (
        (
            pd.read_csv(_csv)
            if osm_available
            else pd.DataFrame(columns=["osm", "name", "operator", "centroid"])
        )
        .drop_duplicates("osm")
        .rename(columns={"name": "osm_name"})
    )
    _osm = gpd.GeoDataFrame(_osm, geometry=gpd.GeoSeries.from_wkt(_osm["centroid"]), crs=4326)
    print(f"OSM: {len(_osm)} data-center features worldwide.")
    osm = _osm[_osm.within(_washington)].to_crs(32610)
    assert len(osm) > 0 or not osm_available, "QLever answered but no feature is in Washington"
    _campuses = campuses.dropna(subset=["lat", "lon"])
    campus_points = gpd.GeoDataFrame(
        _campuses, geometry=gpd.points_from_xy(_campuses["lon"], _campuses["lat"]), crs=4326
    ).to_crs(32610)
    osm_matched = gpd.sjoin_nearest(
        osm, campus_points[["name", "geometry"]], max_distance=1500, distance_col="m"
    ).drop_duplicates("osm")
    osm_unmatched = osm[~osm["osm"].isin(osm_matched["osm"])]
    campuses_in_osm = set(osm_matched["name"].dropna())
    print(
        f"OSM: {len(osm)} data-center features in Washington; "
        f"{len(osm) - len(osm_unmatched)} within 1.5 km of a listed campus, "
        f"{len(osm_unmatched)} not near any. "
        f"{len(campuses_in_osm)} of {len(campus_points)} located campuses have an OSM feature."
    )
    osm_unmatched[["osm", "osm_name", "operator", "centroid"]].to_csv(
        results / "osm_unmatched.csv", index=False
    )
    osm_unmatched[["osm", "osm_name", "operator", "centroid"]]
    return campus_points, campuses_in_osm, osm, osm_available, osm_unmatched


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3. The count

    The trackers count buildings (Cleanview says so; Data Center Map counts "facilities", often one
    per building or hall). Buildings come and go inside a campus faster than any public record
    follows, so we count campuses and compare like with like where a tracker also counts campuses.

    - **Low bound:** campuses operating today whose status is confirmed and that have a primary
      record (an operator page, a government record or permit, an Ecology air permit or facility
      record) or an OSM feature as a second, independent source. This drops campuses known only
      from press or a tracker, and old or hedged records.
    - **Middle:** every campus our sources say is operating.
    - **High bound:** add campuses under construction and planned.
    """)
    return


@app.cell
def _(campuses_in_osm, facilities, pd, results):
    _primary = (
        facilities["source_kind"].isin(["operator", "government", "permit"])
        | facilities["ecology_air_permit"].notna()
        | facilities["ecology_fsid"].notna()
    )
    _operating = facilities["status"] == "operating"
    _second = facilities["name"].isin(campuses_in_osm)
    count = pd.DataFrame(
        {
            "campuses": [
                int((_operating & facilities["status_confirmed"] & (_primary | _second)).sum()),
                int(_operating.sum()),
                int(facilities["status"].isin(["operating", "construction", "planned"]).sum()),
            ]
        },
        index=[
            "low: operating, confirmed, primary record or OSM",
            "middle: operating",
            "high: operating + construction + planned",
        ],
    )
    count.to_csv(results / "count.csv")
    count
    return (count,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 4. Water rights held by data-center operators

    Ecology publishes its Water Rights Tracking System as an open ArcGIS service
    (`WAECY_Geoservices/WR`): one row per right and phase, with the holder's name, purpose codes,
    status and quantities, and a separate layer of place-of-use polygons. We search holder names for
    every operator in our list plus the LLC names their rights are filed under, and keep
    organisation matches only (the table also holds private individuals' names, which we never
    print). Purpose codes: CI commercial and industrial, MU municipal, IR irrigation, HE heat
    exchange (USGS SIR 2006-5205 Table 1), CO commercial.
    """)
    return


@app.cell
def _(arcgis_query, pd):
    wr_service = (
        "https://services.arcgis.com/6lCKYNJLvwTXqrmp/arcgis/rest/services/WR/FeatureServer"
    )
    # Holder-name patterns: the operators in facilities.csv and the LLCs they file under.
    holder_patterns = {
        "Microsoft": r"^microsoft",
        "H5 Data Centers": r"^h ?5 data centers",
        "Hyscale (former Yahoo campus, now H5)": r"^hyscale data centers",
        "Sabey": r"^sabey",
        "Yahoo / Oath": r"^(?:yahoo|oath) holdings",
        "Intuit": r"^intuit",
        "Vantage": r"^vantage data centers",
        "TierPoint": r"^tierpoint",
        "CyrusOne": r"^cyrusone",
        "NTT": r"^ntt",
        "Digital Realty / Equinix / QTS": r"^(?:digital realty|equinix|qts)",
        "Dell": r"^dell (?:inc|marketing|products|computer)",
        "Bitdeer / Keel / crypto": (
            r"^(?:bitdeer|keel (?:moses|infrastructure)|.*\b(?:bitcoin|crypto|blockchain)\b)"
        ),
        "Generic data center": r"data ?cent(?:er|re)s?\b",
    }
    _terms = [
        "MICROSOFT", "H 5", "H5 ", "HYSCALE", "SABEY", "YAHOO", "OATH", "INTUIT", "VANTAGE",
        "TIERPOINT", "CYRUSONE", "NTT", "DIGITAL REALTY", "EQUINIX", "QTS", "DELL", "BITDEER",
        "KEEL", "BITCOIN", "CRYPTO", "BLOCKCHAIN", "DATA CENTER", "DATACENTER", "DATA CENTRE",
    ]  # fmt: skip
    _fields = [
        "WR_Doc_ID", "PersonLastOrOrganizationNM", "WaRecPrimaryNumber", "PriorityDate",
        "WaRecProcessStatusTypeCode", "WaRecPhaseTypeCode", "WaRecPhaseStageTypeCode",
        "PurposeOfUseTypeCodes", "InstantaneousQuantity", "InstantaneousUnitCode",
        "AnnualVolumeQuantity", "EcologyRegionCode",
    ]  # fmt: skip
    _rows = arcgis_query(
        f"{wr_service}/10",
        {
            "where": " OR ".join(f"UPPER(PersonLastOrOrganizationNM) LIKE '%{t}%'" for t in _terms),
            "outFields": ",".join(_fields),
            "orderByFields": "OBJECTID",
        },
        "wrts_operator_search.json",
    )
    _wr = pd.DataFrame([r["attributes"] for r in _rows])
    _holder = _wr["PersonLastOrOrganizationNM"].str.strip().str.lower()
    _wr["operator"] = None
    for _op, _pattern in holder_patterns.items():
        _wr.loc[_wr["operator"].isna() & _holder.str.contains(_pattern, regex=True), "operator"] = (
            _op
        )
    operator_rights = (
        _wr.dropna(subset=["operator"])
        .assign(
            holder=lambda d: d["PersonLastOrOrganizationNM"].str.split(r" - Attn| \(|/").str[0],
            priority=lambda d: pd.to_datetime(d["PriorityDate"], unit="ms").dt.date,
            purpose=lambda d: d["PurposeOfUseTypeCodes"].fillna("").str.split().str.join(" "),
        )
        .rename(
            columns={
                "WaRecPrimaryNumber": "record",
                "WaRecProcessStatusTypeCode": "status",
                "WaRecPhaseTypeCode": "phase",
                "WaRecPhaseStageTypeCode": "stage",
                "InstantaneousQuantity": "rate",
                "InstantaneousUnitCode": "unit",
                "AnnualVolumeQuantity": "acre_feet_per_year",
            }
        )[
            [
                "WR_Doc_ID",
                "operator",
                "holder",
                "record",
                "priority",
                "status",
                "phase",
                "stage",
                "purpose",
                "rate",
                "unit",
                "acre_feet_per_year",
            ]
        ]  # fmt: skip
        .sort_values(["status", "operator", "record"])
        .reset_index(drop=True)
    )
    print(
        f"{len(_rows)} tracking-system rows matched a search term; "
        f"{len(operator_rights)} are held by a data-center operator, "
        f"{(operator_rights['status'] == 'Active').sum()} of them active."
    )
    operator_rights
    return operator_rights, wr_service


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    **Does it reproduce Ecology's three?** The report's Table 1 lists G3-QB1219(G) and G3-QB1313(D)
    (Hyscale Data Centers Quincy, 55 acre-feet each) and G3-QB0044(B) (H5 Data Centers Quincy,
    227.5 acre-feet). We check those three come back from the open layer with the same quantities,
    then look at what else is there.
    """)
    return


@app.cell
def _(operator_rights, results):
    _ecology = {"G3-QB1219(G)": 55.0, "G3-QB1313(D)": 55.0, "G3-QB0044(B)": 227.5}
    _active = operator_rights[operator_rights["status"] == "Active"]
    _found = _active.set_index("record")["acre_feet_per_year"].to_dict()
    reproduced = {r: _found.get(r) == af for r, af in _ecology.items()}
    print("Ecology's three reproduced:", reproduced)
    extra_active = _active[~_active["record"].isin(_ecology)]
    operator_rights.to_csv(results / "operator_water_rights.csv", index=False)
    extra_active
    return extra_active, reproduced


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    The active records Ecology's table leaves out are of three kinds:

    - **Heat-exchange rights** (Sabey's G3-30623 in Quincy, TierPoint's G3-30604C in Liberty
      Lake): water pumped through a heat exchanger and returned, recorded as 0 acre-feet consumed.
      Sabey's is permitted at 16,000 gallons a minute.
    - **A pending application:** Vantage's G3-QB1724 for 300 acre-feet a year of commercial and
      industrial use in Quincy, accepted in 2017 and not yet decided.
    - **A temporary donation to the state's trust water program:** Microsoft's CG4-31064@1, an
      irrigation right in Ecology's Central region held by Microsoft and temporarily donated to
      the trust program (change dated 2025). It doesn't serve a data center.

    The inactive rows show how the operators' own rights went away. Microsoft, Yahoo and Intuit
    each held Quincy Basin permits for commercial and industrial use and each changed them to
    irrigation (`ChangeROE` phases, 2014 to 2018). Yahoo's 2007 application for 1,053 acre-feet was
    withdrawn and Vantage's 2012 application was rejected. The tracking system doesn't say where
    the water went after the change.

    Next we locate every active operator right by its place-of-use polygon, so it can be tied to a
    campus.
    """)
    return


@app.cell
def _(arcgis_query, campus_points, gpd, operator_rights, wr_service):
    _ids = operator_rights.loc[operator_rights["status"] == "Active", "WR_Doc_ID"].tolist()
    _pou = arcgis_query(
        f"{wr_service}/6",
        {
            "where": f"WR_DOC_ID IN ({','.join(map(str, _ids))})",
            "outFields": "WR_DOC_ID,WR_Doc_NR",
            "outSR": 4326,
        },
        "wr_places_of_use.json",
    )
    places_of_use = gpd.GeoDataFrame.from_features(
        [
            {"type": "Feature", "properties": f["attributes"], "geometry": None}
            | {"geometry": {"type": "Polygon", "coordinates": f["geometry"]["rings"]}}
            for f in _pou
        ],
        crs=4326,
    ).to_crs(32610)
    rights_at_campus = gpd.sjoin_nearest(
        places_of_use, campus_points[["name", "geometry"]], max_distance=1000, distance_col="m"
    ).merge(operator_rights, left_on="WR_DOC_ID", right_on="WR_Doc_ID")[
        ["record", "holder", "phase", "stage", "purpose", "acre_feet_per_year", "name", "m"]
    ]
    rights_at_campus
    return (rights_at_campus,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 5. Who supplies each campus's water

    A campus without its own right takes water from someone. The Department of Health publishes the
    service area of every public water system (`WADOHAdmin/Drinking_Water_Service_Areas`). We take
    the Group A systems whose current service area contains the campus. We also give the distance to
    the nearest 115 kV+ substation in our verified substation layer as a check on the campus
    location: a campus point far from any transmission substation is likely misplaced.
    """)
    return


@app.cell
def _(arcgis_query, campus_points, gpd, here, pd):
    _sa = arcgis_query(
        "https://services8.arcgis.com/rGGrs6HCnw87OFOT/arcgis/rest/services/"
        "Drinking_Water_Service_Areas/FeatureServer/0",
        {
            "where": "WS_Grp = 'A' AND ServiceAreaType = 'Current'",
            "outFields": "WS_ID,WS_Name,Ownership,WS_Type",
            "outSR": 4326,
            "geometryPrecision": 5,
        },
        "doh_service_areas.json",
    )
    service_areas = gpd.GeoDataFrame.from_features(
        [
            {
                "type": "Feature",
                "properties": f["attributes"],
                "geometry": {"type": "Polygon", "coordinates": f["geometry"]["rings"]},
            }
            for f in _sa
            if f.get("geometry")
        ],
        crs=4326,
    ).to_crs(32610)
    service_areas["geometry"] = service_areas.buffer(0)
    _water = (
        gpd.sjoin(campus_points[["name", "geometry"]], service_areas, predicate="within")
        .sort_values("Shape_Area" if "Shape_Area" in service_areas else "WS_ID")
        .groupby("name")
        .agg(water_system=("WS_Name", " / ".join), system_owner=("Ownership", " / ".join))
    )

    _subs = pd.read_csv(here.parent / "us-substations-verified/dataset/us_substations.csv")
    _subs = _subs[(_subs["state"] == "WA") & (_subs["max_kv"] >= 115)]
    _subs = gpd.GeoDataFrame(
        _subs, geometry=gpd.points_from_xy(_subs["lon"], _subs["lat"]), crs=4326
    ).to_crs(32610)
    _near = gpd.sjoin_nearest(
        campus_points[["name", "geometry"]], _subs[["max_kv", "geometry"]], distance_col="m"
    ).drop_duplicates("name")
    suppliers = (
        _near.set_index("name")[["max_kv", "m"]]
        .rename(columns={"max_kv": "nearest_sub_kv", "m": "nearest_sub_m"})
        .join(_water)
        .round({"nearest_sub_m": 0})
    )
    print(
        f"{len(service_areas)} Group A service areas; "
        f"{suppliers['water_system'].notna().sum()} of {len(campus_points)} located campuses fall "
        "inside one."
    )
    return (suppliers,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    **Classifying each campus's water.** In order:

    1. **Own consumptive right:** an active operator permit or certificate (purpose other than heat
       exchange) whose place of use is within 1 km of the campus. A pending application is shown
       but doesn't count.
    2. **Own heat-exchange right only:** the operator's only right at the campus is non-consumptive.
    3. **Municipal or district supplier:** the campus sits inside a public water system's service
       area, or a source names the supplier. A campus can have its own right and a supplier both.
    4. **Unresolved:** neither. These may use an exempt well, a private system we can't see, or sit
       at a location we've got wrong.
    """)
    return


@app.cell
def _(campuses, pd, results, rights_at_campus, suppliers):
    _pending = rights_at_campus["phase"].isin(["NewApp", "ChangeApplication"])
    _own = (
        rights_at_campus[~_pending]
        .groupby("name")
        .agg(
            own_rights=("record", " / ".join),
            own_purposes=("purpose", " / ".join),
            own_acre_feet=("acre_feet_per_year", "sum"),
        )
        .join(
            rights_at_campus[_pending]
            .groupby("name")
            .agg(pending_applications=("record", " / ".join)),
            how="outer",
        )
    )
    table = campuses.set_index("name").join(suppliers).join(_own).reset_index()
    _consumptive = table["own_purposes"].fillna("").str.contains(r"\b(?:CI|MU|CO|IR|DG)\b")
    _he_only = table["own_rights"].notna() & ~_consumptive
    _stated = table["water_supplier_if_stated"].notna()
    table["water_class"] = "unresolved"
    table.loc[_stated | table["water_system"].notna(), "water_class"] = (
        "municipal or district supplier"
    )
    table.loc[_he_only, "water_class"] = "own heat-exchange right only"
    table.loc[_consumptive, "water_class"] = "own consumptive right"
    table.loc[table["lat"].isna() & ~_stated, "water_class"] = "unresolved (not located)"
    table.to_csv(results / "wa_data_centers.csv", index=False)
    water_summary = pd.crosstab(table["water_class"], table["status"], margins=True)
    water_summary.to_csv(results / "water_summary.csv")
    water_summary
    return table, water_summary


@app.cell
def _(table):
    table.groupby(["water_class", "water_system"], dropna=False).size().rename(
        "campuses"
    ).to_frame()
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 6. Our list against the trackers the state used

    The tracker figures below are what each site's public Washington page said on 2026-12-16
    (Data Center Map's market counts via a cached copy of its page, which rate-limited us;
    Cleanview's and Baxtel's fetched directly). None publishes its full list for free, so we can
    compare totals and markets, not facility by facility.
    """)
    return


@app.cell
def _(pd, results, table):
    trackers = pd.DataFrame(
        [
            ("Data Center Map", "facilities", 125, "121 in Ecology's report; 58 operators"),
            ("Cleanview", "buildings", 82, "33 campuses: 24 operating, 3 construction, 6 planned"),
            ("Baxtel", "data centers", 150, "59 providers; 60 unnamed"),
        ],
        columns=["tracker", "unit", "count", "note"],
    )
    _market_of_city = {
        "Quincy": "Quincy", "Moses Lake": "Moses Lake", "East Wenatchee": "Wenatchee",
        "Wenatchee": "Wenatchee", "Malaga": "Wenatchee", "Spokane": "Spokane",
        "Spokane Valley": "Spokane", "Walla Walla": "Walla Walla", "Wallula": "Walla Walla",
        "Tacoma": "Tacoma", "Prosser": "Prosser", "Yakima": "Yakima", "Bellingham": "Bellingham",
        "Pasco": "Pasco", "Ellensburg": "Ellensburg", "Bellevue": "Bellevue", "Everett": "Everett",
        "Cashmere": "Wenatchee", "Entiat": "Wenatchee", "Liberty Lake": "Spokane",
        "Cle Elum": "Ellensburg", "Olympia": "Olympia (not a Data Center Map market)",
        "Seattle": "Seattle", "Tukwila": "Seattle", "Kent": "Seattle", "Redmond": "Seattle",
        "Lynnwood": "Seattle", "Bothell": "Seattle", "Puyallup": "Seattle",
        "Wallula (Attalia UGA)": "Walla Walla", "Richland": "Prosser", "West Richland": "Prosser",
        "Kennewick": "Pasco",
    }  # fmt: skip
    _dcm = {
        "Seattle": 41, "Quincy": 32, "Wenatchee": 15, "Spokane": 8, "Walla Walla": 7, "Tacoma": 6,
        "Prosser": 5, "Moses Lake": 2, "Yakima": 2, "Bellingham": 2, "Pasco": 2, "Ellensburg": 1,
        "Bellevue": 1, "Everett": 1,
    }  # fmt: skip
    _ours = table[table["status"] != "closed"].assign(
        market=lambda d: (
            d["city"]
            .map(_market_of_city)
            .fillna("not a Data Center Map market")
            .where(d["city"].notna(), "place not stated")
        )
    )
    campus_vs_cleanview = (
        pd.DataFrame(
            {
                "Cleanview campuses": {"operating": 24, "construction": 3, "planned": 6},
                "our campuses": table["status"].value_counts().to_dict(),
            }
        )
        .fillna(0)
        .astype(int)
    )
    campus_vs_cleanview.to_csv(results / "campuses_vs_cleanview.csv")
    markets = (
        pd.DataFrame({"Data Center Map facilities": pd.Series(_dcm)})
        .join(_ours.groupby("market").size().rename("our campuses, any status"), how="outer")
        .join(
            _ours[_ours["status"] == "operating"].groupby("market").size().rename("operating"),
            how="outer",
        )
        .fillna(0)
        .astype(int)
        .sort_values("Data Center Map facilities", ascending=False)
    )
    markets.to_csv(results / "tracker_markets.csv")
    trackers
    return campus_vs_cleanview, markets, trackers


@app.cell
def _(campus_vs_cleanview):
    campus_vs_cleanview
    return


@app.cell
def _(markets):
    markets
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Cleanview is the one tracker that also counts campuses (33). Data Center Map counts facilities
    by market, planned ones included, so we compare its count with our campuses of any status
    (closed left out). We map each of our cities to its market: Tukwila, Kent, Lynnwood, Bothell
    and Puyallup to Seattle; Cle Elum to Ellensburg; Richland and West Richland to Prosser, where
    Data Center Map files the planned Atlas Agro campus; Kennewick to Pasco; and the Attalia site to
    Walla Walla. Cities with no row in its table (the Klickitat County sites, for example) show as
    "not a Data Center Map market".

    **The six markets where #337 found nothing.** We read Data Center Map's listing names from
    search-engine copies of its pages, because the site refused our requests (HTTP 429, then 403).
    Then we looked for a record of each one:

    - **Walla Walla (7):** the listings we could read are the planned Amazon Attalia campus and
      its buildings A to C, which we already list from the county's notice of application, and small
      colocation listings (Vivio's two sites, PocketiNet, Fusion Connect and an archived
      KnownHost). That is more names than the count, so some listings aren't counted. For the small
      ones we found nothing beyond directories: no operator page that describes a
      data center, no PeeringDB entry and no Ecology record.
    - **Prosser (5):** every listing we could read is the planned Atlas Agro campus at 2100 Horn
      Rapids Road in Richland (a campus listing and DC1 to DC5), which we already list. Nothing
      is in Prosser itself.
    - **Pasco (2):** Franklin PUD's colocation room in its Pasco office (from the PUD's own page)
      and Ziply Fiber's Kennewick central office (from Ziply's PeeringDB entry). Both are new rows.
    - **Yakima (2):** Ziply Fiber's Yakima site (from PeeringDB) is a new row. DirecTV's Moxee
      site is a satellite uplink, and we could read no page about it.
    - **Bellingham (2):** Lunavi's suite at 851 Coho Way and CSS Communications' colocation room
      at 1911 C Street. Both are new rows from operator pages.
    - **Everett (1):** Ziply Fiber's Everett central office (from PeeringDB) is a new row. In May
      2026 the Everett Herald wrote that data centers "built to power artificial intelligence,
      aren't in Snohomish County yet", in a story on Snohomish PUD planning for large loads.

    So none of these markets has an operating campus in the sense of Quincy or Tukwila. The gap is
    two planned campuses we already had, plus six rooms or suites run by carriers and ISPs. We add
    the six to the list, but only Franklin PUD's counts toward the low bound: for the others, the
    operator's page or PeeringDB entry doesn't confirm the current status.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 7. A second record for Puget Sound campuses

    Outside King, Pierce, Snohomish and Kitsap counties, Ecology permits data-center generators,
    and those permits are a primary record (section 1). Inside those four counties the Puget
    Sound Clean Air Agency (PSCAA) has that job, so we looked for its records. It publishes none
    for data centers:

    - **Its rules exempt them.** Regulation I §6.03(c)(3)(C) exempts from a Notice of
      Construction "portable or standby units operated <500 hours per year" (unless the site has
      a power contract that lets the utility curtail it). §5.03(a)(1) leaves the federal
      emergency-engine standards (40 CFR 60 Subparts IIII and JJJJ) out of the triggers for
      registration. A data center's backup generators alone need neither an order of approval
      nor a registration
      ([Regulation I](https://pscleanair.gov/DocumentCenter/View/6607)).
    - **Its published records have none.** On 2026-12-17 we listed PSCAA's online Document Center
      (1,901 documents), downloaded those in its permit folders, and searched the text of 679 of
      them for "data center", "server farm" and "colocation". We also searched its lists of new
      construction projects, permits open for comment and Title V permits. The only hits were a
      citation of the "National Climate Data Center" (NOAA) and a copy of an Ecology document
      about an East Wenatchee campus. This sweep was done by hand outside the notebook. PSCAA
      keeps no public registration list ("We do not issue registration certificates").
    - **The federal copy has none.** EPA's ICIS-Air holds the facilities that state and local
      air agencies report. We check it below for any Washington facility that is a data center
      by name or by industry code (NAICS 518210, data processing and hosting).

    Our way into PSCAA's records would be a public records request for orders of approval and
    registrations at our Puget Sound addresses. We didn't make one.
    """)
    return


@app.cell
def _(cache, pd, requests):
    import zipfile as _zipfile

    _zip = cache / "ICIS-AIR_downloads.zip"
    if not _zip.exists():
        with requests.get(
            "https://echo.epa.gov/files/echodownloads/ICIS-AIR_downloads.zip",
            stream=True,
            timeout=600,
        ) as _response:
            _response.raise_for_status()
            with _zip.open("wb") as _out:
                for _chunk in _response.iter_content(1 << 20):
                    _out.write(_chunk)
    with _zipfile.ZipFile(_zip) as _z, _z.open("ICIS-AIR_FACILITIES.csv") as _f:
        _icis = pd.read_csv(_f, dtype=str, encoding="latin-1").fillna("")
    _wa = _icis[_icis["STATE"] == "WA"]
    _is_dc = _wa["NAICS_CODES"].str.contains("518210") | _wa["FACILITY_NAME"].str.contains(
        "DATA CENTER|DATACENTER|COLOCATION|SERVER FARM"
    )
    _in_pscaa = _wa["LOCAL_CONTROL_REGION_NAME"] == "Puget Sound Clean Air Agency"
    icis_pscaa = (int(_in_pscaa.sum()), int((_in_pscaa & _is_dc).sum()))
    print(
        f"ICIS-Air: {len(_wa)} Washington facilities, {int(_is_dc.sum())} of them data centers; "
        f"{icis_pscaa[0]} under PSCAA, {icis_pscaa[1]} of them data centers."
    )
    _wa[_is_dc][
        ["FACILITY_NAME", "STREET_ADDRESS", "CITY", "NAICS_CODES", "LOCAL_CONTROL_REGION_NAME"]
    ]
    return (icis_pscaa,)


@app.cell
def _(
    count,
    extra_active,
    icis_pscaa,
    mo,
    osm,
    osm_available,
    osm_unmatched,
    reproduced,
    results,
    started,
    table,
    time,
):
    _op = table[table["status"] == "operating"]
    _classes = "; ".join(f"{k}: {v}" for k, v in _op["water_class"].value_counts().items())
    _osm = (
        f"{len(osm)} features; {len(osm_unmatched)} not near any listed campus."
        if osm_available
        else "skipped this run (QLever refused the query)."
    )
    summary = f"""## Result

    - **Count:** {count.loc["low: operating, confirmed, primary record or OSM", "campuses"]} to
      {count.loc["middle: operating", "campuses"]} operating campuses, and
      {count.loc["high: operating + construction + planned", "campuses"]} with construction and
      planned ones.
    - **Ecology's three rights reproduce from the open layer:** {all(reproduced.values())}.
      {len(extra_active)} more active operator records: {"; ".join(extra_active["record"])}.
    - **Water for the {len(_op)} operating campuses:** {_classes}.
    - **OpenStreetMap:** {_osm}
    - **Puget Sound air records:** ICIS-Air lists {icis_pscaa[0]} facilities under PSCAA,
      {icis_pscaa[1]} of them data centers.

    Run time {time.time() - started:.0f} s. Full table: `results/wa_data_centers.csv`.
    """.replace("\n    ", "\n")
    (results / "summary.md").write_text(summary)
    print(summary)
    mo.md(summary)
    return


if __name__ == "__main__":
    app.run()
