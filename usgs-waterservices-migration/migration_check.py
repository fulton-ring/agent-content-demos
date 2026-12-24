import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell
def _(mo):
    mo.md(r"""
    # What breaks when USGS WaterServices shuts down on February 22, 2027?

    USGS is turning off `waterservices.usgs.gov`, the API most scripts, dashboards and agents use to pull
    river gage and groundwater data, along with the last NWISWeb pages (peaks, ratings, the mapper).
    The replacement is the Water Data API at `api.waterdata.usgs.gov`.

    **The question:** for each legacy call people make, does the new API return the same values,
    what changes, and is anything left with no replacement? We run each legacy call and the
    replacement USGS's migration guide names, side by side, for the same sites and dates, and
    time both.

    Sources for the mapping: USGS's
    [migration guide](https://api.waterdata.usgs.gov/docs/ogcapi/migration/), the
    [degradation schedule](https://waterdata.usgs.gov/blog/wdfn-waterservices-degradation/) and the
    [Campaign 3 decommission post](https://waterdata.usgs.gov/blog/nwisweb-decommission-campaign3).
    """)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## The dates, from USGS itself

    The card had these from a secondary source (CEWaterHub). USGS's own blog post
    ("Intentional degradations to WaterServices ahead of final decommissioning", posted
    2026-09-18, updated 2026-10-27) gives the same dates:

    | Date | What happens to `waterservices.usgs.gov` |
    |---|---|
    | 2026-11-16 | 2 second delay added to every request |
    | 2027-01-11 | delay raised to 10 seconds |
    | 2027-01-25 | delay raised to 30 seconds |
    | 2027-01-27 | every request redirected to the blog post for about 24 hours |
    | 2027-02-01 | delay raised to 60 seconds |
    | 2027-02-15 to 02-17 | every request redirected for about 48 hours |
    | 2027-02-22 | permanently redirected; WaterServices is gone |

    USGS says "the timing and length of these delays may be adjusted", and "we do not anticipate
    delaying the February 22nd decommissioning date". The NWISWeb pages go on their own dates
    (Fall 2026 WDFN newsletter): ratings depot redirected from 2026-12-07, peaks pages from
    2027-01-11, legacy `/uv` pages from 2027-02-16. `gwlevels` was already retired in 2025.

    The next cell checks the banner on the live WaterServices home page still says February 22.
    """)
    return


@app.cell
def _():
    import datetime as dt
    import math
    import os
    import time
    from dataclasses import dataclass
    from pathlib import Path

    import httpx
    import polars as pl

    return Path, dataclass, dt, httpx, math, os, pl, time


@app.cell
def _(httpx, os):
    # waterdata.usgs.gov answers 403 to non-browser user agents (python-httpx, curl-like names);
    # a "Mozilla/5.0 (compatible; ...)" agent that still names this project gets through.
    user_agent = "Mozilla/5.0 (compatible; usgs-waterservices-migration/0.1; +https://github.com/fulton-ring/agent-content-demos)"
    # Without a key the new API rate-limits after "a few queries per hour". A free key comes from
    # https://api.waterdata.usgs.gov/signup/ ; this run works without one but is faster with one.
    api_key = os.environ.get("USGS_API_KEY", "")
    headers = {"User-Agent": user_agent} | ({"X-Api-Key": api_key} if api_key else {})
    # Legacy requests will carry a deliberate 60 s delay by February, so allow plenty of time.
    client = httpx.Client(headers=headers, timeout=180.0, follow_redirects=False)
    LEGACY = "https://waterservices.usgs.gov/nwis"
    OGC = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
    STATS = "https://api.waterdata.usgs.gov/statistics/v0"
    print("API key set:", bool(api_key))
    return LEGACY, OGC, STATS, client


@app.cell
def _(client, httpx, time):
    def get(url: str, params: dict[str, str] | None = None, tries: int = 4) -> tuple[httpx.Response, float]:
        """GET, retrying on 429, 5xx and dropped connections with backoff. Returns the response and seconds taken."""
        response = None
        seconds = 0.0
        for attempt in range(tries):
            start = time.perf_counter()
            try:
                response = client.get(url, params=params)
            except httpx.TransportError as error:  # dropped connections happen; retry them like a 5xx
                print(f"retrying after {type(error).__name__}: {url}")
                time.sleep(10 * (attempt + 1))
                continue
            seconds = time.perf_counter() - start
            if response.status_code != 429 and response.status_code < 500:
                return response, seconds
            time.sleep(10 * (attempt + 1))
        if response is None:
            raise RuntimeError(f"no response after {tries} tries: {url}")
        return response, seconds

    return (get,)


@app.cell
def _(get):
    _home, _ = get("https://waterservices.usgs.gov/")
    banner_says_feb_22 = "February 22nd, 2027" in _home.text
    print("WaterServices home page status:", _home.status_code, "| banner names February 22nd, 2027:", banner_says_feb_22)
    return (banner_says_feb_22,)


@app.cell
def _(mo):
    mo.md(r"""
    ## The test sites

    Five long-running stream gages in five states (east, south, west, mountain west, midwest), and
    three wells with daily groundwater-level recorders. All are public USGS monitoring locations.
    The date windows are relative to today, ending a few days back so both systems have the data.
    """)
    return


@app.cell
def _(dt):
    gages = ["01646500", "08158000", "12113000", "09380000", "05420500"]
    wells = ["422323076190301", "345830081033100", "474011117072901"]
    today = dt.datetime.now(dt.UTC).date()
    iv_start = today - dt.timedelta(days=10)
    iv_end = today - dt.timedelta(days=3)
    dv_start = today - dt.timedelta(days=65)
    dv_end = today - dt.timedelta(days=5)
    print(f"continuous window {iv_start}..{iv_end}, daily window {dv_start}..{dv_end}")
    return dv_end, dv_start, gages, iv_end, iv_start, today, wells


@app.cell
def _(mo):
    mo.md(r"""
    ## How we compare

    Each test records one row: the legacy call, the replacement call, how long each took, how many
    values were compared and how many matched. A value matches when the new value, rounded to the
    digits the legacy service prints, equals the legacy value (legacy statistics print 3 to 4
    significant figures; the new API prints more). Timestamps are compared in UTC.

    Verdicts:
    - **same**: every compared value matches.
    - **different**: the replacement works but some values, rows or fields differ (the note says which).
    - **legacy gone**: the legacy URL already redirects or errors; we check only that the replacement returns data.
    - **none**: no machine-readable replacement.
    """)
    return


@app.cell
def _(dataclass, math):
    @dataclass
    class Check:
        service: str
        site: str
        legacy_call: str
        new_call: str
        legacy_status: int
        legacy_s: float
        new_s: float
        compared: int
        matched: int
        verdict: str
        note: str

    def legacy_digits_match(new: str | float | None, legacy: str | None) -> bool:
        """True when `new`, rounded to the significant digits `legacy` prints, equals `legacy`."""
        if str(legacy).strip() == "-999999":  # legacy no-data value; the new API uses null instead
            legacy = None
        if new is None or legacy is None or str(legacy).strip() == "" or str(new).strip() == "":
            return new in (None, "") and legacy in (None, "")
        legacy_value, new_value = float(legacy), float(new)
        if legacy_value == new_value:
            return True
        printed = str(legacy).strip().lstrip("-")
        # "13400" prints 3 significant digits; "0.520" prints 3; "5537" prints 4.
        digits = printed.replace(".", "").lstrip("0") if "." in printed else printed.lstrip("0").rstrip("0")
        significant = max(len(digits), 1)
        if new_value == 0:
            return legacy_value == 0
        rounded = round(new_value, significant - 1 - math.floor(math.log10(abs(new_value))))
        return math.isclose(rounded, legacy_value, rel_tol=1e-9)

    def verdict(compared: int, matched: int) -> str:
        if compared == 0:
            return "different"
        return "same" if matched == compared else "different"

    return Check, legacy_digits_match, verdict


@app.cell
def _(OGC, get):
    def read_rdb(text: str) -> list[dict[str, str]]:
        """Parse USGS tab-separated RDB: comment lines, a header line, a format line, then rows."""
        lines = [line for line in text.splitlines() if line and not line.startswith("#")]
        if len(lines) < 2:
            return []
        header = lines[0].split("\t")
        return [dict(zip(header, line.split("\t"), strict=False)) for line in lines[2:]]

    def legacy_values(payload: dict) -> list[tuple[str, str, str]]:
        """(series key, dateTime, value) from a WaterServices JSON (WaterML-JSON) response."""
        rows = []
        for series in payload["value"]["timeSeries"]:
            for block in series["values"]:
                for point in block["value"]:
                    rows.append((series["name"], point["dateTime"], point["value"]))
        return rows

    def ogc_items(collection: str, params: dict[str, str], max_pages: int = 20) -> tuple[list[dict], float, int]:
        """All features from an OGC API collection, following `next` links. Returns features, seconds, status."""
        url, query = f"{OGC}/{collection}/items", {"f": "json", "limit": "10000"} | params
        features: list[dict] = []
        seconds, status = 0.0, 0
        for _ in range(max_pages):
            response, took = get(url, query)
            seconds += took
            status = response.status_code
            if status != 200:
                return features, seconds, status
            body = response.json()
            features.extend(body.get("features", []))
            next_links = [link["href"] for link in body.get("links", []) if link.get("rel") == "next"]
            if not next_links:
                break
            url, query = next_links[0], None
        return features, seconds, status

    return legacy_values, ogc_items, read_rdb


@app.cell
def _(mo):
    mo.md(r"""
    ## 1. Latest reading: `/iv` → `/latest-continuous`

    The most common call: "what is the river doing right now". Legacy `/iv` with no dates returns
    the latest value; the replacement is `/latest-continuous`. We check the legacy latest value
    against the new API's value at the same timestamp, and measure how much newer the new API's
    latest reading is. (On the first run the legacy service was a full hour behind.)
    """)
    return


@app.cell
def _(Check, LEGACY, dt, gages, get, legacy_digits_match, legacy_values, ogc_items, verdict):
    latest_checks = []
    latest_lags_min: list[float] = []
    for _site in gages:
        _legacy_url = f"{LEGACY}/iv/?format=json&sites={_site}&parameterCd=00060"
        _response, _legacy_s = get(_legacy_url)
        _old = legacy_values(_response.json())[-1] if _response.status_code == 200 else None
        _new, _new_s, _ = ogc_items("latest-continuous", {"monitoring_location_id": f"USGS-{_site}", "parameter_code": "00060"})
        _compared = _matched = 0
        _note = ""
        if _old and _new:
            _props = _new[0]["properties"]
            _old_time = dt.datetime.fromisoformat(_old[1]).astimezone(dt.UTC)
            _new_time = dt.datetime.fromisoformat(_props["time"]).astimezone(dt.UTC)
            # Compare the legacy latest reading with the new API's reading at the same timestamp.
            _same_time, _more_s, _ = ogc_items(
                "continuous",
                {"monitoring_location_id": f"USGS-{_site}", "parameter_code": "00060", "time": _old_time.strftime("%Y-%m-%dT%H:%M:%SZ")},
            )
            _new_s += _more_s
            _compared = 1
            _matched = int(bool(_same_time) and legacy_digits_match(_same_time[0]["properties"]["value"], _old[2]))
            _lag = (_new_time - _old_time).total_seconds() / 60
            latest_lags_min.append(_lag)
            _note = (
                f"legacy latest {_old[2]} at {_old_time:%H:%M}Z; new latest {_props['value']} at {_new_time:%H:%M}Z ({_lag:.0f} min newer)"
            )
        latest_checks.append(
            Check(
                "iv latest → latest-continuous",
                _site,
                _legacy_url,
                f"latest-continuous?monitoring_location_id=USGS-{_site}&parameter_code=00060",
                _response.status_code,
                _legacy_s,
                _new_s,
                _compared,
                _matched,
                verdict(_compared, _matched),
                _note,
            )
        )
    return latest_checks, latest_lags_min


@app.cell
def _(mo):
    mo.md(r"""
    ## 2. A week of 15-minute data: `/iv` → `/continuous`

    Same gages, a fixed seven-day window. We join on the UTC timestamp and count values present in
    both, plus rows only one side has. The new API returns one feature per reading instead of one
    block per series, which is the main code change for anyone parsing the old JSON.
    """)
    return


@app.cell
def _(Check, LEGACY, dt, gages, get, iv_end, iv_start, legacy_digits_match, legacy_values, ogc_items, verdict):
    history_checks = []
    for _site in gages:
        _legacy_url = f"{LEGACY}/iv/?format=json&sites={_site}&parameterCd=00060&startDT={iv_start}T00:00Z&endDT={iv_end}T00:00Z"
        _response, _legacy_s = get(_legacy_url)
        _old = {
            dt.datetime.fromisoformat(t).astimezone(dt.UTC): v
            for _, t, v in (legacy_values(_response.json()) if _response.status_code == 200 else [])
        }
        _time = f"{iv_start}T00:00:00Z/{iv_end}T00:00:00Z"
        _features, _new_s, _ = ogc_items(
            "continuous", {"monitoring_location_id": f"USGS-{_site}", "parameter_code": "00060", "time": _time}
        )
        _new = {dt.datetime.fromisoformat(f["properties"]["time"]).astimezone(dt.UTC): f["properties"]["value"] for f in _features}
        _both = _old.keys() & _new.keys()
        _matched = sum(legacy_digits_match(_new[t], _old[t]) for t in _both)
        _only_old, _only_new = len(_old.keys() - _new.keys()), len(_new.keys() - _old.keys())
        _compared = len(_both) + _only_old + _only_new
        _differ = [f"{t:%m-%d %H:%M}Z {_old[t]} vs {_new[t]}" for t in sorted(_both) if not legacy_digits_match(_new[t], _old[t])]
        _differ += [f"{t:%m-%d %H:%M}Z {_old[t]} vs missing" for t in sorted(_old.keys() - _new.keys())]
        history_checks.append(
            Check(
                "iv history → continuous",
                _site,
                _legacy_url,
                f"continuous?monitoring_location_id=USGS-{_site}&parameter_code=00060&time={_time}",
                _response.status_code,
                _legacy_s,
                _new_s,
                _compared,
                _matched,
                verdict(_compared, _matched),
                f"{len(_both)} timestamps in both, {_only_old} only legacy, {_only_new} only new; differ: {_differ[:3]}",
            )
        )
    return (history_checks,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 3. Daily means: `/dv` → `/daily`

    Two months of daily mean discharge at each gage, and daily mean depth to water (parameter
    72019) at each well, which is how most people get continuous groundwater levels.
    """)
    return


@app.cell
def _(Check, LEGACY, dv_end, dv_start, gages, get, legacy_digits_match, legacy_values, ogc_items, verdict, wells):
    daily_checks = []
    for _site, _parameter in [(g, "00060") for g in gages] + [(w, "72019") for w in wells]:
        _legacy_url = f"{LEGACY}/dv/?format=json&sites={_site}&parameterCd={_parameter}&statCd=00003&startDT={dv_start}&endDT={dv_end}"
        _response, _legacy_s = get(_legacy_url)
        _old = {t[:10]: v for _, t, v in (legacy_values(_response.json()) if _response.status_code == 200 else [])}
        _query = {
            "monitoring_location_id": f"USGS-{_site}",
            "parameter_code": _parameter,
            "statistic_id": "00003",
            "time": f"{dv_start}/{dv_end}",
        }
        _features, _new_s, _ = ogc_items("daily", _query)
        _new = {f["properties"]["time"][:10]: f["properties"]["value"] for f in _features}
        _both = _old.keys() & _new.keys()
        _matched = sum(legacy_digits_match(_new[d], _old[d]) for d in _both)
        _only_old, _only_new = len(_old.keys() - _new.keys()), len(_new.keys() - _old.keys())
        _compared = len(_both) + _only_old + _only_new
        _service = "dv → daily (groundwater)" if _parameter == "72019" else "dv → daily"
        daily_checks.append(
            Check(
                _service,
                _site,
                _legacy_url,
                f"daily?monitoring_location_id=USGS-{_site}&parameter_code={_parameter}&statistic_id=00003&time={dv_start}/{dv_end}",
                _response.status_code,
                _legacy_s,
                _new_s,
                _compared,
                _matched,
                verdict(_compared, _matched),
                f"{len(_both)} days in both, {_only_old} only legacy, {_only_new} only new; "
                f"differ: {[f'{d} {_old[d]} vs {_new[d]}' for d in sorted(_both) if not legacy_digits_match(_new[d], _old[d])][:3]}",
            )
        )
    return (daily_checks,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 4. Site details: `/site` → `/monitoring-locations`

    Eight fields people use from the expanded site output: name, latitude, longitude, drainage area,
    HUC, altitude, state and county. The guide lists others as "no longer provided" (for example
    `lat_va`/`long_va` in degrees-minutes-seconds, `map_nm`, `reliability_cd`).
    """)
    return


@app.cell
def _(Check, LEGACY, gages, get, legacy_digits_match, ogc_items, read_rdb, verdict):
    site_checks = []
    for _site in gages:
        _legacy_url = f"{LEGACY}/site/?format=rdb&sites={_site}&siteOutput=expanded"
        _response, _legacy_s = get(_legacy_url)
        _rows = read_rdb(_response.text) if _response.status_code == 200 else []
        _features, _new_s, _ = ogc_items("monitoring-locations", {"id": f"USGS-{_site}"})
        _compared = _matched = 0
        _differs = []
        if _rows and _features:
            _old, _props = _rows[0], _features[0]["properties"]
            _lon, _lat = _features[0]["geometry"]["coordinates"]
            _pairs = {
                "name": (_old["station_nm"], _props["monitoring_location_name"], False),
                "latitude": (_old["dec_lat_va"], _lat, True),
                "longitude": (_old["dec_long_va"], _lon, True),
                "drainage area": (_old["drain_area_va"], _props["drainage_area"], True),
                "HUC": (_old["huc_cd"], _props["hydrologic_unit_code"], False),
                "altitude": (_old["alt_va"], _props["altitude"], True),
                "state": (_old["state_cd"], _props["state_code"], False),
                "county": (_old["county_cd"], _props["county_code"], False),
            }
            for _field, (_legacy_value, _new_value, _numeric) in _pairs.items():
                _compared += 1
                _ok = (
                    legacy_digits_match(_new_value, _legacy_value)
                    if _numeric
                    else str(_legacy_value).strip() == str(_new_value or "").strip()
                )
                _matched += int(_ok)
                if not _ok:
                    _differs.append(f"{_field}: {_legacy_value!r} vs {_new_value!r}")
        site_checks.append(
            Check(
                "site → monitoring-locations",
                _site,
                _legacy_url,
                f"monitoring-locations?id=USGS-{_site}",
                _response.status_code,
                _legacy_s,
                _new_s,
                _compared,
                _matched,
                verdict(_compared, _matched),
                "; ".join(_differs) or "all 8 fields match",
            )
        )
    return (site_checks,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 5. What a site measures: `/site?seriesCatalogOutput=true` → `/time-series-metadata`

    The series catalog says which instantaneous and daily series exist at a site. We compare the
    set of (type, parameter, statistic) series each side lists. Note: the migration guide says the
    start date field is called `start`; the live API calls it `begin`.
    """)
    return


@app.cell
def _(Check, LEGACY, gages, get, ogc_items, read_rdb, verdict):
    catalog_checks = []
    for _site in gages:
        _legacy_url = f"{LEGACY}/site/?format=rdb&sites={_site}&seriesCatalogOutput=true&outputDataTypeCd=iv,dv"
        _response, _legacy_s = get(_legacy_url)
        _rows = read_rdb(_response.text) if _response.status_code == 200 else []
        _old = {
            (
                "iv" if r["data_type_cd"] == "uv" else r["data_type_cd"],
                r["parm_cd"],
                r["stat_cd"] if r["data_type_cd"] == "dv" else "",
            )
            for r in _rows
        }
        _features, _new_s, _ = ogc_items("time-series-metadata", {"monitoring_location_id": f"USGS-{_site}"})
        _new = set()
        for _f in _features:
            _p = _f["properties"]
            if _p["computation_period_identifier"] == "Daily":
                _new.add(("dv", _p["parameter_code"], _p["statistic_id"]))
            elif _p["computation_period_identifier"] == "Points":
                _new.add(("iv", _p["parameter_code"], ""))
        _compared = len(_old | _new)
        _matched = len(_old & _new)
        catalog_checks.append(
            Check(
                "site catalog → time-series-metadata",
                _site,
                _legacy_url,
                f"time-series-metadata?monitoring_location_id=USGS-{_site}",
                _response.status_code,
                _legacy_s,
                _new_s,
                _compared,
                _matched,
                verdict(_compared, _matched),
                f"{len(_old & _new)} series in both, only legacy {sorted(_old - _new)[:4]}, only new {sorted(_new - _old)[:4]}",
            )
        )
    return (catalog_checks,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 6. Statistics: `/stat` → Statistics API

    `/stat` is not an OGC collection; USGS points it at a separate Statistics API. Two report types:
    the daily mean for each day of the year (366 values, `observationNormals`) and the annual mean
    for each water year (`observationIntervals`).
    """)
    return


@app.cell
def _(Check, LEGACY, STATS, gages, get, legacy_digits_match, read_rdb, verdict):
    def stat_values(url: str, params: dict[str, str]) -> tuple[list[dict], float, int]:
        response, seconds = get(url, params)
        if response.status_code != 200:
            return [], seconds, response.status_code
        values = []
        for feature in response.json().get("features", []):
            for series in feature["properties"]["data"]:
                # Statistics come for every daily series (mean, max, min); legacy /stat uses daily means.
                if series["parent_statistic_id"] == "00003":
                    values.extend(series["values"])
        return values, seconds, response.status_code

    stat_checks = []
    for _site in gages:
        _base = {
            "monitoring_location_id": f"USGS-{_site}",
            "parameter_code": "00060",
            "computation_type": "arithmetic_mean",
        }
        # Day-of-year means
        _legacy_url = f"{LEGACY}/stat/?format=rdb&sites={_site}&statReportType=daily&parameterCd=00060&statTypeCd=mean"
        _response, _legacy_s = get(_legacy_url)
        _rows = read_rdb(_response.text) if _response.status_code == 200 else []
        _old = {f"{int(r['month_nu']):02d}-{int(r['day_nu']):02d}": r["mean_va"] for r in _rows}
        _old_years = {f"{int(r['month_nu']):02d}-{int(r['day_nu']):02d}": r["count_nu"] for r in _rows}
        _values, _new_s, _ = stat_values(f"{STATS}/observationNormals", _base)
        _days = [v for v in _values if v["time_of_year_type"] == "day_of_year"]
        _new = {v["time_of_year"]: v["value"] for v in _days}
        _new_years = {v["time_of_year"]: str(v["sample_count"]) for v in _days}
        _both = _old.keys() & _new.keys()
        _matched = sum(legacy_digits_match(_new[k], _old[k]) for k in _both)
        _compared = len(_old.keys() | _new.keys())
        stat_checks.append(
            Check(
                "stat daily → observationNormals",
                _site,
                _legacy_url,
                f"statistics/v0/observationNormals?monitoring_location_id=USGS-{_site}&parameter_code=00060&computation_type=arithmetic_mean",
                _response.status_code,
                _legacy_s,
                _new_s,
                _compared,
                _matched,
                verdict(_compared, _matched),
                f"{len(_both)} days in both; years behind 01-01: legacy {_old_years.get('01-01')}, new {_new_years.get('01-01')}; "
                f"day counts differ on {sum(_old_years[k] != _new_years[k] for k in _both)} days",
            )
        )
        # Water-year means
        _legacy_url = f"{LEGACY}/stat/?format=rdb&sites={_site}&statReportType=annual&statYearType=water&parameterCd=00060"
        _response, _legacy_s = get(_legacy_url)
        _rows = read_rdb(_response.text) if _response.status_code == 200 else []
        _old = {r["year_nu"]: r["mean_va"] for r in _rows}
        _old_days = {r["year_nu"]: r["count_nu"] for r in _rows}
        _values, _new_s, _ = stat_values(f"{STATS}/observationIntervals", _base)
        _years = [v for v in _values if v["interval_type"] == "water_year"]
        _new = {v["end_date"][:4]: v["value"] for v in _years}
        _new_days = {v["end_date"][:4]: str(v["sample_count"]) for v in _years}
        _both = _old.keys() & _new.keys()
        _matched = sum(legacy_digits_match(_new[k], _old[k]) for k in _both)
        _compared = len(_old.keys() | _new.keys())
        _mismatches = [
            f"{k}: {_old[k]} ({_old_days[k]} d) vs {_new[k]} ({_new_days[k]} d)"
            for k in sorted(_both)
            if not legacy_digits_match(_new[k], _old[k])
        ]
        stat_checks.append(
            Check(
                "stat annual → observationIntervals",
                _site,
                _legacy_url,
                f"statistics/v0/observationIntervals?monitoring_location_id=USGS-{_site}&parameter_code=00060&computation_type=arithmetic_mean",
                _response.status_code,
                _legacy_s,
                _new_s,
                _compared,
                _matched,
                verdict(_compared, _matched),
                f"{len(_both)} water years in both, only legacy {sorted(_old.keys() - _new.keys())[:3]}, "
                f"only new {sorted(_new.keys() - _old.keys())[:3]}; differ: {_mismatches[:3]}",
            )
        )
    return (stat_checks,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 7. Annual peaks: NWISWeb `/peak` → `/peaks`

    The card expected peak-flow pages to have no clean replacement. USGS released a `/peaks`
    collection in June 2026. Legacy puts discharge and gage height in one row; the new endpoint
    returns one feature per parameter. We compare the annual peak discharge for every water year.
    The legacy page redirects from 2027-01-11.
    """)
    return


@app.cell
def _(Check, gages, get, legacy_digits_match, ogc_items, read_rdb, verdict):
    def water_year(date: str) -> str:
        year, month = int(date[:4]), int(date[5:7] or 0)
        return str(year + 1 if month >= 10 else year)

    peak_checks = []
    for _site in gages:
        _legacy_url = f"https://nwis.waterdata.usgs.gov/usa/nwis/peak/?site_no={_site}&agency_cd=USGS&format=rdb"
        _response, _legacy_s = get(_legacy_url)
        _rows = read_rdb(_response.text) if _response.status_code == 200 else []
        _old = {water_year(r["peak_dt"]): r["peak_va"] for r in _rows if r.get("peak_va")}
        _features, _new_s, _ = ogc_items("peaks", {"monitoring_location_id": f"USGS-{_site}", "parameter_code": "00060"})
        _new = {str(f["properties"]["water_year"]): f["properties"]["value"] for f in _features}
        _both = _old.keys() & _new.keys()
        _matched = sum(legacy_digits_match(_new[y], _old[y]) for y in _both)
        _compared = len(_old.keys() | _new.keys())
        peak_checks.append(
            Check(
                "peak page → peaks",
                _site,
                _legacy_url,
                f"peaks?monitoring_location_id=USGS-{_site}&parameter_code=00060",
                _response.status_code,
                _legacy_s,
                _new_s,
                _compared,
                _matched,
                verdict(_compared, _matched),
                f"{len(_both)} water years in both, only legacy {sorted(_old.keys() - _new.keys())[:3]}, "
                f"only new {sorted(_new.keys() - _old.keys())[:3]}",
            )
        )
    return (peak_checks,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 8. Services already retired, and a multi-site query

    Some legacy URLs are already gone. For these we record what the legacy URL does today and check
    the replacement returns data:

    - `gwlevels` (manual groundwater-level readings) → `/field-measurements`, parameter 72019.
    - NWISWeb `/measurements` (manual discharge readings) → `/field-measurements`, parameter 00060.
    - Ratings depot → rating files on the STAC file server (same file format, new URL).
    - NWISMapper → "Explore USGS Water Data", a web map. For scripts,
    `monitoring-locations` with a `bbox` does the same job.
    - Legacy `/uv` site pages → the Monitoring Location Page (scheduled 2027-02-16).

    Last, a common multi-site pattern: every active discharge gage in a state (Rhode Island).
    """)
    return


@app.cell
def _(Check, LEGACY, OGC, dt, get, legacy_values, ogc_items, today):
    retired_checks = []

    def legacy_status(url: str) -> tuple[int, float, str]:
        response, seconds = get(url)
        return response.status_code, seconds, response.headers.get("location", "")

    def new_status(url: str) -> tuple[int, float, int]:
        response, seconds = get(url)
        return response.status_code, seconds, len(response.content)

    _well = "422323076190301"
    _gage = "01646500"
    _since = str(today - dt.timedelta(days=3 * 365))
    for _service, _legacy_url, _collection, _params in [
        (
            "gwlevels → field-measurements",
            f"{LEGACY}/gwlevels/?format=json&sites={_well}",
            "field-measurements",
            {"monitoring_location_id": f"USGS-{_well}", "parameter_code": "72019"},
        ),
        (
            "measurements page → field-measurements",
            f"https://waterdata.usgs.gov/nwis/measurements?site_no={_gage}&agency_cd=USGS&format=rdb",
            "field-measurements",
            {"monitoring_location_id": f"USGS-{_gage}", "parameter_code": "00060", "time": f"{_since}/.."},
        ),
        (
            "NWISMapper → monitoring-locations bbox (web map moved to Explore)",
            "https://maps.waterdata.usgs.gov/mapper/index.html",
            "monitoring-locations",
            {"bbox": "-77.2,38.8,-77.0,39.0", "site_type_code": "ST"},
        ),
    ]:
        _status, _legacy_s, _location = legacy_status(_legacy_url)
        _features, _new_s, _new_code = ogc_items(_collection, _params)
        _ok = _new_code == 200 and len(_features) > 0
        retired_checks.append(
            Check(
                _service,
                _well if "gwlevels" in _service else _gage,
                _legacy_url,
                f"{_collection}?" + "&".join(f"{k}={v}" for k, v in _params.items()),
                _status,
                _legacy_s,
                _new_s,
                0,
                0,
                "legacy gone" if _status != 200 else ("same" if _ok else "none"),
                f"legacy → {_status} {_location or ''}; replacement returned {len(_features)} records",
            )
        )

    _legacy_url = f"https://waterdata.usgs.gov/nwisweb/data/ratings/exsa/USGS.{_gage}.exsa.rdb"
    _new_url = f"https://api.waterdata.usgs.gov/stac-files/ratings/USGS.{_gage}.exsa.rdb"
    _status, _legacy_s, _location = legacy_status(_legacy_url)
    _new_code, _new_s, _size = new_status(_new_url)
    retired_checks.append(
        Check(
            "ratings depot → STAC rating files",
            _gage,
            _legacy_url,
            _new_url,
            _status,
            _legacy_s,
            _new_s,
            0,
            0,
            "legacy gone" if _status != 200 else "same",
            f"legacy → {_status} {_location}; replacement {_new_code}, {_size} bytes",
        )
    )

    _legacy_url = f"https://waterdata.usgs.gov/nwis/uv?site_no={_gage}&legacy=1"
    _status, _legacy_s, _location = legacy_status(_legacy_url)
    _new_url = f"https://waterdata.usgs.gov/monitoring-location/USGS-{_gage}/"
    _new_code, _new_s, _size = new_status(_new_url)
    retired_checks.append(
        Check(
            "legacy /uv page → Monitoring Location Page (web)",
            _gage,
            _legacy_url,
            _new_url,
            _status,
            _legacy_s,
            _new_s,
            0,
            0,
            "legacy gone" if _status != 200 else "not compared",
            f"legacy → {_status} {_location}; new page {_new_code}",
        )
    )

    # Multi-site: every active discharge gage in Rhode Island.
    _legacy_url = f"{LEGACY}/iv/?format=json&stateCd=ri&parameterCd=00060&siteStatus=active"
    _response, _legacy_s = get(_legacy_url)
    _old = {name.split(":")[1] for name, _, _ in legacy_values(_response.json())} if _response.status_code == 200 else set()
    _features, _new_s, _ = ogc_items("latest-continuous", {"state_code": "44", "parameter_code": "00060"})
    _cutoff = dt.datetime.now(dt.UTC) - dt.timedelta(days=2)
    _new_all = {f["properties"]["monitoring_location_id"].split("-")[1] for f in _features}
    _new_recent = {
        f["properties"]["monitoring_location_id"].split("-")[1]
        for f in _features
        if dt.datetime.fromisoformat(f["properties"]["time"]) > _cutoff
    }
    retired_checks.append(
        Check(
            "iv by state → latest-continuous by state_code",
            "RI",
            _legacy_url,
            f"{OGC}/latest-continuous/items?state_code=44&parameter_code=00060",
            _response.status_code,
            _legacy_s,
            _new_s,
            len(_old | _new_recent),
            len(_old & _new_recent),
            "same" if _old == _new_recent else "different",
            f"legacy {len(_old)} active gages; new returns {len(_new_all)} gages, {len(_new_recent)} reporting in last 2 days; "
            f"in both {len(_old & _new_recent)}. New has no siteStatus=active filter",
        )
    )
    return (retired_checks,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Result
    """)
    return


@app.cell
def _(
    Path,
    banner_says_feb_22,
    catalog_checks,
    daily_checks,
    history_checks,
    latest_checks,
    latest_lags_min,
    peak_checks,
    pl,
    retired_checks,
    site_checks,
    stat_checks,
    today,
):
    checks = latest_checks + history_checks + daily_checks + site_checks + catalog_checks + stat_checks + peak_checks + retired_checks
    results = pl.DataFrame([c.__dict__ for c in checks]).with_columns(pl.col("legacy_s", "new_s").round(2))
    outputs = Path(__file__).parent / "outputs"
    outputs.mkdir(exist_ok=True)
    results.write_csv(outputs / "results.csv")

    _compared_calls = results.filter(pl.col("compared") > 0)
    _live_legacy = results.filter(pl.col("legacy_status") == 200)
    summary = {
        "run_date": str(today),
        "banner_says_feb_22": banner_says_feb_22,
        "calls_tested": results.height,
        "value_checks": _compared_calls.height,
        "value_checks_same": _compared_calls.filter(pl.col("verdict") == "same").height,
        "values_compared": int(_compared_calls["compared"].sum()),
        "values_matched": int(_compared_calls["matched"].sum()),
        "legacy_already_gone": results.filter(pl.col("verdict") == "legacy gone")["service"].to_list(),
        "no_replacement": results.filter(pl.col("verdict") == "none")["service"].to_list(),
        "legacy_latest_lag_min": sorted(latest_lags_min),
        "legacy_median_s": round(float(_live_legacy["legacy_s"].median() or 0), 2),
        "new_median_s": round(float(results["new_s"].median() or 0), 2),
    }
    print(summary)
    (outputs / "summary.txt").write_text("\n".join(f"{k}: {v}" for k, v in summary.items()) + "\n")
    return results, summary


@app.cell
def _(pl, results):
    by_service = results.group_by("service", maintain_order=True).agg(
        pl.len().alias("calls"),
        (pl.col("verdict") == "same").sum().alias("same"),
        (pl.col("verdict") == "different").sum().alias("different"),
        (pl.col("verdict") == "legacy gone").sum().alias("legacy_gone"),
        pl.col("compared").sum().alias("values_compared"),
        pl.col("matched").sum().alias("values_matched"),
        pl.col("legacy_s").median().alias("legacy_median_s"),
        pl.col("new_s").median().alias("new_median_s"),
    )
    with pl.Config(fmt_str_lengths=80, tbl_rows=50, tbl_width_chars=250, tbl_cols=20):
        print(by_service)
    by_service
    return


@app.cell
def _(pl, results):
    with pl.Config(fmt_str_lengths=200, tbl_rows=100, tbl_width_chars=400):
        print(results.select("service", "site", "verdict", "compared", "matched", "legacy_s", "new_s", "note"))
    results.select("service", "site", "verdict", "compared", "matched", "legacy_status", "legacy_s", "new_s", "note")
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## What this does not show

    - Five gages and three wells, one window each. A match here is evidence, not proof, for every site.
    - Timings are from one run, from one cloud machine, on one day. Legacy timings include USGS's
      deliberate delay, which rises from 2 s now to 60 s in February.
    - Water quality (`qwdata`, already returning 404) moved to the Samples API; we did not compare it.
    - We call the HTTP endpoints directly so the URLs are visible. Python and R users of
      `dataRetrieval` switch from the `nwis` functions to the `waterdata` ones instead.
    """)
    return


if __name__ == "__main__":
    app.run()
