import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import io
    import itertools
    import os
    import re
    import time
    import unicodedata
    from pathlib import Path

    import marimo as mo
    import pandas as pd
    import pypdfium2 as pdfium
    import requests
    from bs4 import BeautifulSoup
    from rapidfuzz import fuzz

    here = Path(mo.notebook_dir() or ".")
    cache = Path(os.environ.get("DCMW_CACHE", Path.home() / ".cache" / "datacenter-megawatt-filings"))
    results = Path(os.environ.get("DCMW_RESULTS", here / "results"))
    tracker_url = os.environ.get("DCMW_TRACKER_URL", "https://datacenterpermittracker.com/data.csv")
    cache.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    return (
        BeautifulSoup,
        Path,
        cache,
        fuzz,
        here,
        io,
        itertools,
        mo,
        pd,
        pdfium,
        re,
        requests,
        results,
        time,
        tracker_url,
        unicodedata,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Do the permit, the utility filing and the grid filing for one data center campus agree on its megawatts?

    A county votes on a permit file, a state commission on a utility's service agreement, and a grid
    operator plans wires from its own filing. Each reader sees one record. We pick campuses that show up in
    at least two kinds of public record, read the megawatt figure, date and page from each, and ask whether
    they agree, and when they don't, whether the gap comes from units, phases, dates or a real contradiction.

    Three kinds of record:

    - **permit**: county, city or state approvals of the site (zoning, incentives, development agreements,
      regional-impact filings, air permits for on-site turbines).
    - **utility**: the electric service agreement or the state commission docket around it.
    - **grid**: the grid operator or wholesale supplier (PJM planning decks, TVA board resolutions).

    We call a figure wrong only if two filings contradict each other for the same quantity.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1. How often does a permit record state megawatts at all?

    Before matching campuses, the base rate. The
    [Data Center Permit Tracker](https://datacenterpermittracker.com/) publishes every row it holds as
    `data.csv`, each linked to its agenda, docket or order. We count how many rows carry a power figure,
    and what that figure measures.
    """)
    return


@app.cell
def _(io, pd, requests, tracker_url):
    tracker_response = requests.get(tracker_url, timeout=60)
    tracker_response.raise_for_status()
    tracker = pd.read_csv(io.StringIO(tracker_response.text), dtype=str)
    us = tracker[tracker["country"] == "US"]
    has_mw = us["power_mw (MW)"].notna()
    tracker_summary = pd.DataFrame(
        {
            "US rows": [len(us)],
            "rows with MW": [int(has_mw.sum())],
            "share with MW": [f"{has_mw.mean():.1%}"],
            "rows with acreage": [int(us["acreage (acres)"].notna().sum())],
            "rows with floor area": [int(us["floor_area_sq_ft (sq ft)"].notna().sum())],
        }
    )
    mw_basis = us.loc[has_mw, "power_basis"].value_counts().rename_axis("what the MW measures").reset_index()
    tracker_summary, mw_basis
    return mw_basis, tracker, tracker_summary, us


@app.cell(hide_code=True)
def _(mo, mw_basis, tracker_summary):
    _backup = int(mw_basis.loc[mw_basis["what the MW measures"] == "Backup generation", "count"].sum())
    mo.md(f"""
    Of {tracker_summary.at[0, "US rows"]} US permit records, {tracker_summary.at[0, "rows with MW"]}
    ({tracker_summary.at[0, "share with MW"]}) state megawatts, and {_backup} of those are backup generator
    ratings from California's generator exemptions, not the campus's grid load. Acreage or floor area is
    more common. So the permit stage mostly can't disagree on megawatts: it usually doesn't state them.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2. The campuses and their figures

    `sources.csv` holds one row per figure: the campus, the kind of record, what the figure measures, the
    MW, the date, the document URL, the page and a short verbatim quote. We found these by searching
    state dockets, PJM and TVA board materials, county and city sites and press-cited primary documents,
    starting from the leads in the issue (Kentucky PSC 2026-00323, the permit tracker). `measure` is one of:

    - `full_load`: the campus's contracted or requested load at full build
    - `phase_load`: one phase or increment of that load
    - `load_range`: a stated range of load (`mw` to `mw_high`)
    - `it_load`: critical IT load (less than the gross load)
    - `onsite_generation`, `utility_supply`, `substation`: power plants or equipment, not load
    - `acres_only`, `no_mw`: the record gives no megawatts

    `by_year` is the year the record says the load is reached, where it says one.
    """)
    return


@app.cell
def _(here, pd):
    sources = pd.read_csv(here / "sources.csv", dtype={"page": "Int64"})
    allowed_kinds = {"permit", "utility", "grid"}
    allowed_measures = {
        "full_load", "phase_load", "load_range", "it_load",
        "onsite_generation", "utility_supply", "substation", "acres_only", "no_mw",
    }  # fmt: skip
    assert set(sources["kind"]) <= allowed_kinds, set(sources["kind"]) - allowed_kinds
    assert set(sources["measure"]) <= allowed_measures, set(sources["measure"]) - allowed_measures
    kinds_per_campus = sources.groupby("campus")["kind"].agg(lambda k: ", ".join(sorted(set(k))))
    campus_kinds = (
        sources.groupby("campus")["kind"].nunique().rename("kinds of record").to_frame().join(kinds_per_campus)
    ).sort_values("kinds of record", ascending=False)
    campus_kinds
    return allowed_measures, campus_kinds, sources


@app.cell(hide_code=True)
def _(campus_kinds, mo):
    _two = int((campus_kinds["kinds of record"] >= 2).sum())
    _three = int((campus_kinds["kinds of record"] >= 3).sum())
    mo.md(f"""
    **{_two} of {len(campus_kinds)} campuses** appear in at least two kinds of record, and **{_three}** in
    all three. The issue asked for 10 to 15; this is the count we could find with downloadable public
    documents (see "What didn't work" for the campuses we tried).
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3. Check every figure against its page

    A table of figures is only as good as its citations, so the notebook downloads every document and
    checks that the quote is on the cited page. PDFs are read with pypdfium2; HTML pages with
    BeautifulSoup. Both texts are normalized (Unicode NFKC, lower case, whitespace removed) because PDF
    text extraction splits lines and ligatures differently from tool to tool. A quote counts as found if
    it appears exactly, or with a fuzzy match of 90 or more (OCR'd pages).
    """)
    return


@app.cell
def _(BeautifulSoup, Path, cache, pdfium, re, requests, time, unicodedata):
    browser_headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0",
    }

    def download(url: str) -> Path | None:
        """Fetch a URL once into the cache. Some sites refuse a browser User-Agent and others require one,
        so each of up to 3 attempts tries a plain request first, then a browser one. None if all fail."""
        target = cache / re.sub(r"[^A-Za-z0-9._-]", "_", url)[-180:]
        if target.exists() and target.stat().st_size > 0:
            return target
        for attempt in range(3):
            for headers in ({}, browser_headers):
                try:
                    response = requests.get(url, headers=headers, timeout=120)
                except requests.RequestException as error:
                    print(f"{url}: {error.__class__.__name__}, attempt {attempt + 1} of 3")
                    continue
                if response.ok and response.content:
                    target.write_bytes(response.content)
                    return target
                print(f"{url}: HTTP {response.status_code}, attempt {attempt + 1} of 3")
            time.sleep(2**attempt)
        return None

    def page_text(path: Path, page: int | None) -> str:
        """Text of one PDF page (1-based), or of a whole HTML page."""
        if path.read_bytes()[:5] == b"%PDF-":
            assert page is not None, f"{path.name} is a PDF, so the row needs a page"
            document = pdfium.PdfDocument(path)
            assert 1 <= page <= len(document), f"{path.name} has {len(document)} pages, not {page}"
            return document[page - 1].get_textpage().get_text_range()
        return BeautifulSoup(path.read_bytes(), "html.parser").get_text(" ")

    def squash(text: str) -> str:
        """Normalize text for matching: NFKC (splits ligatures), straight quotes, lower case, no whitespace."""
        text = unicodedata.normalize("NFKC", text).replace("\u201c", '"').replace("\u201d", '"')
        return re.sub(r"\s+", "", text.replace("\u2019", "'").lower())

    return download, page_text, squash


@app.cell
def _(download, fuzz, page_text, pd, sources, squash):
    checks = []
    for row in sources.itertuples():
        path = download(row.url)
        if path is None:
            checks.append(("download failed", None))
            continue
        if pd.isna(row.quote):
            checks.append(("no quote to check", None))
            continue
        text = squash(page_text(path, None if pd.isna(row.page) else int(row.page)))
        quote = squash(row.quote)
        score = 100.0 if quote in text else fuzz.partial_ratio(quote, text)
        checks.append(("found" if score >= 90 else "NOT FOUND", round(score)))
    verified = sources.assign(check=[c[0] for c in checks], match_score=[c[1] for c in checks])
    verified["check"].value_counts()
    return (verified,)


@app.cell
def _(verified):
    verified.loc[verified["check"] != "found", ["campus", "kind", "url", "page", "check", "match_score"]]
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 4. Do the figures agree?

    We compare every pair of figures for a campus that come from **different kinds** of record. Only load
    figures (`full_load`, `phase_load`, `load_range`, `it_load`) can be compared; a turbine rating or
    acreage is a different quantity, so those pairs are "not comparable", not "disagree". For two load
    figures:

    - **agree**: within 2% of each other (rounding, such as 1.4 GW against 1,383 MW), or one falls inside
      the other's range
    - **phase**: they differ, and one is a phase, range or IT figure while the other is the full load
    - **date**: same measure, different number, and the records give different years for reaching it
    - **contradiction**: same measure, different number, and nothing in the records explains it

    `years` shows when an agreeing pair still differs on the year the load arrives.
    """)
    return


@app.cell
def _(itertools, pd, verified):
    load_measures = {"full_load", "phase_load", "load_range", "it_load"}

    def compare(a: pd.Series, b: pd.Series) -> str:
        if a["measure"] not in load_measures or b["measure"] not in load_measures:
            return "not comparable"
        a_low, a_high = a["mw"], a["mw_high"] if pd.notna(a["mw_high"]) else a["mw"]
        b_low, b_high = b["mw"], b["mw_high"] if pd.notna(b["mw_high"]) else b["mw"]
        if a_low <= b_high * 1.02 and b_low <= a_high * 1.02:
            return "agree"
        if a["measure"] != b["measure"]:
            return "phase"
        if pd.notna(a["by_year"]) and pd.notna(b["by_year"]) and a["by_year"] != b["by_year"]:
            return "date"
        return "contradiction"

    def describe(figure: pd.Series) -> str:
        if pd.isna(figure["mw"]):
            return f"{figure['kind']}: {figure['measure']}"
        mw = f"{figure['mw']:g}" + (f" to {figure['mw_high']:g}" if pd.notna(figure["mw_high"]) else "")
        return f"{figure['kind']}: {mw} MW {figure['measure']} ({figure['date']})"

    usable = verified[verified["check"].isin(["found", "no quote to check"])]
    pairs = []
    for campus, figures in usable.sort_values("kind").groupby("campus"):
        for (_, a), (_, b) in itertools.combinations(figures.iterrows(), 2):
            if a["kind"] == b["kind"]:
                continue
            years_differ = pd.notna(a["by_year"]) and pd.notna(b["by_year"]) and a["by_year"] != b["by_year"]
            pairs.append(
                {
                    "campus": campus,
                    "kinds": f"{a['kind']} vs {b['kind']}",
                    "figure A": describe(a),
                    "figure B": describe(b),
                    "result": compare(a, b),
                    "years": f"{a['by_year']:g} vs {b['by_year']:g}" if years_differ else "",
                }
            )
    pairs = pd.DataFrame(pairs)
    pairs
    return (pairs,)


@app.cell
def _(pairs, pd):
    order = ["agree", "phase", "date", "contradiction", "not comparable"]
    by_campus = (
        pairs.groupby("campus")["result"]
        .agg(lambda r: min(r, key=order.index))
        .rename("best pair")
        .to_frame()
        .join(pairs.groupby("campus")["result"].agg(lambda r: ", ".join(sorted(set(r)))).rename("all pair results"))
    )
    pair_counts = pairs["result"].value_counts().reindex(order, fill_value=0)
    comparable = pair_counts[["agree", "phase", "date", "contradiction"]].sum()
    agreement = pd.DataFrame(
        {
            "pairs across kinds": [len(pairs)],
            "comparable (load vs load)": [int(comparable)],
            "agree": [int(pair_counts["agree"])],
            "agreement rate of comparable pairs": [f"{pair_counts['agree'] / comparable:.0%}" if comparable else "n/a"],
            "phase": [int(pair_counts["phase"])],
            "date": [int(pair_counts["date"])],
            "contradiction": [int(pair_counts["contradiction"])],
            "not comparable": [int(pair_counts["not comparable"])],
        }
    )
    by_campus, agreement
    return agreement, by_campus


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Which pairs of records agree? The hypothesis was that the permit stage is the odd one out.
    """)
    return


@app.cell
def _(pairs, pd):
    by_kinds = pd.crosstab(pairs["kinds"], pairs["result"])
    by_kinds
    return (by_kinds,)


@app.cell
def _(agreement, by_campus, by_kinds, campus_kinds, pairs, results, tracker_summary, verified):
    verified.to_csv(results / "figures_checked.csv", index=False)
    pairs.to_csv(results / "pairs.csv", index=False)
    by_campus.join(campus_kinds).to_csv(results / "campuses.csv")
    agreement.to_csv(results / "agreement.csv", index=False)
    tracker_summary.to_csv(results / "tracker_base_rate.csv", index=False)
    print(tracker_summary.to_string(index=False))
    print(campus_kinds.to_string())
    print(verified["check"].value_counts().to_string())
    print(agreement.T.to_string(header=False))
    print(by_campus.to_string())
    print(by_kinds.to_string())
    by_kinds.to_csv(results / "pairs_by_kinds.csv")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 5. What the differences come from, and what didn't work

    Written after reading the pairs above.

    - **Utility and grid records agree on the number.** At Muskie, Salem and Falls, the grid operator's
      planning slide and the state commission record give the same megawatts. That is expected: the utility
      writes both from the same service request. They can still differ on timing: PJM shows Muskie's
      1,000 MW "by Q4 of 2028" while Kentucky Power's agreement ramps from 100 MW in October 2028 to 1,000 MW
      in October 2029, and the agreement itself was doubled from 500 MW in November 2026.
    - **Phases.** TVA approves xAI's Memphis power 150 MW at a time; MLGW and the county permit file give
      the 300 MW total. Tucson's fact sheet gives a 250 to 350 MW initial phase next to TEP's 286 MW contract,
      and 400 to 700 MW for later builds that no utility filing yet covers.
    - **Where a permit-side record states load, it is the largest figure.** Pennsylvania's December 2026
      consent orders with Amazon give projected peak demand of 1,502 MW at Salem (by 2033) and 713 MW at
      Falls (by 2029), against 1,440 MW and 600 MW in the PUC and PJM records. Salem's gap lines up with a
      later target year. Falls' 113 MW gap is the one pair nothing in the records explains.
    - **Most pairs measure different things.** Air permits rate on-site turbines (1,330 MW at Abilene
      against 1,200 MW of grid load; about 1.24 GW at Colossus 2 against a 260 MW to 1.1 GW grid range).
      Utility dockets for Meta in Louisiana and Google in Arkansas give the generation or batteries built
      to serve the campus and redact the load itself.

    What didn't work: Wisconsin and Minnesota dockets, Saline Township and Greenup County block scripted
    downloads; Boyd County minutes and Salem Township's zoning approvals are scans with no text; Georgia's
    regional-impact forms state MW but Georgia Power's load reports to the PSC redact city and county, so
    no Georgia campus could be matched. PJM slides never name the customer, so tying them to a campus
    rests on place, size and dates, and on the utility's own testimony for Muskie.
    """)
    return


if __name__ == "__main__":
    app.run()
