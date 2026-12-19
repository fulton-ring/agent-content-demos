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
    from typing import Literal

    import marimo as mo
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    import requests
    from pydantic import BaseModel

    return BaseModel, Literal, Path, date, io, json, mo, pd, plt, random, requests


@app.cell
def _(mo):
    mo.md(r"""
    # When a data center deal hides behind a code name or a shell company, do public filings still show its size before the vote?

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
def _(BaseModel, Literal):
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
            "air_permit", "utility_or_grid", "water", "econ_dev", "zoning", "building_registration", "land_record", "other"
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
    to the month and the two fall in the same month, we call it **unclear** and do not count it as before.
    Cases where no vote has happened yet are scored against today: a size public now is a size the public has
    before the vote.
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
                timing = "unclear"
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
                    "mw": f.mw,
                    "acres": f.acres,
                    "other_size": f.other_size,
                    "evidence": f.evidence,
                    "names_end_user": f.names_end_user,
                    "url": f.url,
                }
            )
    filings = pd.DataFrame(rows)
    filings["shows_mw_or_acres"] = filings["mw"].notna() | filings["acres"].notna()
    filings["timing"].value_counts().rename("filings").to_frame()
    return filings, today


@app.cell
def _(mo):
    mo.md(r"""
    ## 5. Per case: was the size visible before the vote, and how close was it?

    `pre_vote_mw` and `pre_vote_acres` are the largest figures in any filing before the vote. `later_mw` and
    `later_acres` are the size that came out later. The ratio says how much of the eventual project the early
    filings showed (1.0 means the whole thing).
    """)
    return


@app.cell
def _(cases, filings, pd):
    case_rows = []
    for cid, c in cases.items():
        f = filings[filings["id"] == cid]
        pre = f[f["timing"] == "before"]
        pre_primary = pre[pre["evidence"] == "primary"]
        first_pre = pre[pre["shows_mw_or_acres"]].sort_values("filing_date").head(1)
        pre_mw = pre["mw"].max()
        pre_acres = pre["acres"].max()
        case_rows.append(
            {
                "id": cid,
                "project": c.project,
                "vote": f"{c.key_vote.status} {c.key_vote.date or ''}".strip(),
                "filings_found": len(f),
                "any_size_before": bool(len(pre)),
                "mw_or_acres_before": bool(pre["shows_mw_or_acres"].any()),
                "mw_or_acres_before_primary": bool(pre_primary["shows_mw_or_acres"].any()),
                "first_pre_vote_source": None if first_pre.empty else first_pre["type"].iloc[0],
                "pre_vote_mw": pre_mw,
                "later_mw": c.later_size.mw,
                "pre_vote_acres": pre_acres,
                "later_acres": c.later_size.acres,
                "mw_ratio": pre_mw / c.later_size.mw if c.later_size.mw and pd.notna(pre_mw) else None,
                "acres_ratio": pre_acres / c.later_size.acres if c.later_size.acres and pd.notna(pre_acres) else None,
            }
        )
    by_case = pd.DataFrame(case_rows).sort_values("id").reset_index(drop=True)
    by_case
    return (by_case,)


@app.cell
def _(by_case, mo):
    n = len(by_case)
    held = by_case[by_case["vote"].str.startswith("held")]
    share = by_case["mw_or_acres_before"].mean()
    share_primary = by_case["mw_or_acres_before_primary"].mean()
    share_held = held["mw_or_acres_before"].mean()
    mw_before = by_case["pre_vote_mw"].notna().sum()
    ratios = by_case["mw_ratio"].dropna()
    acre_ratios = by_case["acres_ratio"].dropna()
    headline = {
        "cases": n,
        "votes_held": len(held),
        "mw_or_acres_before_vote": int(by_case["mw_or_acres_before"].sum()),
        "share_before_vote": round(float(share), 2),
        "share_before_vote_primary_record_only": round(float(share_primary), 2),
        "share_before_vote_votes_held_only": round(float(share_held), 2),
        "cases_with_mw_before_vote": int(mw_before),
        "median_pre_vote_share_of_later_mw": round(float(ratios.median()), 2) if len(ratios) else None,
        "median_pre_vote_share_of_later_acres": round(float(acre_ratios.median()), 2) if len(acre_ratios) else None,
    }
    mo.md(
        f"""
    **{headline["mw_or_acres_before_vote"]} of {n} cases ({share:.0%})** had megawatts or acres in a public filing
    before the key vote; **{share_primary:.0%}** if we count only filings we read in the record itself.
    Counting only the {len(held)} cases where the vote has happened: {share_held:.0%}.
    Megawatts specifically were public before the vote in {mw_before} of {n}.
    """
    )
    return (headline,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 6. Which kinds of filing showed the size first?

    For every case with a pre-vote size, the earliest filing that showed MW or acres. And, over all filings,
    how often each type came before the vote. This is what the checklist below is ordered by.
    """)
    return


@app.cell
def _(by_case, filings, pd):
    first_source = by_case["first_pre_vote_source"].value_counts().rename("cases where it was first")
    sized = filings[filings["shows_mw_or_acres"]]
    by_type = (
        sized.groupby("type")
        .agg(
            filings=("timing", "size"),
            before_vote=("timing", lambda s: int((s == "before").sum())),
            cases=("id", "nunique"),
            shows_mw=("mw", lambda s: int(s.notna().sum())),
        )
        .join(first_source)
        .fillna({"cases where it was first": 0})
        .sort_values(["before_vote", "filings"], ascending=False)
    )
    by_type_table = pd.DataFrame(by_type)
    by_type_table
    return (by_type_table,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 7. Timeline

    Each row is a case. Dots are filings that showed a size, placed by date relative to the key vote (0). Left of
    the line is before the vote. Cases with no vote yet are placed against today.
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
    colors = {"primary": "#1f6f8b", "news": "#e08a2c"}
    fig, ax = plt.subplots(figsize=(9, 0.35 * len(order) + 1.2))
    for y, cid in enumerate(order):
        pts = sized_rows[sized_rows["id"] == cid]
        for ev, grp in pts.groupby("evidence"):
            ax.scatter(grp["days"].clip(-730, 730), [y] * len(grp), s=28, color=colors[str(ev)], label=str(ev))
    ax.axvline(0, color="#444", lw=1)
    ax.set_yticks(range(len(order)), [cases[c].project[:48] for c in order], fontsize=7)
    ax.set_xlabel("days from key vote (clipped at ±2 years)")
    handles, labels = ax.get_legend_handles_labels()
    unique = dict(zip(labels, handles, strict=True))
    ax.legend(unique.values(), [f"{k} record" for k in unique], loc="lower right", fontsize=8)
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
def _(mo):
    mo.md(r"""
    ## 8. Checklist

    The checklist in `CHECKLIST.md` puts the filing types in the order they showed size before the vote in
    this sample (section 6), with where to look and what each one gives.
    """)
    return


if __name__ == "__main__":
    app.run()
