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
    227.5 acre-feet a year. The two municipal suppliers it asked for data, the City of Quincy and the
    East Wenatchee Water District, did not answer.

    We test whether public records close that gap. Steps:

    1. Build a named list of Washington data-center campuses, each with a source record.
    2. Check it against OpenStreetMap, an independent open map.
    3. Count campuses, with a low and a high bound.
    4. Search Ecology's open Water Rights Tracking System for rights held by data-center operators.
    5. Place each campus inside (or outside) a Department of Health public water system's service
       area and an electric utility's territory, so each one has a named water and power supplier.
    6. Compare our count with the trackers the state used.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1. The named list

    `facilities.csv` is our research product: one row per campus (a campus with several buildings is
    one row), each with the public record that names it, such as an operator page, a county or city
    permit, a PUD filing, a port page or a news report quoting one of those. We built it by hand from
    those sources in December 2026. A row's `status` is what its source says: operating,
    construction, planned or closed. `lat`/`lon` are filled only where an address or the source places
    the campus.
    """)
    return


@app.cell
def _(here, pd):
    facilities = pd.read_csv(here / "facilities.csv")
    assert facilities["name"].is_unique, "one row per campus"
    assert facilities["source_url"].str.startswith("http").all(), "every campus needs a source"
    assert set(facilities["status"]) <= {"operating", "construction", "planned", "closed"}
    located = facilities.dropna(subset=["lat", "lon"])
    assert located["lat"].between(45.5, 49.1).all() and located["lon"].between(-124.9, -116.9).all()
    print(f"{len(facilities)} campuses, {len(located)} with coordinates")
    pd.crosstab(facilities["county"], facilities["status"], margins=True)
    return (facilities,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2. Check against OpenStreetMap

    OpenStreetMap is the one open, independent map of data-center buildings (`telecom=data_center`
    or `building=data_center`). We pull every such feature in Washington (OSM relation 165479)
    through the University of Freiburg's public QLever endpoint and match each to our nearest
    campus within 1.5 km. OSM features with no campus nearby are candidates our list missed;
    campuses with no OSM feature are ones the map hasn't drawn.
    """)
    return


@app.cell
def _(cache, facilities, gpd, pd, requests):
    _query = """
    PREFIX osmkey: <https://www.openstreetmap.org/wiki/Key:>
    PREFIX geo: <http://www.opengis.net/ont/geosparql#>
    PREFIX geof: <http://www.opengis.net/def/function/geosparql/>
    PREFIX ogc: <http://www.opengis.net/rdf#>
    PREFIX osmrel: <https://www.openstreetmap.org/relation/>
    SELECT ?osm ?name ?operator (geof:centroid(?geom) AS ?centroid) WHERE {
      { ?osm osmkey:telecom "data_center" } UNION { ?osm osmkey:building "data_center" }
      ?osm ogc:sfIntersects osmrel:165479 .
      ?osm geo:hasGeometry/geo:asWKT ?geom .
      OPTIONAL { ?osm osmkey:name ?name }
      OPTIONAL { ?osm osmkey:operator ?operator }
    }
    """
    _csv = cache / "osm_wa_data_centers.csv"
    if not _csv.exists():
        _response = requests.get(
            "https://qlever.dev/api/osm-planet",
            params={"query": _query},
            headers={"Accept": "text/csv"},
            timeout=300,
        )
        _response.raise_for_status()
        assert _response.text.startswith("osm,"), _response.text[:300]
        _csv.write_text(_response.text)
    _osm = pd.read_csv(_csv).drop_duplicates("osm").rename(columns={"name": "osm_name"})
    osm = gpd.GeoDataFrame(
        _osm, geometry=gpd.GeoSeries.from_wkt(_osm["centroid"]), crs=4326
    ).to_crs(32610)
    _campuses = facilities.dropna(subset=["lat", "lon"])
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
    osm_unmatched[["osm", "osm_name", "operator", "centroid"]]
    return campus_points, campuses_in_osm, osm, osm_unmatched


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3. The count

    The trackers count buildings (Cleanview says so; Data Center Map counts "facilities", often one
    per building or hall). Buildings come and go inside a campus faster than any public record
    follows, so we count campuses and compare like with like where a tracker also counts campuses.

    - **Low bound:** campuses operating today with a primary record (operator, government, utility or
      port page, or a permit) or an OSM feature as a second, independent source.
    - **Middle:** every campus our sources say is operating.
    - **High bound:** add campuses under construction and planned.
    """)
    return


@app.cell
def _(campuses_in_osm, facilities, pd, results):
    _primary = facilities["source_kind"].isin(["operator", "government", "utility", "port", "permit"])
    _operating = facilities["status"] == "operating"
    _second = facilities["name"].isin(campuses_in_osm)
    count = pd.DataFrame(
        {
            "campuses": [
                int((_operating & (_primary | _second)).sum()),
                int(_operating.sum()),
                int(facilities["status"].isin(["operating", "construction", "planned"]).sum()),
            ]
        },
        index=[
            "low: operating, primary record or OSM",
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
    wr_service = "https://services.arcgis.com/6lCKYNJLvwTXqrmp/arcgis/rest/services/WR/FeatureServer"
    # Holder-name patterns: the operators in facilities.csv and the LLCs they file under.
    holder_patterns = {
        "Microsoft": r"^microsoft",
        "H5 Data Centers": r"^h ?5 data centers",
        "Hyscale (Sabey/Yahoo former campus)": r"^hyscale data centers",
        "Sabey": r"^sabey",
        "Yahoo / Oath": r"^(?:yahoo|oath) holdings",
        "Intuit": r"^intuit",
        "Vantage": r"^vantage data centers",
        "TierPoint": r"^tierpoint",
        "CyrusOne": r"^cyrusone",
        "NTT": r"^ntt",
        "Digital Realty / Equinix / QTS": r"^(?:digital realty|equinix|qts)",
        "Dell": r"^dell (?:inc|marketing|products|computer)",
        "Bitdeer / Keel / crypto": r"^(?:bitdeer|keel (?:moses|infrastructure)|.*\b(?:bitcoin|crypto|blockchain)\b)",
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
        _wr.loc[_wr["operator"].isna() & _holder.str.contains(_pattern, regex=True), "operator"] = _op
    operator_rights = (
        _wr.dropna(subset=["operator"])
        .assign(
            holder=lambda d: d["PersonLastOrOrganizationNM"].str.split(r" - Attn| \(").str[0],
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
            ["WR_Doc_ID", "operator", "holder", "record", "priority", "status", "phase", "stage",
             "purpose", "rate", "unit", "acre_feet_per_year"]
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
    Rights that are active but not in Ecology's table are either heat-exchange rights (water pumped
    through a heat exchanger and returned, so 0 acre-feet consumed) or pending applications. The
    inactive rows tell a different story: Microsoft, Yahoo and Intuit each held Quincy Basin permits
    for commercial and industrial use, and each changed them to irrigation (`ChangeROE` phases, 2014
    to 2018). The water moved off the data centers' own books; it didn't stop being used nearby.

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
        ["record", "holder", "purpose", "acre_feet_per_year", "name", "m"]
    ]
    rights_at_campus
    return (rights_at_campus,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 5. Who supplies each campus: water and power

    A campus without its own right takes water from someone. The Department of Health publishes the
    service area of every public water system (`WADOHAdmin/Drinking_Water_Service_Areas`). We take
    the Group A system whose current service area contains the campus. For power, HIFLD Next's
    Electric Retail Service Territories names the utility. We also give the distance to the nearest
    115 kV+ substation in our verified substation layer as a check on the campus location.
    """)
    return


@app.cell
def _(arcgis_query, cache, campus_points, gpd, here, pd, requests):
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

    _rst = cache / "electric-retail-service-territories.parquet"
    if not _rst.exists():
        _r = requests.get(
            "https://hifld.publicenvirodata.org/storage/hifld/electric-retail-service-territories/"
            "electric-retail-service-territories/v1.0.0/geoparquet/"
            "electric-retail-service-territories.parquet",
            timeout=600,
        )
        _r.raise_for_status()
        _rst.write_bytes(_r.content)
    _territories = gpd.read_parquet(_rst, columns=["NAME", "STATE", "geometry"])
    _territories = _territories[_territories["STATE"] == "WA"].to_crs(32610)
    _power = (
        gpd.sjoin(campus_points[["name", "geometry"]], _territories, predicate="within")
        .groupby("name")
        .agg(electric_utility=("NAME", " / ".join))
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
        .join(_power)
        .round({"nearest_sub_m": 0})
    )
    print(
        f"{len(service_areas)} Group A service areas; "
        f"{suppliers['water_system'].notna().sum()} of {len(campus_points)} located campuses fall "
        f"inside one; {suppliers['electric_utility'].notna().sum()} inside a utility territory."
    )
    return (suppliers,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    **Classifying each campus's water.** In order:

    1. **Own consumptive right:** an active operator right (purpose other than heat exchange) whose
       place of use is within 1 km of the campus.
    2. **Own heat-exchange right only:** the operator's only right at the campus is non-consumptive.
    3. **Municipal or district supplier:** the campus sits inside a public water system's service
       area, or a source names the supplier. A campus can have its own right and a supplier both.
    4. **Unresolved:** neither. These may use an exempt well, a private system we can't see, or sit
       at a location we've got wrong.
    """)
    return


@app.cell
def _(facilities, pd, results, rights_at_campus, suppliers):
    _own = rights_at_campus.groupby("name").agg(
        own_rights=("record", " / ".join),
        own_purposes=("purpose", " / ".join),
        own_acre_feet=("acre_feet_per_year", "sum"),
    )
    table = facilities.set_index("name").join(suppliers).join(_own).reset_index()
    _consumptive = table["own_purposes"].fillna("").str.contains(r"\b(?:CI|MU|CO|IR|DG)\b")
    _he_only = table["own_rights"].notna() & ~_consumptive
    _stated = table["water_supplier_if_stated"].notna()
    table["water_class"] = "unresolved"
    table.loc[_stated | table["water_system"].notna(), "water_class"] = "municipal or district supplier"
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
    table.groupby(["water_class", "water_system"], dropna=False).size().rename("campuses").to_frame()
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
    }  # fmt: skip
    _dcm = {
        "Seattle": 41, "Quincy": 32, "Wenatchee": 15, "Spokane": 8, "Walla Walla": 7, "Tacoma": 6,
        "Prosser": 5, "Moses Lake": 2, "Yakima": 2, "Bellingham": 2, "Pasco": 2, "Ellensburg": 1,
        "Bellevue": 1, "Everett": 1,
    }  # fmt: skip
    _ours = table[table["status"] == "operating"].assign(
        market=lambda d: d["city"].map(_market_of_city).fillna("Seattle")
    )
    markets = (
        pd.DataFrame({"Data Center Map facilities": pd.Series(_dcm)})
        .join(_ours.groupby("market").size().rename("our operating campuses"), how="outer")
        .fillna(0)
        .astype(int)
        .sort_values("Data Center Map facilities", ascending=False)
    )
    markets.to_csv(results / "tracker_markets.csv")
    trackers
    return markets, trackers


@app.cell
def _(markets):
    markets
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    `Seattle` here is Data Center Map's metro: everything in King, Snohomish and Pierce counties
    other than the named cities.
    """)
    return


@app.cell
def _(count, extra_active, mo, osm, osm_unmatched, reproduced, started, table, time, water_summary):
    _op = table[table["status"] == "operating"]
    _classes = _op["water_class"].value_counts()
    mo.md(
        f"""
    ## Result

    - **Count:** {count.loc["low: operating, primary record or OSM", "campuses"]} to
      {count.loc["middle: operating", "campuses"]} operating campuses, and
      {count.loc["high: operating + construction + planned", "campuses"]} with construction and
      planned ones. The trackers' 82 to 150 are buildings and halls, not campuses.
    - **Ecology's three rights reproduce** from the open layer: {all(reproduced.values())}.
      Beyond them, {len(extra_active)} more active operator records (heat exchange or pending).
    - **Water for the {len(_op)} operating campuses:** {_classes.to_dict()}.
    - **OpenStreetMap:** {len(osm)} features; {len(osm_unmatched)} not near any listed campus.

    Full table: `results/wa_data_centers.csv`. Water summary: `results/water_summary.csv`.
    Run time {time.time() - started:.0f} s.
    """
    )
    return


if __name__ == "__main__":
    app.run()
