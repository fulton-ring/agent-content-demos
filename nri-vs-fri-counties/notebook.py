import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import json
    import logging
    import os
    import time
    from pathlib import Path

    import marimo as mo
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    import requests
    from scipy import stats

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    log = logging.getLogger("nri-vs-fri")
    default_cache = Path.home() / ".cache" / "nri-vs-fri-counties"
    cache = Path(os.environ.get("NRI_FRI_CACHE", default_cache))
    results = Path(os.environ.get("NRI_FRI_RESULTS", Path(mo.notebook_dir() or ".") / "results"))
    cache.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    return Path, cache, json, log, mo, np, pd, plt, requests, results, stats, time


@app.cell
def _(mo):
    mo.md(r"""
    # FEMA's National Risk Index and Future Risk Index, county by county

    **The question.** People ask "what's the difference between FEMA's National Risk Index and
    the Future Risk Index?" The usual answer is right on definitions: the **National Risk Index
    (NRI)** measures today's risk from 18 natural hazards, and the **Future Risk Index (FRI)**
    projects how losses from five of them change by mid- and late century. What the usual answer
    leaves out: FEMA took the FRI down in February 2025, and the two indexes don't rank counties
    the same way. This notebook puts them side by side for every county and says why they differ.

    **How the two are built** (FEMA's NRI technical documentation, v1.20, and *NRI: Future Risk*
    technical documentation, December 2024):

    - NRI hazard risk = expected annual loss (EAL) × community risk factor (social vulnerability
      over resilience). The composite risk adds up 18 hazards.
    - FRI projected risk for a hazard = that hazard's **NRI v1.19 risk value** × a **hazard
      multiplier** for one of four futures (mid or late century, lower or higher warming). Five
      hazards only: coastal flooding, drought, extreme heat (NRI's heat wave), hurricane and
      wildfire. FEMA published one score per hazard and **no composite FRI**.

    So the FRI is the NRI's 2023 baseline for five hazards, scaled by climate. Between today's
    NRI and the FRI three things change: which hazards count, the baseline release (v1.19 →
    v1.20, December 2025), and the climate multipliers. The notebook measures each.
    """)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## The data

    All public, downloaded when the notebook runs and cached in `NRI_FRI_CACHE`:

    1. **NRI v1.20 counties** from FEMA's ArcGIS Online layer *National Risk Index Counties*. The
       same table is on OpenFEMA as `NRI_Table_Counties.zip`, but fema.gov refuses scripted
       downloads, so the notebook reads the ArcGIS layer.
    2. **FEMA's FRI master datasheet** (12/05/2024), saved before the tool came down, from our copy
       in [fulton-ring/nri-future-risk](https://github.com/fulton-ring/nri-future-risk).
    3. **Our rebuilt multipliers**, the county files in `fri-datasets-map/data/` of this repo,
       read from GitHub at a fixed commit (that folder is not touched).
    """)
    return


@app.cell
def _(Path, cache, log, requests, time):
    def fetch(url: str, name: str) -> Path:
        """Download url once into the cache, retrying up to 4 times."""
        path = cache / name
        if path.exists() and path.stat().st_size > 0:
            return path
        for attempt in range(4):
            resp = requests.get(url, timeout=300)
            if resp.status_code == 200:
                path.write_bytes(resp.content)
                log.info("downloaded %s (%d bytes)", name, len(resp.content))
                return path
            log.info("%s: HTTP %d, retry %d", name, resp.status_code, attempt + 1)
            time.sleep(2**attempt)
        raise RuntimeError(f"could not download {url}")

    return (fetch,)


@app.cell
def _(cache, json, log, pd, requests):
    nri_layer = (
        "https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services/"
        "National_Risk_Index_Counties/FeatureServer/0/query"
    )
    hazards_18 = [
        "AVLN", "CFLD", "CWAV", "DRGT", "ERQK", "HAIL", "HRCN", "HWAV", "IFLD",
        "ISTM", "LNDS", "LTNG", "SWND", "TRND", "TSUN", "VLCN", "WFIR", "WNTW",
    ]  # fmt: skip
    nri_fields = ["STCOFIPS", "STATEABBRV", "COUNTY", "POPULATION", "NRI_VER"]
    nri_fields += ["RISK_VALUE", "RISK_SCORE", "RISK_RATNG", "EAL_VALT"]
    nri_fields += [f"{h}_RISKV" for h in hazards_18]
    nri_cache = cache / "nri_v120_counties.json"
    if not nri_cache.exists():
        _rows: list[dict] = []
        for _page in range(10):
            _resp = requests.get(
                nri_layer,
                params={
                    "where": "1=1",
                    "outFields": ",".join(nri_fields),
                    "returnGeometry": "false",
                    "orderByFields": "OBJECTID",
                    "resultOffset": len(_rows),
                    "resultRecordCount": 2000,
                    "f": "json",
                },
                timeout=300,
            )
            _resp.raise_for_status()
            _body = _resp.json()
            assert "features" in _body, _body
            _rows += [f["attributes"] for f in _body["features"]]
            if not _body.get("exceededTransferLimit"):
                break
        nri_cache.write_text(json.dumps(_rows))
        log.info("NRI v1.20 counties: %d rows", len(_rows))
    nri = pd.DataFrame(json.loads(nri_cache.read_text())).set_index("STCOFIPS")
    assert nri.index.is_unique and len(nri) > 3200, len(nri)
    assert set(nri["NRI_VER"]) == {"December 2025"}, set(nri["NRI_VER"])
    nri[[f"{h}_RISKV" for h in hazards_18]] = nri[[f"{h}_RISKV" for h in hazards_18]].fillna(0)
    nri[["STATEABBRV", "COUNTY", "POPULATION", "RISK_VALUE", "RISK_RATNG"]].head()
    return hazards_18, nri


@app.cell
def _(fetch, pd):
    fri_url = (
        "https://raw.githubusercontent.com/fulton-ring/nri-future-risk/"
        "c5cc0d6686832f809446fc6061a689eff71d09df/public/"
        "NRI_Future_Risk_Master_Datasheet_12052024.xlsx"
    )
    fri = pd.read_excel(fetch(fri_url, "fri_master_datasheet.xlsx"), dtype={"STCOFIPS": str})
    fri = fri.set_index("STCOFIPS")
    assert fri.index.is_unique and len(fri) == 3231, len(fri)

    maps_commit = "e1b1926de1218a614d8fe445ff7874d035d90b1a"
    maps_base = (
        "https://raw.githubusercontent.com/fulton-ring/agent-content-demos/"
        f"{maps_commit}/fri-datasets-map/data/"
    )
    rebuilt = pd.read_csv(
        fetch(maps_base + "multipliers_by_county.csv", "multipliers_by_county.csv"),
        dtype={"fips": str},
    )
    rebuilt_hrcn = pd.read_csv(
        fetch(maps_base + "hurricane_by_county.csv", "hurricane_by_county.csv"),
        dtype={"fips": str},
    )
    print(f"FRI datasheet: {fri.shape[0]} counties, {fri.shape[1]} columns")
    print(f"Rebuilt multipliers: {len(rebuilt):,} rows; hurricane: {len(rebuilt_hrcn):,} rows")
    return fri, maps_base, rebuilt, rebuilt_hrcn


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 1: check we read the FRI the way FEMA built it

    If projected risk is the v1.19 risk value times the multiplier, ranking that product should
    reproduce FEMA's published projected risk score (`PRISKS`, a percentile) exactly. FEMA's
    multiplier of 0 means "No Rating" (coastal flooding and hurricane only); those counties have
    no projected score.
    """)
    return


@app.cell
def _(fri, pd, stats):
    fri_hazards = ["CFLD", "DRGT", "EXHT", "HRCN", "WFIR"]
    scenarios = ["MID_LOWER", "MID_HIGHER", "LATE_LOWER", "LATE_HIGHER"]

    def hm_column(hazard: str, scenario: str, heat: str = "L95") -> str:
        """FEMA's multiplier column; extreme heat has four variants (LOCA2/NEX, 95th/99th)."""
        prefix = f"EXHT_{heat}" if hazard == "EXHT" else hazard
        return f"{prefix}_{scenario}_HM"

    _checks = []
    for _h in fri_hazards:
        for _s in scenarios:
            _hm = hm_column(_h, _s)
            _proj = fri[f"{_h}_RISKV"] * fri[_hm]
            _score = fri[_hm.replace("_HM", "_PRISKS")]
            _ok = (_proj > 0) & _score.notna()
            _checks.append(
                {
                    "hazard": _h,
                    "scenario": _s,
                    "counties_scored": int(_ok.sum()),
                    "no_rating_hm0": int((fri[_hm] == 0).sum()),
                    "spearman_vs_fema_score": stats.spearmanr(_proj[_ok], _score[_ok]).statistic,
                }
            )
    formula_check = pd.DataFrame(_checks)
    assert formula_check["spearman_vs_fema_score"].min() > 0.9999
    formula_check.round(5)
    return fri_hazards, hm_column, scenarios


@app.cell
def _(mo):
    mo.md(r"""
    It does, for every hazard and scenario. So for any county, FRI projected risk =
    `<hazard>_RISKV × <hazard>_<scenario>_HM` from the datasheet.

    ## Step 2: hazard by hazard, today's NRI against the FRI

    For each of the five hazards, compare three rankings of counties: FRI's baseline (NRI v1.19),
    today's NRI (v1.20) and FRI projected risk in the late-century, higher-warming scenario. FRI's
    extreme heat is NRI's heat wave (`HWAV`), and the headline uses the LOCA2 95th-percentile heat
    multiplier. Counties with a No Rating multiplier are left out of the projected column here.
    """)
    return


@app.cell
def _(fri, fri_hazards, hm_column, nri, pd, stats):
    nri_code = {"CFLD": "CFLD", "DRGT": "DRGT", "EXHT": "HWAV", "HRCN": "HRCN", "WFIR": "WFIR"}
    _rows = []
    for _h in fri_hazards:
        _d = pd.DataFrame(
            {
                "v119": fri[f"{_h}_RISKV"],
                "v120": nri[f"{nri_code[_h]}_RISKV"],
                "hm": fri[hm_column(_h, "LATE_HIGHER")],
            }
        ).dropna()
        _d = _d[(_d["v119"] > 0) & (_d["v120"] > 0) & (_d["hm"] > 0)]
        _proj = _d["v119"] * _d["hm"]
        _rows.append(
            {
                "hazard": _h,
                "counties": len(_d),
                "v1.19 vs v1.20 (baseline update)": stats.spearmanr(_d["v119"], _d["v120"])[0],
                "v1.19 vs FRI (climate multiplier)": stats.spearmanr(_d["v119"], _proj)[0],
                "v1.20 vs FRI (what a user sees)": stats.spearmanr(_d["v120"], _proj)[0],
                "median multiplier": _d["hm"].median(),
            }
        )
    per_hazard = pd.DataFrame(_rows)
    per_hazard.round(3)
    return nri_code, per_hazard


@app.cell
def _(mo):
    mo.md(r"""
    Within one hazard, the climate multiplier barely reorders counties (Spearman 0.96-0.995)
    except for coastal flooding, where multipliers range from below 1 to over 100. The December
    2025 baseline update reorders more: coastal flooding, drought and heat most, hurricane hardly
    at all. (Exact numbers are in `results/per_hazard.csv`.)

    ## Step 3: all hazards, today's NRI against a five-hazard FRI total

    A customer comparing "the two indexes" usually compares the NRI's overall risk with "future
    risk". FEMA never published an overall FRI, so we sum projected risk over the five hazards
    (risk values are in dollars, so they add). Where FEMA's multiplier is 0 (No Rating) or
    missing, the county's risk for that hazard is carried forward unchanged (multiplier 1).

    The log of the ratio between the two splits exactly into three parts:

    `log(FRI total / NRI total) = log(NRI 5 hazards / NRI total)` *(which hazards count)*
    `+ log(FRI baseline / NRI 5 hazards)` *(v1.20 → v1.19 baseline)*
    `+ log(FRI projected / FRI baseline)` *(climate multipliers)*
    """)
    return


@app.cell
def _(fri, fri_hazards, hazards_18, hm_column, np, nri, nri_code, pd):
    def fri_projection(multipliers: dict[str, pd.Series]) -> pd.Series:
        """Five-hazard projected risk: v1.19 risk × multiplier, No Rating/missing carried at 1."""
        _total = pd.Series(0.0, index=fri.index)
        for _h in fri_hazards:
            _m = multipliers[_h].reindex(fri.index)
            _m = _m.where(_m > 0, 1.0).fillna(1.0)
            _total += fri[f"{_h}_RISKV"].fillna(0) * _m
        return _total

    def fema_multipliers(scenario: str, heat: str = "L95") -> dict[str, pd.Series]:
        return {_h: fri[hm_column(_h, scenario, heat)] for _h in fri_hazards}

    comp = pd.DataFrame(index=nri.index.intersection(fri.index))
    comp["state"] = nri["STATEABBRV"]
    comp["county"] = nri["COUNTY"]
    comp["population"] = nri["POPULATION"]
    comp["nri_rating"] = nri["RISK_RATNG"]
    comp["nri_total"] = nri[[f"{h}_RISKV" for h in hazards_18]].sum(axis=1)
    comp["nri_5"] = nri[[f"{nri_code[h]}_RISKV" for h in fri_hazards]].sum(axis=1)
    comp["fri_base"] = fri[[f"{h}_RISKV" for h in fri_hazards]].fillna(0).sum(axis=1)
    comp["fri_late_higher"] = fri_projection(fema_multipliers("LATE_HIGHER"))
    comp["top_nri_hazard"] = (
        nri[[f"{h}_RISKV" for h in hazards_18]].idxmax(axis=1).str.replace("_RISKV", "")
    )
    comp = comp[(comp["nri_total"] > 0) & (comp["fri_late_higher"] > 0) & (comp["nri_5"] > 0)]
    comp["share_in_fri_hazards"] = comp["nri_5"] / comp["nri_total"]
    comp["why_hazards"] = np.log(comp["nri_5"] / comp["nri_total"])
    comp["why_baseline"] = np.log(comp["fri_base"] / comp["nri_5"])
    comp["why_climate"] = np.log(comp["fri_late_higher"] / comp["fri_base"])
    comp["nri_rank"] = comp["nri_total"].rank(ascending=False).astype(int)
    comp["fri_rank"] = comp["fri_late_higher"].rank(ascending=False).astype(int)
    sum_check = (comp["nri_total"] / nri.loc[comp.index, "RISK_VALUE"]).describe()
    print(f"{len(comp):,} counties with risk in both")
    print("Sum of 18 hazard risk values / NRI RISK_VALUE:")
    print(sum_check.round(4).to_string())
    return comp, fema_multipliers, fri_projection


@app.cell
def _(mo):
    mo.md(r"""
    The 18 hazard risk values add up exactly to FEMA's composite `RISK_VALUE` in v1.20 (ratio
    1.0 for every county above), so the hazard sum *is* the NRI's composite risk and the
    decomposition below is exact.
    """)
    return


@app.cell
def _(comp, nri, pd, stats):
    def top_overlap(a: pd.Series, b: pd.Series, n: int = 100) -> int:
        return len(set(a.nlargest(n).index) & set(b.nlargest(n).index))

    _risk_value = nri.loc[comp.index, "RISK_VALUE"]
    _steps = [
        ("NRI composite RISK_VALUE vs sum of 18 hazards", _risk_value, comp["nri_total"]),
        ("NRI all 18 hazards vs NRI's 5 FRI hazards", comp["nri_total"], comp["nri_5"]),
        ("NRI 5 hazards, v1.20 vs v1.19 (FRI baseline)", comp["nri_5"], comp["fri_base"]),
        ("FRI baseline vs FRI late century, higher", comp["fri_base"], comp["fri_late_higher"]),
        ("NRI today (all 18) vs FRI late, higher", comp["nri_total"], comp["fri_late_higher"]),
    ]  # fmt: skip
    chain = pd.DataFrame(
        [
            {
                "comparison": _name,
                "spearman": stats.spearmanr(_a, _b)[0],
                "top_100_overlap": top_overlap(_a, _b),
            }
            for _name, _a, _b in _steps
        ]
    )
    chain.round(3)
    return chain, top_overlap


@app.cell
def _(mo):
    mo.md(r"""
    Reading the chain: dropping 13 hazards costs the most agreement, then the v1.20 baseline
    update; the climate multipliers move the ranking least. The bottom line is what a reader
    comparing the two indexes sees.

    ## Step 4: the counties that rank most differently, and why

    Movers are ranked by how far apart their two ranks are, in log terms so that moving from 5th
    to 50th counts the same as 500th to 5,000th. `why_*` columns are the three log parts above,
    each minus its median over all counties: the climate part is positive almost everywhere
    (losses grow), and only how far a county sits from the typical change moves its rank.
    `main_reason` is the biggest of the three in absolute value.
    """)
    return


@app.cell
def _(comp, np, pd):
    _labels = {
        "why_hazards": "hazards FRI leaves out",
        "why_baseline": "NRI v1.20 baseline update",
        "why_climate": "climate multiplier",
    }
    comp["log_rank_shift"] = np.log(comp["nri_rank"] / comp["fri_rank"])
    for _c in _labels:
        comp[_c] = comp[_c] - comp[_c].median()
    _parts = comp[list(_labels)]
    comp["main_reason"] = _parts.abs().idxmax(axis=1).map(_labels)
    _cols = [
        "state", "county", "population", "nri_rank", "fri_rank", "top_nri_hazard",
        "share_in_fri_hazards", "why_hazards", "why_baseline", "why_climate", "main_reason",
    ]  # fmt: skip
    _big = comp[comp["population"] >= 100_000]
    movers = pd.concat(
        [
            _big.nlargest(10, "log_rank_shift")[_cols].assign(direction="higher under FRI"),
            _big.nsmallest(10, "log_rank_shift")[_cols].assign(direction="lower under FRI"),
        ]
    )
    reasons_all = comp.loc[comp["log_rank_shift"].abs() > np.log(2), "main_reason"].value_counts()
    print(
        f"Counties whose rank changes by more than 2x: {int(reasons_all.sum()):,} of {len(comp):,}"
    )
    print(reasons_all.to_string())
    movers.round(3)
    return movers, reasons_all


@app.cell
def _(mo):
    mo.md(r"""
    The table is limited to counties of 100,000 people or more, so the examples are places a
    reader knows; the counts above cover every county.

    ## Step 5: the same counties a reader is likely to look up
    """)
    return


@app.cell
def _(comp):
    _named = ["06037", "48201", "12086", "04013", "17031", "22071", "06075", "45019"]
    named_counties = comp.loc[
        [f for f in _named if f in comp.index],
        ["state", "county", "nri_rating", "nri_rank", "fri_rank", "top_nri_hazard",
         "share_in_fri_hazards", "main_reason"],
    ]  # fmt: skip
    named_counties.round(3)
    return (named_counties,)


@app.cell
def _(mo):
    mo.md(r"""
    Three of them hazard by hazard, in $ millions a year: FRI's v1.19 baseline, today's NRI
    (v1.20), FEMA's late-century, higher-warming multiplier and the FRI projection. Los Angeles
    is earthquake country, which the FRI doesn't cover. Maricopa's heat wave risk is 17 times
    higher in v1.20 than in the baseline the FRI multiplied. Bergen's coastal flood risk fell by
    more than 80% in v1.20, while the FRI multiplies the old figure by 20.
    """)
    return


@app.cell
def _(fri, fri_hazards, hm_column, nri, nri_code, pd):
    _rows = []
    for _fips in ["06037", "04013", "34003"]:
        for _h in fri_hazards:
            _v119 = fri.at[_fips, f"{_h}_RISKV"]
            _hm = fri.at[_fips, hm_column(_h, "LATE_HIGHER")]
            _rows.append(
                {
                    "county": f"{nri.at[_fips, 'COUNTY']}, {nri.at[_fips, 'STATEABBRV']}",
                    "hazard": _h,
                    "fri_baseline_v119": _v119 / 1e6,
                    "nri_v120": nri.at[_fips, f"{nri_code[_h]}_RISKV"] / 1e6,
                    "fema_multiplier": _hm,
                    "fri_projected": _v119 * _hm / 1e6,
                }
            )
        _rows.append(
            {
                "county": f"{nri.at[_fips, 'COUNTY']}, {nri.at[_fips, 'STATEABBRV']}",
                "hazard": "NRI, all 18 hazards",
                "nri_v120": nri.at[_fips, "RISK_VALUE"] / 1e6,
            }
        )
    worked_examples = pd.DataFrame(_rows)
    worked_examples.round(2)
    return (worked_examples,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 6: does the answer depend on the scenario or the heat variant?
    """)
    return


@app.cell
def _(comp, fema_multipliers, fri_projection, pd, scenarios, stats, top_overlap):
    _rows = []
    for _s in scenarios:
        for _heat in ["L95", "L99", "N95", "N99"]:
            _proj = fri_projection(fema_multipliers(_s, _heat)).loc[comp.index]
            _rows.append(
                {
                    "scenario": _s,
                    "heat": _heat,
                    "spearman_vs_nri": stats.spearmanr(comp["nri_total"], _proj)[0],
                    "top_100_overlap": top_overlap(comp["nri_total"], _proj),
                    "total_fri_bn": _proj.sum() / 1e9,
                }
            )
    by_scenario = pd.DataFrame(_rows)
    by_scenario.round(3)
    return (by_scenario,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 7: does our rebuild give the same answer as FEMA's FRI?

    FEMA's numbers survive only as saved copies. Our rebuilt multipliers (contiguous US) are an
    independent way to get them. Here the five-hazard projection uses our multipliers (LOCA2 95th
    heat, our open hurricane layer), falling back to 1 where we have none, and is compared with
    FEMA's projection and with today's NRI. Our hurricane layer is FEMA's method on open storm
    catalogues, not a copy of FEMA's values, and its multipliers are much smaller.
    """)
    return


@app.cell
def _(comp, fri_hazards, fri_projection, pd, rebuilt, rebuilt_hrcn, stats, top_overlap):
    _scen = "LATE_HIGHER"
    _ours: dict[str, pd.Series] = {}
    _codes = {"CFLD": "CFLD", "DRGT": "DRGT", "EXHT": "EXHT_L95", "WFIR": "WFIR"}
    for _h in fri_hazards:
        if _h == "HRCN":
            _r = rebuilt_hrcn[rebuilt_hrcn["scenario"] == _scen].set_index("fips")["our_hm"]
        else:
            _sel = (rebuilt["hazard"] == _codes[_h]) & (rebuilt["scenario"] == _scen)
            _r = rebuilt[_sel].set_index("fips")["rebuilt_hm"]
        _ours[_h] = _r
    _conus = rebuilt.loc[rebuilt["rebuilt_hm"].notna(), "fips"].unique()
    _idx = comp.index.intersection(pd.Index(_conus))
    ours_late_higher = fri_projection(_ours).loc[_idx]
    _fema = comp.loc[_idx, "fri_late_higher"]
    _nri = comp.loc[_idx, "nri_total"]
    rebuild_check = pd.DataFrame(
        [
            {
                "comparison": "our FRI vs FEMA's FRI",
                "spearman": stats.spearmanr(ours_late_higher, _fema)[0],
                "top_100_overlap": top_overlap(ours_late_higher, _fema),
            },
            {
                "comparison": "our FRI vs NRI today",
                "spearman": stats.spearmanr(ours_late_higher, _nri)[0],
                "top_100_overlap": top_overlap(ours_late_higher, _nri),
            },
            {
                "comparison": "FEMA's FRI vs NRI today (same counties)",
                "spearman": stats.spearmanr(_fema, _nri)[0],
                "top_100_overlap": top_overlap(_fema, _nri),
            },
        ]
    )
    print(f"{len(_idx):,} contiguous-US counties")
    rebuild_check.round(3)
    return ours_late_higher, rebuild_check


@app.cell
def _(comp, movers, np, plt, results):
    _fig, _ax = plt.subplots(figsize=(7.5, 7))
    _n = len(comp)
    _x = 100 * (1 - (comp["nri_rank"] - 1) / _n)
    _y = 100 * (1 - (comp["fri_rank"] - 1) / _n)
    _colors = {
        "hazards FRI leaves out": "#4269d0",
        "NRI v1.20 baseline update": "#efb118",
        "climate multiplier": "#ff725c",
    }
    for _reason, _c in _colors.items():
        _m = comp["main_reason"] == _reason
        _ax.scatter(_x[_m], _y[_m], s=5, alpha=0.5, color=_c, label=_reason)
    _far = [f for f in movers.index if abs(_x[f] - _y[f]) > 30]
    for _fips in _far:
        _ax.annotate(
            f"{comp.at[_fips, 'county']}, {comp.at[_fips, 'state']}",
            (_x[_fips], _y[_fips]),
            fontsize=7,
            xytext=(3, 3),
            textcoords="offset points",
        )
    _ax.plot([0, 100], [0, 100], color="grey", lw=0.8)
    _ax.set_xlabel("NRI v1.20 risk, percentile (all 18 hazards, today)")
    _ax.set_ylabel("FRI projected risk, percentile (5 hazards, late century, higher warming)")
    _ax.set_title("Same county, two FEMA indexes")
    _ax.legend(title="Main reason the ranks differ", fontsize=8, markerscale=3)
    _ax.set_xlim(0, 101)
    _ax.set_ylim(0, 101)
    _fig.tight_layout()
    _fig.savefig(results / "nri_vs_fri_percentiles.png", dpi=150)
    assert np.isfinite(_x).all()
    _fig
    return


@app.cell
def _(
    by_scenario,
    chain,
    comp,
    json,
    movers,
    named_counties,
    per_hazard,
    reasons_all,
    rebuild_check,
    results,
    worked_examples,
):
    comp.to_csv(results / "county_comparison.csv", float_format="%.6g")
    movers.to_csv(results / "biggest_movers.csv", float_format="%.4g")
    named_counties.to_csv(results / "named_counties.csv", float_format="%.4g")
    per_hazard.to_csv(results / "per_hazard.csv", index=False, float_format="%.4f")
    chain.to_csv(results / "comparison_chain.csv", index=False, float_format="%.4f")
    by_scenario.to_csv(results / "by_scenario.csv", index=False, float_format="%.4f")
    rebuild_check.to_csv(results / "rebuild_check.csv", index=False, float_format="%.4f")
    worked_examples.to_csv(results / "worked_examples.csv", index=False, float_format="%.4g")
    _summary = {
        "counties_compared": len(comp),
        "spearman_nri_vs_fri_late_higher": round(float(chain["spearman"].iloc[-1]), 4),
        "top100_overlap_nri_vs_fri_late_higher": int(chain["top_100_overlap"].iloc[-1]),
        "counties_rank_shift_over_2x": int(reasons_all.sum()),
        "main_reason_counts": {k: int(v) for k, v in reasons_all.items()},
        "median_share_of_nri_risk_in_fri_hazards": round(
            float(comp["share_in_fri_hazards"].median()), 4
        ),
    }
    (results / "summary.json").write_text(json.dumps(_summary, indent=2))
    print(json.dumps(_summary, indent=2))
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Which of the two can you still get?

    Checked by hand on 2026-12-19 (see the README for links):

    - **NRI**: yes. v1.20 (December 2025) is on OpenFEMA as table, shapefile and geodatabase
      downloads, in FEMA's RAPT map, and as ArcGIS Online layers (this notebook reads one). The
      NRI web application at hazards.fema.gov is gone: every hazards.fema.gov/nri address now
      redirects to the RAPT page, and FEMA's NRI page says "the National Risk Index application
      is no longer available".
    - **FRI**: not from FEMA. Its pages redirect to RAPT with the rest of hazards.fema.gov/nri,
      and nothing on fema.gov mentions it. Working copies: FEMA's master datasheet saved in
      fulton-ring/nri-future-risk (with a replica of the map), FEMA's technical document at
      Harvard EELP, and our rebuilt county files in `fri-datasets-map/`.

    ## What didn't work, and limits

    - fema.gov answers scripted requests with HTTP 403, so the notebook can't fetch the OpenFEMA
      zip; it reads the same v1.20 table from FEMA's ArcGIS layer.
    - FEMA published no composite FRI. The five-hazard total is our construction, so call it
      "FRI projected risk, five hazards summed", not "FEMA's future risk score".
    - No Rating (multiplier 0) is carried forward at today's value. That is a choice; FEMA's tool
      showed no projection for those counties.
    - The FRI's baseline is NRI v1.19; FEMA never re-based it on v1.20. Part of every gap is that
      stale baseline, not climate.
    """)
    return


if __name__ == "__main__":
    app.run()
