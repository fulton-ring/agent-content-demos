import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import io
    import json
    import random
    from datetime import date
    from pathlib import Path

    import marimo as mo
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    import requests
    from pydantic import BaseModel

    return BaseModel, Path, date, io, json, mo, pd, plt, random, requests


@app.cell
def _(mo):
    mo.md(r"""
    # Hidden data center deals: do public filings show the size before the vote?

    Developers often bring data centers to a county under a code name ("Project Louie"), a new LLC ("Woodland
    Caribou LLC") or several small filings in place of one big one. The question here is whether a resident or
    reporter could still have learned **how big** the project was, in megawatts or acres, from some other
    public filing **before** the first local vote that committed to it.

    The case list is the [MaxIntel Data Center Secrecy Tracker](https://maxintel.org/data-center-secrecy-tracker-2026.html)
    (CC BY 4.0). For a random sample of its cases we collected every filing we could find that gave a size,
    with its date, and compared those dates with the date of the key vote.
    """)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 1. The tracker

    The notebook downloads the tracker's CSV each run, so it always reads the published table. When this was
    built (19 December 2026) it had 49 rows, five more than the 44 the proposal counted.
    """)
    return


@app.cell
def _(io, pd, requests):
    tracker_url = "https://maxintel.org/data-center-secrecy-tracker-2026.csv"
    response = requests.get(tracker_url, timeout=60)
    response.raise_for_status()
    tracker = pd.read_csv(io.StringIO(response.text), dtype={"id": int})
    assert {"id", "tactic", "state", "place", "company"} <= set(tracker.columns), "tracker columns changed"
    tracker["tactic"].value_counts().rename("cases").to_frame()
    return (tracker,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 2. The sample

    Twelve rows are not about one local project (a congressional letter, a statewide survey, NDAs across several
    cities), so they have no single vote to time against. We drop them, then draw 20 of the rest with a fixed
    seed so the sample is not hand-picked toward cases with good records.
    """)
    return


@app.cell
def _(pd, random, tracker):
    not_one_project = {
        213: "congressional letters, nationwide",
        95: "congressional letters, nationwide",
        168: "company pledge, nationwide",
        73: "congressional inquiry, nationwide",
        103: "ERCOT statewide survey",
        71: "Virginia statewide study",
        32: "eight Minnesota cities",
        72: "five Wisconsin communities",
        30: "six Oklahoma cities",
        37: "three South Carolina counties",
        69: "two Arkansas projects in one row",
        212: "county NDA policy, no project",
    }
    eligible = sorted(int(i) for i in tracker["id"] if int(i) not in not_one_project)
    sample_ids = sorted(random.Random(345).sample(eligible, 20))
    sample = tracker[tracker["id"].isin(sample_ids)][["id", "tactic", "state", "place", "company"]]
    print(f"{len(eligible)} single-project cases; sampled {len(sample_ids)}: {sample_ids}")
    pd.DataFrame(sample).reset_index(drop=True)
    return (sample_ids,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 3. The filings we found

    For each sampled case, `research/case_<id>.json` records:

    - the **key vote**: the first vote by a public body that committed to the project and that residents could
      speak to (rezoning, annexation, tax abatement, development agreement, revenue bonds);
    - every **filing** we found that gave a size (air permit, utility or grid filing, water, economic-development
      record, zoning application, Texas building registration, land record), with its date, the size it shows,
      a link, a quote, and whether we read the record itself (`primary`) or a news report of it (`news`);
    - the **later size**, the best public figure now;
    - what we searched and did not find.

    The files were filled by hand from web research (by Claude research agents, then checked); they are the data
    this notebook scores. We check every file against one schema so a typo fails loudly.
    """)
    return


@app.cell
def _(BaseModel):
    from typing import Literal

    class KeyVote(BaseModel):
        status: Literal["held", "scheduled", "none"]
        date: str | None
        date_precision: Literal["day", "month", "year"] | None = None
        body: str | None = None
        action: str | None = None
        url: str | None = None

    class LaterSize(BaseModel):
        mw: float | None = None
        acres: float | None = None
        as_of: str | None = None
        url: str | None = None
        note: str | None = None

    class Filing(BaseModel):
        type: Literal[
            "air_permit",
            "utility_or_grid",
            "water",
            "econ_dev",
            "zoning",
            "building_registration",
            "land_record",
            "other",
        ]
        agency: str
        date: str | None
        date_precision: Literal["day", "month", "year"] | None = None
        date_basis: str | None = None
        mw: float | None = None
        acres: float | None = None
        other_size: str | None = None
        names_end_user: bool | None = None
        filer_name: str | None = None
        evidence: Literal["primary", "news"]
        access: Literal["posted", "company", "records_request", "news_only"]
        mw_kind: Literal["load", "backup_generators", "onsite_generation", "grid_capacity", "other"] | None = None
        url: str
        quote: str | None = None

    class Case(BaseModel):
        id: int
        project: str
        key_vote: KeyVote
        later_size: LaterSize
        filings: list[Filing]
        searched_without_result: list[str] = []
        notes: str | None = None

    return (Case,)


@app.cell
def _(Case, Path, json, sample_ids):
    research_dir = Path(__file__).parent / "research"
    cases = {
        c.id: c
        for c in (Case.model_validate(json.loads(p.read_text())) for p in sorted(research_dir.glob("case_*.json")))
    }
    missing = sorted(set(sample_ids) - set(cases))
    assert not missing, f"no research file for sampled cases {missing}"
    print(f"{len(cases)} case files, {sum(len(c.filings) for c in cases.values())} filings")
    return (cases,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 4. Was each filing public before the vote?

    A filing counts as **before** only if its date is earlier than the vote date. When either date is known only
    to the month and the two overlap, or the filing is dated the day of the vote, it is **same day or unclear**
    and does not count. Cases where no vote has happened yet are scored against today (19 December 2026).

    "Existed" is not the same as "findable", so every filing is also tagged by how a resident could have reached it:

    - `posted`: a public body published it (permit database, public notice, agenda packet, state registry);
    - `company`: the developer's own press release, website, SEC filing or presentation at a public meeting;
    - `records_request`: it existed, but only came out through a public-records request;
    - `news_only`: we found only a news account of it.

    MW are tagged too: `load` (utility, IT or peak demand) is compared with the later load; backup generators and
    on-site power plants are counted as "some MW figure" but not as the load.
    """)
    return


@app.cell
def _(cases, date, pd):
    today = date(2026, 12, 19).isoformat()

    def to_period(day: str | None, precision: str | None) -> tuple[str, str] | None:
        if day is None:
            return None
        if precision == "year":
            return day[:4] + "-01-01", day[:4] + "-12-31"
        if precision == "month":
            return day[:7] + "-01", day[:7] + "-31"
        return day, day

    rows = []
    for case in cases.values():
        vote = case.key_vote
        vote_span = to_period(vote.date, vote.date_precision) if vote.status == "held" else (today, today)
        for f in case.filings:
            span = to_period(f.date, f.date_precision)
            if span is None or vote_span is None:
                timing = "same day or unclear"
            elif span[1] < vote_span[0]:
                timing = "before"
            elif span[0] > vote_span[1]:
                timing = "after"
            else:
                timing = "same day or unclear"
            rows.append(
                {
                    "id": case.id,
                    "project": case.project,
                    "vote_status": vote.status,
                    "vote_date": vote.date,
                    "type": f.type,
                    "agency": f.agency,
                    "filing_date": f.date,
                    "timing": timing,
                    "access": f.access,
                    "evidence": f.evidence,
                    "mw": f.mw,
                    "mw_kind": f.mw_kind,
                    "acres": f.acres,
                    "other_size": f.other_size,
                    "url": f.url,
                }
            )
    filings = pd.DataFrame(rows)
    filings["shows_mw_or_acres"] = filings["mw"].notna() | filings["acres"].notna()
    filings["open"] = filings["access"].isin(["posted", "company"])
    pd.crosstab(filings["timing"], filings["access"], margins=True)
    return filings, today


@app.cell
def _(mo):
    mo.md(r"""
    ## 5. Per case: was the size visible before the vote, and how much of it?

    Three levels, from strictest to loosest:

    - **posted**: a record published by a public body showed MW or acres before the vote;
    - **open**: posted, or the developer itself said it publicly;
    - **any**: also counting records that existed but came out only through a records request, or only in news.

    `pre_vote_load_mw` and `pre_vote_acres` are the largest open figures before the vote; the ratios compare them
    with the size that came out later (1.0 means the whole project was visible).
    """)
    return


@app.cell
def _(cases, filings, pd):
    case_rows = []
    for _cid, c in cases.items():
        _f = filings[(filings["id"] == _cid) & filings["shows_mw_or_acres"]]
        pre = _f[_f["timing"] == "before"]
        pre_open = pre[pre["open"]]
        pre_posted = pre[pre["access"] == "posted"]
        first_open = pre_open.sort_values("filing_date").head(1)
        load_mw = pre_open.loc[pre_open["mw_kind"] == "load", "mw"].max()
        acres = pre_open["acres"].max()
        later_mw, later_acres = c.later_size.mw, c.later_size.acres
        case_rows.append(
            {
                "id": _cid,
                "project": c.project,
                "vote": f"{c.key_vote.status} {c.key_vote.date or ''}".strip(),
                "posted_before": not pre_posted.empty,
                "open_before": not pre_open.empty,
                "any_before": not pre.empty,
                "open_mw_before": bool(pre_open["mw"].notna().any()),
                "first_open_source": None if first_open.empty else first_open["type"].iloc[0],
                "lead_days": (
                    (pd.Timestamp(c.key_vote.date) - pd.Timestamp(first_open["filing_date"].iloc[0])).days
                    if c.key_vote.status == "held" and c.key_vote.date and not first_open.empty
                    else None
                ),
                "pre_vote_load_mw": load_mw,
                "later_mw": later_mw,
                "pre_vote_acres": acres,
                "later_acres": later_acres,
                "mw_ratio": round(load_mw / later_mw, 2) if later_mw and pd.notna(load_mw) else None,
                "acres_ratio": round(acres / later_acres, 2) if later_acres and pd.notna(acres) else None,
            }
        )
    by_case = pd.DataFrame(case_rows).sort_values("id").reset_index(drop=True)
    by_case
    return (by_case,)


@app.cell
def _(by_case, mo):
    held = by_case[by_case["vote"].str.startswith("held")]
    pending = by_case[~by_case["vote"].str.startswith("held")]

    def count(frame, col: str) -> str:
        return f"{int(frame[col].sum())} of {len(frame)}"

    headline = {
        "cases": len(by_case),
        "votes_held": len(held),
        "held_posted_before": int(held["posted_before"].sum()),
        "held_open_before": int(held["open_before"].sum()),
        "held_any_before": int(held["any_before"].sum()),
        "held_open_mw_before": int(held["open_mw_before"].sum()),
        "held_open_load_mw_before": int(held["pre_vote_load_mw"].notna().sum()),
        "held_median_acres_ratio": float(held["acres_ratio"].dropna().median()),
        "held_median_mw_ratio": float(held["mw_ratio"].dropna().median()),
        "held_median_lead_days": float(held["lead_days"].dropna().median()),
        "pending_open_now": int(pending["open_before"].sum()),
        "pending": len(pending),
    }
    mo.md(
        f"""
    **Where the vote has happened ({len(held)} cases)**

    - a posted public record showed MW or acres before the vote in **{count(held, "posted_before")}**;
    - counting the developer's own statements too: **{count(held, "open_before")}**;
    - megawatts of any kind, openly, before the vote: **{count(held, "open_mw_before")}**; the load in MW:
      **{headline["held_open_load_mw_before"]} of {len(held)}**;
    - median lead time from the first open size record to the vote: **{headline["held_median_lead_days"]:.0f} days**;
    - where acres were visible, the median early figure was **{headline["held_median_acres_ratio"]:.0%}** of the
      acreage that came out later.

    **Where no vote has happened yet ({len(pending)} cases)**, an open record shows the size today in
    {count(pending, "open_before")}.
    """
    )
    return (headline,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 6. Which kinds of filing showed the size?

    Over all filings that gave MW or acres, how many of each type came before the vote, and how often each type
    was the first open record of size in a case. This is the order the checklist uses.
    """)
    return


@app.cell
def _(by_case, filings, pd):
    first_source = by_case["first_open_source"].value_counts().rename("first_open_record_in_cases")
    sized = filings[filings["shows_mw_or_acres"]]
    by_type = (
        sized.groupby("type")
        .agg(
            filings=("timing", "size"),
            cases=("id", "nunique"),
            before_vote=("timing", lambda s: int((s == "before").sum())),
            with_mw=("mw", lambda s: int(s.notna().sum())),
            records_request_only=("access", lambda s: int((s == "records_request").sum())),
        )
        .join(first_source)
        .fillna({"first_open_record_in_cases": 0})
        .astype({"first_open_record_in_cases": int})
        .sort_values(["first_open_record_in_cases", "before_vote"], ascending=False)
    )
    by_type_table = pd.DataFrame(by_type)
    by_type_table
    return (by_type_table,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 7. Timeline

    Each row is a case. Dots are filings that showed MW or acres, placed by date relative to the key vote (0), colored
    by how a resident could reach them. Left of the line is before the vote. Cases with no vote yet are placed
    against today, so all their dots fall left of the line.
    """)
    return


@app.cell
def _(Path, cases, filings, pd, plt, today):
    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    sized_rows = filings[filings["shows_mw_or_acres"] & filings["filing_date"].notna()].copy()
    vote_dates = {
        cid: pd.Timestamp(c.key_vote.date if c.key_vote.status == "held" and c.key_vote.date else today)
        for cid, c in cases.items()
    }
    sized_rows["days"] = [
        (pd.Timestamp(d) - vote_dates[i]).days for i, d in zip(sized_rows["id"], sized_rows["filing_date"], strict=True)
    ]
    order = sorted(cases)
    colors = {"posted": "#1f6f8b", "company": "#5aa469", "records_request": "#e08a2c", "news_only": "#9a9a9a"}
    fig, ax = plt.subplots(figsize=(9, 0.35 * len(order) + 1.2))
    for y, _cid in enumerate(order):
        pts = sized_rows[sized_rows["id"] == _cid]
        for ev, grp in pts.groupby("access"):
            ax.scatter(grp["days"].clip(-730, 730), [y] * len(grp), s=28, color=colors[str(ev)], label=str(ev))
    ax.axvline(0, color="#444", lw=1)
    ax.set_yticks(range(len(order)), [f"#{c} {cases[c].project[:44]}" for c in order], fontsize=7)
    ax.set_xlabel("days from key vote (clipped at ±2 years)")
    handles, labels = ax.get_legend_handles_labels()
    unique = dict(zip(labels, handles, strict=True))
    ax.legend(unique.values(), list(unique), loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=4, fontsize=8)
    ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(out_dir / "timeline.png", dpi=150)
    fig
    return (out_dir,)


@app.cell
def _(by_case, by_type_table, filings, headline, json, out_dir):
    by_case.to_csv(out_dir / "cases.csv", index=False)
    filings.to_csv(out_dir / "filings.csv", index=False)
    by_type_table.to_csv(out_dir / "by_filing_type.csv")
    (out_dir / "headline.json").write_text(json.dumps(headline, indent=2) + "\n")
    print(json.dumps(headline, indent=2))
    return


@app.cell
def _(by_case, mo):
    none_before = by_case[by_case["vote"].str.startswith("held") & ~by_case["open_before"]]
    mo.md(
        f"""
    ## 8. The cases where nothing showed before the vote

    {len(none_before)} held votes had no open size record before them: {", ".join(f"#{i}" for i in none_before["id"])}.
    The reasons differ:

    - **#67 Haskell County, TX** and **#68 Shackelford County, TX**: the abatement hearing was the first public
      step. #67 had a state building registration four weeks before ($350M, 280,000 sq ft, no MW or acres);
      #68's on-site gas plant registration (709 MW) is dated only to the month of the vote.
    - **#114 Douglas, GA**: the agreements were signed by email poll before the meeting that ratified them, and the
      attachments were not posted.
    - **#127 Putnam County, WV**: the decision was a state certification under HB 2014, with no hearing and a
      confidential petition.
    - **#182 Marengo and Hale counties, AL**: officials gave the first figure (3,100 acres) at the voting meeting.
    """
    )
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 9. What didn't work, and what to be careful with

    - **"Size visible" is generous.** In three of the nine cases the pre-vote record gave acres but not what would
      be built: Farmington (#33) annexed school land with no stated use; Temple (#64) created a reinvestment zone
      for "Polmer LLC"; Botetourt (#123) rezoned 63 "speculative" acres, 20% of the later site.
    - **MW before the vote is rare.** Only four held votes had any open MW figure before them, and one of those
      (#70) was the developer's press release, which hid the location.
    - **Some records were out of reach** for us: Louisiana's and Texas's environmental document systems, the Texas
      Comptroller's abatement database and the Port of Walla Walla's packets blocked automated access. Those
      filings are taken from news accounts and tagged `news`.
    - **The key vote is a judgement call.** For #33 we used the annexation, not the later rezoning; for #70 the
      sub-district vote, not the later PILOT. Each case file's notes give the alternative.
    - **The tracker needed correcting.** Its row dates are often article dates, not votes (#70, #211); #34's first
      rezoning was 391 acres, not about 550; #67 merges two campuses; #35's company was announced with the mayor
      four months after the vote, not found only through records.
    - **One research pass.** Each case was researched once (by a Claude research agent), then tagged and spot-checked
      by hand. Quotes and links are in the case files so any row can be re-checked.
    - **Small sample from a news-driven list.** 20 cases drawn from 37; the tracker over-represents cases that
      became news.
    """)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 10. Checklist

    `CHECKLIST.md` turns section 6 into steps a resident or reporter can follow before a vote, in the order the
    filing types showed size in this sample.
    """)
    return


if __name__ == "__main__":
    app.run()
