import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import concurrent.futures
    import hashlib
    import json
    import os
    import zipfile
    from pathlib import Path

    import duckdb
    import marimo as mo
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    import requests
    from scipy.stats import spearmanr

    return (
        Path,
        concurrent,
        duckdb,
        hashlib,
        json,
        mo,
        os,
        pd,
        plt,
        requests,
        spearmanr,
        zipfile,
    )


@app.cell
def _(mo):
    mo.md(r"""
    # Can EPA's RSEI harm scores for 2023 and later be rebuilt from public data?

    EPA's **Risk-Screening Environmental Indicators (RSEI)** turn the pounds of chemicals that
    factories report to the Toxics Release Inventory (TRI) into a *harm score*: pounds ×
    toxicity × how much reaches people × how many people live there. The last release,
    RSEI v2.3.12 (March 2024), covers TRI years up to **2022**. Per Bloomberg (via Claims
    Journal, 2026-12-11) EPA has contractor scores for 2023 and 2024 that it has not published.

    This notebook answers three questions:

    1. Are the RSEI method, toxicity weights and fate-and-transport inputs public?
    2. Are TRI releases for 2023 and later still downloadable?
    3. If we rebuild a year EPA *did* publish, how close do we get, county by county?

    If (3) is close, we apply the same method to 2023, 2024 and 2025.
    """)
    return


@app.cell
def _(Path, os):
    DATA = Path(os.environ.get("RSEI_DATA_DIR", "data"))
    RESULTS = Path(os.environ.get("RSEI_RESULTS_DIR", "results"))
    DATA.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    GAFTP = "https://gaftp.epa.gov/rsei"
    RSEI_ZIPS = {
        "v2312": f"{GAFTP}/Current_Version/V2312_RY2022/Public_Release_Data/"
        "RSEIv2312_Public_Release_Data.zip",
        "v2311": f"{GAFTP}/Older_Versions/Version2311_RY2021/Public_Release_Data/"
        "RSEIv2311_Public_Release_Data.zip",
    }
    TRI_URL = "https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/{year}_US/csv"
    TRI_YEARS = [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025]
    return DATA, GAFTP, RESULTS, RSEI_ZIPS, TRI_URL, TRI_YEARS


@app.cell
def _(mo):
    mo.md(r"""
    ## 1. Are the method and its inputs public?

    We fetch every method document EPA links from its RSEI pages, record its HTTP status, size
    and SHA-256, and ask the Internet Archive whether it holds a copy. The EPA web archive
    retires 2026-12-31, so this table is the record of what existed and what it hashed to.
    """)
    return


@app.cell
def _(GAFTP, RESULTS, hashlib, pd, requests):
    _docs = "https://www.epa.gov/system/files/documents/2024-03"
    method_sources = [
        (
            "RSEI methodology v2.3.12 (PDF)",
            f"{_docs}/rsei-methodology-document-v2312-march2024.pdf",
        ),
        ("Appendix A: toxicity", f"{_docs}/technical-appendix-a-toxicity-v2.3.12.pdf"),
        ("Appendix B: physicochemical", f"{_docs}/technical-appendix-b-pchem-v2.3.12.pdf"),
        ("Appendix C: exposure", f"{_docs}/technical-appendix-c-exposure-v2.3.12.pdf"),
        ("Appendix D: locational data", f"{_docs}/technical-appendix-d-locational-v2.3.12.pdf"),
        ("Appendix E: stack parameters", f"{_docs}/technical-appendix-e-stacks-v2.3.12.pdf"),
        (
            "Appendix F: data differences",
            f"{_docs}/technical-appendix-f-data-differences-v2.3.12.pdf",
        ),
        (
            "Toxicity weights v2.3.12 (XLSX)",
            "https://www.epa.gov/system/files/other-files/2024-03/toxicity_data_rsei_v2312.xlsx",
        ),
        (
            "Geographic microdata documentation (Aug 2024)",
            "https://www.epa.gov/system/files/documents/2024-08/"
            "rsei-documentation-geographic-microdata-august-2024.pdf",
        ),
        ("RSEI 'Ways to get results' page", "https://www.epa.gov/rsei/ways-get-rsei-results"),
        ("RSEI data dictionary page", "https://www.epa.gov/rsei/rsei-data-dictionary"),
        ("RSEI FTP: current version folder", f"{GAFTP}/Current_Version/"),
    ]
    _rows = []
    for _name, _url in method_sources:
        _resp = requests.get(_url, timeout=120)
        _wb = requests.get(
            "https://archive.org/wayback/available", params={"url": _url}, timeout=60
        )
        _snap = _wb.json().get("archived_snapshots", {}).get("closest", {}) if _wb.ok else {}
        _rows.append(
            {
                "document": _name,
                "url": _url,
                "http_status": _resp.status_code,
                "bytes": len(_resp.content),
                "sha256": hashlib.sha256(_resp.content).hexdigest() if _resp.ok else "",
                "wayback_snapshot": _snap.get("timestamp", "none found"),
            }
        )
    method_table = pd.DataFrame(_rows)
    method_table.to_csv(RESULTS / "method_sources.csv", index=False)
    method_table[["document", "http_status", "bytes", "wayback_snapshot"]]
    return (method_table,)


@app.cell
def _(mo):
    mo.md(r"""
    What the documents say (methodology v2.3.12, chapters 2 and 5):

    - **Hazard** = pounds × toxicity weight. Both are public, so hazard can be recomputed exactly.
    - **Score** = surrogate dose × toxicity weight × exposed population, computed on an 810 m grid.
      Stack and fugitive air go through **AERMOD** (a public EPA model) with each facility's stack
      height, velocity, diameter and temperature, and the nearest weather station. Water goes
      through a stream-reach model. Population comes from census blocks, extrapolated forward
      from 2010–2020 for years after 2020.
    - The per-facility inputs (location, stack parameters, weather station, stream reach) are in
      the public release's facility table, and per-cell results are in the Geographic Microdata.
      **What is not published is the pipeline that runs AERMOD for every facility and chemical.**
      Rebuilding that is a modelling project, not a spike.

    So we take a shortcut that uses EPA's own modelled results: within one RSEI version, the score
    a facility's release earns per pound of a chemical to a medium depends on its location, stack
    and the local population, which barely change from year to year. We carry EPA's last
    published **score per pound** forward and multiply by new TRI pounds. Section 3 tests whether
    that works on a year EPA did publish.
    """)
    return


@app.cell
def _(concurrent, requests):
    def download(url: str, dest, chunk_bytes: int = 8_000_000, workers: int = 16) -> None:
        """Download url to dest unless it exists. EPA's FTP gives ~120 KB/s per connection,
        so large files are fetched as parallel byte ranges."""
        if dest.exists() and dest.stat().st_size > 0:
            return
        # EPA's TRI download service answers HEAD with a 500, so a failed HEAD means a plain GET.
        head = requests.head(url, timeout=60, allow_redirects=True)
        size = int(head.headers.get("Content-Length", 0)) if head.ok else 0
        tmp = dest.with_suffix(dest.suffix + ".part")
        if size < 50_000_000 or head.headers.get("Accept-Ranges") != "bytes":
            resp = requests.get(url, timeout=900)
            resp.raise_for_status()
            tmp.write_bytes(resp.content)
            tmp.rename(dest)
            return
        ranges = [(s, min(s + chunk_bytes, size) - 1) for s in range(0, size, chunk_bytes)]

        def fetch(byte_range: tuple[int, int]) -> tuple[int, bytes]:
            for _attempt in range(5):
                try:
                    r = requests.get(
                        url,
                        headers={"Range": f"bytes={byte_range[0]}-{byte_range[1]}"},
                        timeout=300,
                    )
                except requests.RequestException:
                    continue
                if r.status_code == 206 and len(r.content) == byte_range[1] - byte_range[0] + 1:
                    return byte_range[0], r.content
            raise RuntimeError(f"range {byte_range} of {url} failed 5 times")

        with open(tmp, "wb") as f, concurrent.futures.ThreadPoolExecutor(workers) as pool:
            f.truncate(size)
            for start, content in pool.map(fetch, ranges):
                f.seek(start)
                f.write(content)
        tmp.rename(dest)

    return (download,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 2. Are TRI releases for 2023 and later still downloadable?

    We pull EPA's TRI Basic Data Files (one CSV per year, all facilities and chemicals) for
    2018–2025. 2018–2022 are needed to compute and test score-per-pound; 2023–2025 are the
    years RSEI has not scored.
    """)
    return


@app.cell
def _(DATA, TRI_URL, TRI_YEARS, download, duckdb, pd):
    con = duckdb.connect()
    _media_cols = {
        1: "5.1 - FUGITIVE AIR",
        2: "5.2 - STACK AIR",
        3: "5.3 - WATER",
        6: "POTW - TOTAL TRANSFERS",
    }
    _parts = []
    for _year in TRI_YEARS:
        _path = DATA / f"tri_{_year}.csv"
        download(TRI_URL.format(year=_year), _path)
        _header = _path.open(encoding="utf-8-sig").readline().strip().split(",")
        _col = {h.split(". ", 1)[1]: h for h in _header}
        for _media, _name in _media_cols.items():
            _parts.append(
                f"""select "{_col["YEAR"]}"::int yr, "{_col["TRIFD"]}" trifid,
                "{_col["ST"]}" st, upper("{_col["COUNTY"]}") county,
                "{_col["TRI CHEMICAL/COMPOUND ID"]}" chem_id, "{_col["UNIT OF MEASURE"]}" unit,
                {_media} media, try_cast("{_col[_name]}" as double) pounds
                from read_csv('{_path}', all_varchar=true, header=true)"""
            )
    con.execute("create table tri as " + " union all ".join(_parts))
    tri_years = con.sql(
        """select yr as year, count(distinct trifid) facilities,
           count(distinct trifid || chem_id) facility_chemicals,
           round(sum(pounds) filter (where media in (1,2)) / 1e6, 1) air_million_lb,
           round(sum(pounds) filter (where media = 3) / 1e6, 2) water_million_lb
           from tri where unit = 'Pounds' group by 1 order by 1"""
    ).df()
    tri_years
    return con, tri_years


@app.cell
def _(mo, tri_years):
    _y = tri_years.set_index("year")
    mo.md(f"""
    **Yes.** Every year downloads, including 2025, which EPA published after the Bloomberg
    story. 2024 has {_y.loc[2024, "facilities"]:,} facilities reporting
    {_y.loc[2024, "air_million_lb"]:,} million lb to air; 2025 has
    {_y.loc[2025, "facilities"]:,} facilities and {_y.loc[2025, "air_million_lb"]:,} million lb.
    What is missing is RSEI's scoring of those pounds: the RSEI FTP's current version is still
    v2.3.12, TRI years 1988–2022.
    """)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 3. Rebuild a year EPA published, and compare

    ### 3a. Load EPA's published RSEI results

    The public release has one row per *element* (a release split by score category) with its
    Score and Hazard, linked to releases (medium, pounds), submissions (facility, chemical,
    year) and facilities (county FIPS). We load v2.3.12 (years 2018–2022) and, to see how much
    EPA's own version changes move scores, v2.3.11 for 2021. We keep the four media that carry a
    score: fugitive air (1), stack air (2), direct water (3) and transfers to sewage plants (6).
    """)
    return


@app.cell
def _(DATA, RSEI_ZIPS, con, download, zipfile):
    for _version, _url in RSEI_ZIPS.items():
        _zip_path = DATA / _url.rsplit("/", 1)[1]
        download(_url, _zip_path)
        _out = DATA / f"rsei_{_version}"
        with zipfile.ZipFile(_zip_path) as _z:
            for _table in ["elements", "releases", "submissions", "facility", "chemical"]:
                _member = f"{_table}_data_rsei_{_version}.csv"
                if not (_out / _member).exists():
                    _z.extract(_member, _out)

    _years = {"v2312": "2018 and 2022", "v2311": "2021 and 2021"}
    _parts = []
    for _version in RSEI_ZIPS:
        _d = DATA / f"rsei_{_version}"
        _parts.append(
            f"""select * from (
            with el as (
              select ReleaseNumber, sum(Score) score, sum(Hazard) hazard
              from read_csv('{_d}/elements_data_rsei_{_version}.csv') group by 1),
            rel as (
              select ReleaseNumber, SubmissionNumber, Media::int media,
                     PoundsReleased::double pounds
              from read_csv('{_d}/releases_data_rsei_{_version}.csv')),
            sub as (
              select SubmissionNumber, FacilityID trifid, ChemicalNumber::int chem_num,
                     SubmissionYear::int yr
              from read_csv('{_d}/submissions_data_rsei_{_version}.csv', all_varchar=true)
              where SubmissionYear::int between {_years[_version]})
            select '{_version}' version, yr, trifid, chem_num,
                   case when media in (1,2,3,6) then media else 0 end media,
                   sum(pounds) pounds, sum(coalesce(score, 0)) score,
                   sum(coalesce(hazard, 0)) hazard
            from rel join sub using (SubmissionNumber) left join el using (ReleaseNumber)
            group by all)"""
        )
    con.execute("create table pub as " + " union all ".join(_parts))

    _d = DATA / "rsei_v2312"
    con.execute(
        f"""create table fac as
        select FacilityID trifid, lpad(FIPS, 5, '0') fips, State st, upper(County) county,
               try_cast(ChromHexPercent as double) hex
        from read_csv('{_d}/facility_data_rsei_v2312.csv', all_varchar=true)"""
    )
    con.execute(
        f"""create table chem as
        select ChemicalNumber::int chem_num, TRIChemID chem_id, Chemical chemical,
               try_cast(ITW as double) itw, try_cast(OTW as double) otw
        from read_csv('{_d}/chemical_data_rsei_v2312.csv', all_varchar=true)"""
    )
    # County lookup for facilities that first reported after 2022: most common FIPS for each
    # (state, county name) pair among facilities RSEI already placed.
    con.execute(
        """create table county_names as
        select st, county, mode(fips) fips from fac where fips is not null group by 1, 2"""
    )
    media_share = con.sql(
        """select yr as year, round(100 * sum(score) filter (where media in (1,2)) / sum(score), 1)
             air_pct,
           round(100 * sum(score) filter (where media in (3,6)) / sum(score), 1) water_potw_pct,
           round(100 * sum(score) filter (where media = 0) / sum(score), 2) other_pct,
           round(sum(score) / 1e6, 1) total_score_millions
           from pub where version = 'v2312' group by 1 order by 1"""
    ).df()
    media_share
    return (media_share,)


@app.cell
def _(mo):
    mo.md(r"""
    Air carries about 97% of the national score each year, so a rebuild lives or dies on air.
    "Other" is off-site incineration (scored at the incinerator, about 0.2%), which we leave out.

    A county's score here is the sum over facilities **located in** the county, the same way
    EasyRSEI's county view attributes it. That is not the same as harm to people *living* in the
    county, since plumes and rivers cross county lines; the Geographic Microdata does that.

    ### 3b. Hazard: exact recomputation from TRI and the toxicity weights

    Hazard needs no modelling, so it should match closely. Hazard = pounds × toxicity weight
    (inhalation for air, oral for water), with one documented exception: for chromium only the
    hexavalent share is scored, using a per-facility fraction from EPA's National Emissions
    Inventory that is in the public facility table (default 34%).

    We put every TRI row and every published RSEI row on the same footing (county, weight,
    chromium fraction, hazard), then compare TRI 2022 air hazard with EPA's published 2022 air
    hazard by county.
    """)
    return


@app.cell
def _(con):
    _weight = """(case when media in (1, 2) then chem.itw else chem.otw end)
        * (case when chem.chem_num in (152, 153) then coalesce(fac.hex, 0.34) else 1 end)"""
    # TRI rows: county is RSEI's FIPS for the facility, else the FIPS of its state + county name.
    # Dioxins are the only rows TRI reports in grams; EPA's public release carries them at zero
    # pounds and zero score, so we leave them out too.
    con.execute(
        f"""create view tri_placed as
        select t.yr, t.trifid, chem.chem_num, chem.chemical, t.media, t.unit, t.pounds,
               coalesce(fac.fips, cn.fips) fips, t.pounds * {_weight} hz
        from tri t join chem using (chem_id)
        left join fac using (trifid)
        left join county_names cn on cn.st = t.st and cn.county = t.county
        where t.pounds > 0 and t.unit = 'Pounds'"""
    )
    con.execute(
        f"""create view pub_placed as
        select p.*, fac.fips, p.pounds * {_weight} hz
        from pub p join chem using (chem_num) left join fac using (trifid)
        where p.media > 0"""
    )
    return


@app.cell
def _(con, pd, spearmanr):
    def compare(rebuilt: pd.Series, published: pd.Series) -> dict:
        """Agreement between two county series (index = FIPS)."""
        both = pd.concat({"rebuilt": rebuilt, "published": published}, axis=1).fillna(0)
        both = both[(both.rebuilt > 0) | (both.published > 0)]
        scored = both[both.published > 0]
        pct_err = (scored.rebuilt - scored.published).abs() / scored.published
        top_pub = set(both.published.nlargest(100).index)
        top_reb = set(both.rebuilt.nlargest(100).index)
        return {
            "counties": len(both),
            "national_total_ratio": round(both.rebuilt.sum() / both.published.sum(), 3),
            "spearman_rank": round(float(spearmanr(both.rebuilt, both.published).statistic), 3),
            "median_abs_pct_error": round(100 * pct_err.median(), 1),
            "pct_within_10pct": round(100 * (pct_err <= 0.10).mean(), 1),
            "pct_within_25pct": round(100 * (pct_err <= 0.25).mean(), 1),
            "top100_overlap": len(top_pub & top_reb),
        }

    _hz = con.sql(
        """select fips, sum(hz) hazard from tri_placed
        where yr = 2022 and media in (1, 2) group by 1"""
    ).df()
    _pub_hz = con.sql(
        """select fips, sum(hazard) hazard from pub_placed
        where version = 'v2312' and yr = 2022 and media in (1, 2) group by 1"""
    ).df()
    hazard_match = compare(_hz.set_index("fips").hazard, _pub_hz.set_index("fips").hazard)
    pd.DataFrame([hazard_match], index=["2022 air hazard"])
    return compare, hazard_match


@app.cell
def _(mo):
    mo.md(r"""
    ### 3c. Score: carry EPA's modelled exposure forward

    Score ÷ hazard is, roughly, how many people a pound-of-toxicity from this facility reaches:
    it depends on the facility's location, stack and neighbours, not on the chemical. So:

    1. **Facility history.** If the facility reported this chemical to this medium in one of the
       base years, use EPA's score per pound from the most recent one × this year's pounds.
    2. **Facility exposure.** Otherwise use the facility's own score ÷ hazard for that medium
       across its other chemicals × this row's hazard.
    3. **County, then national exposure.** For facilities with no scored history at all.

    **The test.** To predict 2024 from 2022 we skip one year, so the honest backtest skips one
    year too: base years 2018–2020 → predict 2022 from TRI 2022 pounds, then compare with EPA's
    published 2022. We also run the one-year version (2019–2021 → 2022).
    """)
    return


@app.cell
def _(con, pd):
    def rebuild(target_year: int, base_years: tuple[int, int]) -> pd.DataFrame:
        """Predicted score for every TRI row of target_year, with the ratio level used."""
        lo, hi = base_years
        return con.sql(
            f"""
            with base as (
              select * from pub_placed
              where version = 'v2312' and yr between {lo} and {hi} and pounds > 0),
            history as (
              select trifid, chem_num, media, arg_max(score / pounds, yr) per_lb
              from base group by all),
            facility as (
              select trifid, media, sum(score) / sum(hz) per_hz
              from base where hz > 0 group by all),
            county as (
              select fips, media, sum(score) / sum(hz) per_hz from base where hz > 0 group by all),
            nation as (
              select media, sum(score) / sum(hz) per_hz from base where hz > 0 group by all)
            select t.trifid, t.chemical, t.media, t.pounds, t.fips,
              case when h.per_lb is not null then 'facility history'
                   when f.per_hz is not null then 'facility exposure'
                   when c.per_hz is not null then 'county exposure'
                   else 'national exposure' end as level,
              coalesce(t.pounds * h.per_lb, t.hz * f.per_hz, t.hz * c.per_hz,
                       t.hz * n.per_hz, 0) score
            from tri_placed t
            left join history h using (trifid, chem_num, media)
            left join facility f using (trifid, media)
            left join county c using (fips, media)
            left join nation n using (media)
            where t.yr = {target_year}"""
        ).df()

    def published_county(version: str, year: int) -> pd.Series:
        return (
            con.sql(
                f"""select fips, sum(score) score from pub_placed
                where version = '{version}' and yr = {year} group by 1"""
            )
            .df()
            .set_index("fips")
            .score
        )

    return published_county, rebuild


@app.cell
def _(compare, pd, published_county, rebuild):
    _pub22 = published_county("v2312", 2022)
    backtest_rows = {}
    backtest_frames = {}
    for _label, _base in [
        ("skip one year (2018–20 → 2022)", (2018, 2020)),
        ("adjacent year (2019–21 → 2022)", (2019, 2021)),
    ]:
        _rows = rebuild(2022, _base)
        backtest_frames[_label] = _rows
        backtest_rows[_label] = compare(_rows.groupby("fips").score.sum(), _pub22)
    # EPA's own noise floor: the same TRI year scored by two consecutive RSEI versions.
    backtest_rows["EPA v2.3.11 vs v2.3.12, 2021"] = compare(
        published_county("v2311", 2021), published_county("v2312", 2021)
    )
    backtest = pd.DataFrame(backtest_rows).T
    backtest
    return backtest, backtest_frames


@app.cell
def _(backtest_frames, pd):
    _frames = []
    for _label, _rows in backtest_frames.items():
        _share = _rows.groupby("level").agg(rows=("score", "size"), score=("score", "sum"))
        _share["pct_of_rebuilt_score"] = (100 * _share.score / _share.score.sum()).round(2)
        _share["backtest"] = _label
        _frames.append(_share.reset_index())
    coverage = pd.concat(_frames)[["backtest", "level", "rows", "pct_of_rebuilt_score"]]
    coverage
    return (coverage,)


@app.cell
def _(RESULTS, backtest_frames, plt, published_county):
    _pub = published_county("v2312", 2022)
    _reb = backtest_frames["skip one year (2018–20 → 2022)"].groupby("fips").score.sum()
    _both = _pub.to_frame("published").join(_reb.rename("rebuilt"), how="inner")
    _both = _both[(_both.published > 0) & (_both.rebuilt > 0)]
    _fig, _ax = plt.subplots(figsize=(6, 6))
    _ax.scatter(_both.published, _both.rebuilt, s=6, alpha=0.4)
    _lim = [_both.min().min(), _both.max().max()]
    _ax.plot(_lim, _lim, color="black", lw=0.8)
    _ax.set(
        xscale="log",
        yscale="log",
        xlabel="EPA published 2022 county RSEI score",
        ylabel="Rebuilt from RSEI 2018–2020 × TRI 2022 pounds",
        title="Backtest: 2022 county scores, rebuilt vs published",
    )
    _fig.tight_layout()
    _fig.savefig(RESULTS / "backtest_2022_scatter.png", dpi=150)
    _fig
    return


@app.cell
def _(backtest, coverage, hazard_match, mo):
    _skip = backtest.loc["skip one year (2018–20 → 2022)"]
    _noise = backtest.loc["EPA v2.3.11 vs v2.3.12, 2021"]
    _hist = coverage[
        (coverage.backtest == "skip one year (2018–20 → 2022)")
        & (coverage.level == "facility history")
    ].pct_of_rebuilt_score.iloc[0]
    mo.md(f"""
    **Result.** Hazard, which needs no modelling, matches with rank correlation
    {hazard_match["spearman_rank"]} and median county error {hazard_match["median_abs_pct_error"]}%.
    The score rebuilt with a one-year gap ranks counties with Spearman
    {_skip["spearman_rank"]}, puts {_skip["pct_within_25pct"]}% of counties within ±25% of EPA's
    number (median error {_skip["median_abs_pct_error"]}%), gets
    {_skip["top100_overlap"]} of EPA's top 100 counties, and lands the national total at
    {_skip["national_total_ratio"]}× EPA's. {_hist}% of the rebuilt score comes from a facility's
    own history; the rest from county or national averages.

    For scale, EPA's own two versions scoring the same year (2021) agree with Spearman
    {_noise["spearman_rank"]} and median county difference {_noise["median_abs_pct_error"]}%:
    a methodology update moves county scores by about that much.
    """)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 4. Rebuild 2023, 2024 and 2025

    Same method, base years 2020–2022 (the last three EPA scored).
    """)
    return


@app.cell
def _(RESULTS, con, pd, published_county, rebuild):
    _pub22 = published_county("v2312", 2022).rename("published_2022")
    _cols = [_pub22]
    _levels = []
    for _year in (2023, 2024, 2025):
        _rows = rebuild(_year, (2020, 2022))
        _by_county = _rows.groupby("fips").score.sum()
        _cols.append(_by_county.rename(f"rebuilt_{_year}"))
        _lv = _rows.groupby("level").score.sum()
        _levels.append((100 * _lv / _lv.sum()).round(2).rename(_year))
        if _year == 2024:
            # How much of each county's 2024 score is estimated rather than carried forward.
            _estimated = _rows[_rows.level != "facility history"].groupby("fips").score.sum()
            _cols.append((100 * _estimated / _by_county).round(0).rename("pct_estimated_2024"))
            _rows.groupby(["fips", "chemical", "level"]).score.sum().reset_index().sort_values(
                "score", ascending=False
            ).head(50).to_csv(RESULTS / "top_county_chemicals_2024.csv", index=False)
    county_scores = pd.concat(_cols, axis=1).fillna(0)
    _names = con.sql("select fips, any_value(county) county, any_value(st) st from fac group by 1")
    county_scores = _names.df().set_index("fips").join(county_scores, how="right")
    county_scores.index.name = "fips"
    county_scores.round(1).sort_values("rebuilt_2024", ascending=False).to_csv(
        RESULTS / "county_scores_2022_2025.csv"
    )
    rebuild_levels = pd.concat(_levels, axis=1)
    national = (
        county_scores[["published_2022", "rebuilt_2023", "rebuilt_2024", "rebuilt_2025"]]
        .sum()
        .div(1e6)
        .round(1)
    )
    national.rename("national score, millions")
    return county_scores, national, rebuild_levels


@app.cell
def _(county_scores):
    county_scores.sort_values("rebuilt_2024", ascending=False).head(15).round(0)
    return


@app.cell
def _(county_scores, mo, national, rebuild_levels):
    _new = county_scores[(county_scores.published_2022 == 0) & (county_scores.rebuilt_2024 > 0)]
    mo.md(f"""
    National score (four media, facility counties): published 2022
    {national["published_2022"]:,}M; rebuilt 2023 {national["rebuilt_2023"]:,}M, 2024
    {national["rebuilt_2024"]:,}M, 2025 {national["rebuilt_2025"]:,}M.
    {len(_new)} counties have a 2024 score but none in 2022. In the table above,
    `pct_estimated_2024` is the share of a county's 2024 score that comes from fallback ratios
    rather than the facility's own history: the big jumps (mostly chromium) sit there, and are
    the rows to check against the facility's TRI filing before quoting. Share of rebuilt score by
    ratio level:
    """)
    return


@app.cell
def _(rebuild_levels):
    rebuild_levels
    return


@app.cell
def _(RESULTS, backtest, hazard_match, json, method_table, national, rebuild_levels, tri_years):
    summary = {
        "method_documents_ok": int((method_table.http_status == 200).sum()),
        "method_documents_total": len(method_table),
        "tri_facilities": tri_years.set_index("year").facilities.to_dict(),
        "hazard_2022": hazard_match,
        "backtest": backtest.to_dict(orient="index"),
        "national_score_millions": national.to_dict(),
        "rebuild_levels_pct": rebuild_levels.to_dict(),
    }
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 5. What this does and doesn't show

    - **It is a carry-forward, not a re-run of RSEI.** A facility's score per pound only changes
      here if it reports a new chemical or medium. Real changes EPA would capture (a new stack,
      a weather station swap, updated toxicity weights, 2023+ population) are not in it.
    - **New facilities get averaged ratios.** Their location is not modelled at all; they get
      the average for the chemical in their county or the nation.
    - **County = where the facility is**, not where the exposed people live.
    - **Off-site incineration (~0.2%) is left out**, and so are dioxins (reported in grams),
      which EPA's public release also scores at zero.
    - **TRI data gets revised.** The 2022 test uses today's TRI file, which includes revisions
      filed after EPA froze RSEI v2.3.12, so part of the backtest error is data revisions.
    """)
    return


if __name__ == "__main__":
    app.run()
