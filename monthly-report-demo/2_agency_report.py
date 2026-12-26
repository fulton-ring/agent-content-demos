import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _():
    import marimo as mo

    mo.md(r"""
    # Sample-data case: a marketing agency's monthly client report

    Issue [#372](https://github.com/fulton-ring/agent-content-demos/issues/372). Most companies have no public data
    about their own operations. An agency's client report is the common example: each month someone exports Google
    Analytics 4, Google Ads and Meta Ads, pastes them into a deck, and writes what changed.

    So here the data is **synthetic and labeled as such**: a made-up home-services company, "Example Home Services",
    and six months of made-up daily exports. The files have the column names of the real exports (GA4 Data API
    dimensions and metrics, the Google Ads campaign report, the Meta Ads Manager export), so the code that reads them
    is the code that would read a real client's files.

    Synthetic data gives us what public data can't: an answer key. Three things are planted in November, and the
    report should find them without being told:

    1. A **tracking gap**: GA4 records no leads on November 18 to 20, while both ad platforms keep reporting them.
    2. **Meta over-claims**: Meta counts about 1.45 leads for every lead GA4 credits to Meta traffic (Meta also
       counts view-through conversions).
    3. A **real change**: the agency raised the "Search - Services" budget 30% in November and its conversion rate
       fell from 6% to 4.5%, so Google's cost per lead rose.
    """)
    return (mo,)


@app.cell
def _():
    import json
    import os
    import time
    from pathlib import Path

    import duckdb
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd

    from report import Metric, chart_img, draft_summaries, render_page, unknown_metric_ids, unsupported_numbers

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("REPORT_OUTPUT_DIR", HERE / "output"))
    DATA = OUT / "sample-exports"
    DATA.mkdir(parents=True, exist_ok=True)
    MONTH, PRIOR = pd.Period("2026-11", freq="M"), pd.Period("2026-10", freq="M")
    t_start = time.time()
    return (
        DATA,
        MONTH,
        Metric,
        OUT,
        PRIOR,
        chart_img,
        draft_summaries,
        duckdb,
        json,
        np,
        pd,
        plt,
        render_page,
        t_start,
        time,
        unknown_metric_ids,
        unsupported_numbers,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The sample exports

    Generated with a fixed seed, so every run writes the same files to `output/sample-exports/`. Daily figures
    follow a weekday pattern with random noise. The planted events are written to `answer-key.json` next to them.
    """)
    return


@app.cell
def _(DATA, json, np, pd):
    rng = np.random.default_rng(372)
    days = pd.date_range("2026-06-01", "2026-11-30", freq="D")
    november = days >= "2026-11-01"
    weekday = np.where(days.dayofweek < 5, 1.0, 0.7)
    GAP = pd.to_datetime(["2026-11-18", "2026-11-19", "2026-11-20"])
    META_OVERCLAIM = 1.45

    _google = []
    # campaign: (daily impressions, CTR, CPC $, conversion rate before, conversion rate in November, Nov budget x)
    for _name, (_imp, _ctr, _cpc, _cvr, _cvr_nov, _budget) in {
        "Search - Brand": (900, 0.12, 1.10, 0.09, 0.09, 1.0),
        "Search - Services": (2600, 0.045, 6.50, 0.06, 0.045, 1.3),
        "Performance Max": (6000, 0.012, 2.40, 0.035, 0.035, 1.0),
    }.items():
        _scale = np.where(november, _budget, 1.0) * weekday
        _clicks = rng.poisson(_imp * _ctr * _scale)
        _conv = rng.binomial(_clicks, np.where(november, _cvr_nov, _cvr))
        _google.append(pd.DataFrame({
            "Day": days.strftime("%Y-%m-%d"), "Campaign": _name, "Impr.": rng.poisson(_imp * _scale),
            "Clicks": _clicks, "Cost": np.round(_clicks * _cpc * rng.normal(1, 0.05, len(days)), 2),
            "Conversions": _conv,
        }))  # fmt: skip
    google = pd.concat(_google, ignore_index=True)

    _meta, _fb_true_leads = [], np.zeros(len(days), dtype=int)
    for _name, (_imp, _ctr, _cpm, _cvr) in {
        "Prospecting - Leads": (14000, 0.009, 14.0, 0.05),
        "Retargeting": (3000, 0.015, 22.0, 0.08),
    }.items():
        _impr = rng.poisson(_imp * weekday)
        _clicks = rng.binomial(_impr, _ctr)
        _true = rng.binomial(_clicks, _cvr)
        _fb_true_leads += _true
        _meta.append(pd.DataFrame({
            "Reporting starts": days.strftime("%Y-%m-%d"), "Campaign name": _name, "Impressions": _impr,
            "Link clicks": _clicks, "Amount spent (USD)": np.round(_impr / 1000 * _cpm, 2),
            "Results": np.round(_true * META_OVERCLAIM * rng.normal(1, 0.08, len(days))).astype(int),
            "Result indicator": "actions:lead",
        }))  # fmt: skip
    meta = pd.concat(_meta, ignore_index=True)

    _gclicks = google.groupby("Day").Clicks.sum().to_numpy()
    _gconv = google.groupby("Day").Conversions.sum().to_numpy()
    _fbclicks = meta.groupby("Reporting starts")["Link clicks"].sum().to_numpy()
    _sources = {  # source / medium: (sessions, key events) per day
        "google / cpc": (rng.binomial(_gclicks, 0.92), rng.binomial(_gconv, 0.95)),
        "facebook / paid": (rng.binomial(_fbclicks, 0.8), _fb_true_leads),
        "google / organic": (rng.poisson(420 * weekday), rng.poisson(9 * weekday)),
        "(direct) / (none)": (rng.poisson(260 * weekday), rng.poisson(5 * weekday)),
        "bing / organic": (rng.poisson(40 * weekday), rng.poisson(1 * weekday)),
    }
    _ga4 = []
    for _sm, (_sessions, _key_events) in _sources.items():
        _users = np.round(_sessions * rng.uniform(0.8, 0.9, len(days))).astype(int)
        _engaged = rng.binomial(_sessions, 0.58)
        _ga4.append(pd.DataFrame({
            "date": days.strftime("%Y%m%d"), "sessionSourceMedium": _sm, "sessions": _sessions,
            "totalUsers": _users, "engagedSessions": _engaged,
            "keyEvents": np.where(days.isin(GAP), 0, _key_events),
        }))  # fmt: skip
    ga4 = pd.concat(_ga4, ignore_index=True)

    google.to_csv(DATA / "google-ads-campaign-report.csv", index=False)
    meta.to_csv(DATA / "meta-ads-export.csv", index=False)
    ga4.to_csv(DATA / "ga4-traffic-acquisition.csv", index=False)
    answer_key = {
        "synthetic": True,
        "tracking_gap_days": [d.strftime("%Y-%m-%d") for d in GAP],
        "meta_overclaim_ratio": META_OVERCLAIM,
        "real_change": "Search - Services budget x1.3 and conversion rate 6% -> 4.5% in November",
    }
    (DATA / "answer-key.json").write_text(json.dumps(answer_key, indent=1))
    print(f"GA4 {len(ga4)} rows, Google Ads {len(google)} rows, Meta {len(meta)} rows")
    return answer_key, ga4, google, meta


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The client's metric definitions

    This is the part a generic reporting tool doesn't know and the agency does. For this client:

    - A **lead** is a GA4 key event (a submitted quote form). The platforms' own conversion counts are shown but not
      used for cost per lead, because Meta counts view-through conversions the site never saw.
    - **Cost per lead (CPL)** is ad spend on both platforms over GA4 leads from paid traffic
      (`google / cpc` and `facebook / paid`).
    - **Engagement rate** is GA4's engaged sessions over sessions.

    The report reads the three CSVs as they come from the exports; nothing is cleaned by hand.
    """)
    return


@app.cell
def _(MONTH, Metric, PRIOR, ga4, google, meta, pd):
    ga4["month"] = pd.to_datetime(ga4.date, format="%Y%m%d").dt.to_period("M")
    google["month"] = pd.to_datetime(google.Day).dt.to_period("M")
    meta["month"] = pd.to_datetime(meta["Reporting starts"]).dt.to_period("M")
    PAID = ["google / cpc", "facebook / paid"]

    def month_figures(m: pd.Period) -> dict[str, float]:
        g, gg, mm = ga4[ga4.month == m], google[google.month == m], meta[meta.month == m]
        paid_leads = g[g.sessionSourceMedium.isin(PAID)].keyEvents.sum()
        spend = gg.Cost.sum() + mm["Amount spent (USD)"].sum()
        return {
            "spend": round(spend, 2),
            "google_spend": round(gg.Cost.sum(), 2),
            "meta_spend": round(mm["Amount spent (USD)"].sum(), 2),
            "leads": int(g.keyEvents.sum()),
            "paid_leads": int(paid_leads),
            "cpl": round(spend / paid_leads, 2),
            "google_cpl_platform": round(gg.Cost.sum() / gg.Conversions.sum(), 2),
            "meta_cpl_platform": round(mm["Amount spent (USD)"].sum() / mm.Results.sum(), 2),
            "services_cvr": round(
                100
                * gg[gg.Campaign == "Search - Services"].Conversions.sum()
                / gg[gg.Campaign == "Search - Services"].Clicks.sum(),
                1,
            ),  # fmt: skip
            "sessions": int(g.sessions.sum()),
            "organic_sessions": int(g[g.sessionSourceMedium.str.endswith("organic")].sessions.sum()),
            "engagement_rate": round(100 * g.engagedSessions.sum() / g.sessions.sum(), 1),
        }

    cur, pri = month_figures(MONTH), month_figures(PRIOR)
    _defs = {
        "spend": ("Ad spend", "$", "Google Ads cost plus Meta amount spent"),
        "google_spend": ("Google Ads spend", "$", "Cost column of the Google Ads campaign report"),
        "meta_spend": ("Meta spend", "$", "Amount spent (USD) in the Meta export"),
        "leads": ("Leads (all sources)", "", "GA4 key events: submitted quote forms"),
        "paid_leads": ("Leads from paid ads", "", "GA4 key events from google / cpc and facebook / paid"),
        "cpl": ("Cost per lead", "$", "Ad spend over GA4 leads from paid ads"),
        "google_cpl_platform": ("Google Ads cost per conversion (as Google reports)", "$",
                                "Google Ads cost over Google Ads conversions"),
        "meta_cpl_platform": ("Meta cost per result (as Meta reports)", "$", "Meta amount spent over Meta results"),
        "services_cvr": ("Search - Services conversion rate", "%", "Conversions over clicks, Google Ads"),
        "sessions": ("Website sessions", "", "GA4 sessions, all sources"),
        "organic_sessions": ("Organic search sessions", "", "GA4 sessions from google / organic and bing / organic"),
        "engagement_rate": ("Engagement rate", "%", "GA4 engaged sessions over sessions"),
    }  # fmt: skip
    metrics = [
        Metric(id=k, label=label, unit=unit, definition=d, this_month=cur[k], last_month=pri[k])
        for k, (label, unit, d) in _defs.items()
    ]
    print("\n".join(f"{m.label}: {m.this_month} (last month {m.last_month})" for m in metrics))
    return PAID, cur, metrics


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Accuracy: do the figures match the exports?

    The same November figures, recomputed with SQL over the raw CSV files in DuckDB, without the pandas code above.
    """)
    return


@app.cell
def _(DATA, cur, duckdb):
    _con = duckdb.connect()
    _f = {k: str(DATA / n) for k, n in [("g4", "ga4-traffic-acquisition.csv"), ("ga", "google-ads-campaign-report.csv"),
                                         ("me", "meta-ads-export.csv")]}  # fmt: skip
    _sql = f"""
    with g4 as (select * from read_csv('{_f["g4"]}', types={{'date': 'VARCHAR'}}) where date like '202611%'),
         ga as (select * from read_csv('{_f["ga"]}') where Day >= '2026-11-01'),
         me as (select * from read_csv('{_f["me"]}') where "Reporting starts" >= '2026-11-01')
    select
      (select sum(Cost) from ga) + (select sum("Amount spent (USD)") from me) as spend,
      (select sum(keyEvents) from g4) as leads,
      (select sum(keyEvents) from g4 where sessionSourceMedium in ('google / cpc', 'facebook / paid')) as paid_leads,
      (select sum(sessions) from g4) as sessions,
      (select sum(Cost) / sum(Conversions) from ga) as google_cpl_platform
    """
    _row = _con.execute(_sql).fetchone()
    assert _row is not None
    _sql_figs = dict(zip(["spend", "leads", "paid_leads", "sessions", "google_cpl_platform"], _row, strict=True))
    _sql_figs["cpl"] = _sql_figs["spend"] / _sql_figs["paid_leads"]
    checks = {k: (cur[k], round(float(v), 2)) for k, v in _sql_figs.items()}
    checks_passed = sum(abs(a - b) < 0.01 for a, b in checks.values())
    for _k, (_ours, _sql_v) in checks.items():
        print(f"{'ok  ' if abs(_ours - _sql_v) < 0.01 else 'DIFF'} {_k}: report {_ours}, SQL {_sql_v}")
    return checks, checks_passed


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Flags: where the exports disagree

    The checks below are generic: they don't read the answer key. They compare what the site recorded with what each
    platform claims, day by day and for the month.
    """)
    return


@app.cell
def _(MONTH, ga4, google, meta, pd):
    _g4 = ga4[ga4.month == MONTH].groupby("date").keyEvents.sum()
    _g4.index = pd.to_datetime(_g4.index, format="%Y%m%d")
    _platform = (
        google[google.month == MONTH].groupby("Day").Conversions.sum()
        + meta[meta.month == MONTH].groupby("Reporting starts").Results.sum()
    )
    _platform.index = pd.to_datetime(_platform.index)
    gap_days = [d for d in _g4.index if _g4[d] == 0 and _platform[d] > 0]
    _fb_ga4 = ga4[(ga4.month == MONTH) & (ga4.sessionSourceMedium == "facebook / paid")]
    _fb_ga4 = _fb_ga4[~pd.to_datetime(_fb_ga4.date, format="%Y%m%d").isin(gap_days)].keyEvents.sum()
    _meta_m = meta[meta.month == MONTH]
    _meta_claim = _meta_m[~pd.to_datetime(_meta_m["Reporting starts"]).isin(gap_days)].Results.sum()
    meta_ratio = round(_meta_claim / _fb_ga4, 2)
    flags = []
    if gap_days:
        _lost = int(_platform[gap_days].sum())
        flags.append(
            f"GA4 recorded 0 leads on {len(gap_days)} days ({', '.join(f'{d:%b %d}' for d in gap_days)}) while the ad "
            f"platforms reported {_lost} conversions on those days. Site tracking likely broke, so November leads are "
            "understated and cost per lead overstated."
        )
    if meta_ratio > 1.2:
        flags.append(
            f"On days GA4 was recording, Meta reported {meta_ratio} leads for every lead GA4 credits to "
            "facebook / paid. "
            f"Meta's {int(_meta_claim)} results vs GA4's {int(_fb_ga4)}: cost per lead uses GA4."
        )
    print("\n".join(flags))
    return flags, gap_days, meta_ratio


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The written summary, and the answer key

    The same typed model call as the carrier report, drafted three times, every number checked. Then we compare the
    flags with the planted events.
    """)
    return


@app.cell
def _(
    MONTH,
    OUT,
    answer_key,
    draft_summaries,
    flags,
    gap_days,
    meta_ratio,
    metrics,
    unknown_metric_ids,
    unsupported_numbers,
):
    _period = f"{MONTH:%B %Y}"
    drafts = draft_summaries(_period, metrics, flags, OUT / "agency-drafts.json")
    for _i, _d in enumerate(drafts):
        _d["unsupported"] = unsupported_numbers(_d["summary"], metrics, flags, _period)
        _d["unknown_ids"] = unknown_metric_ids(_d["summary"], metrics)
        _text = " ".join([_d["summary"]["headline"], *[p["text"] for p in _d["summary"]["points"]]]).lower()
        _d["mentions_services_or_google_cpl"] = "services" in _text or "google" in _text
        print(f"draft {_i + 1}: ${_d['usd']:.4f}, {_d['seconds']}s, unsupported numbers {_d['unsupported']}, "
              f"mentions the Google/Services change: {_d['mentions_services_or_google_cpl']}")  # fmt: skip
    key_found = {
        "tracking gap days": [f"{d:%Y-%m-%d}" for d in gap_days] == answer_key["tracking_gap_days"],
        "Meta over-claim flagged within 0.15 of the planted ratio": bool(
            abs(meta_ratio - answer_key["meta_overclaim_ratio"]) <= 0.15
        ),
        "real change named in every draft": all(d["mentions_services_or_google_cpl"] for d in drafts),
    }
    print(key_found)
    print(drafts[0]["summary"]["headline"])
    return drafts, key_found


@app.cell
def _(MONTH, OUT, chart_img, drafts, flags, ga4, google, meta, metrics, pd, plt, render_page):
    _monthly = pd.DataFrame({
        "Google Ads": google.groupby("month").Cost.sum(),
        "Meta": meta.groupby("month")["Amount spent (USD)"].sum(),
    })  # fmt: skip
    _paid = ga4[ga4.sessionSourceMedium.isin(["google / cpc", "facebook / paid"])].groupby("month").keyEvents.sum()
    _fig, _ax = plt.subplots(1, 2, figsize=(11, 3.2))
    _x = [p.strftime("%b") for p in _monthly.index]
    _ax[0].bar(_x, _monthly["Google Ads"], color="#4a6fa5", label="Google Ads")
    _ax[0].bar(_x, _monthly["Meta"], bottom=_monthly["Google Ads"], color="#7a9a5a", label="Meta")
    _ax[0].set_title("Ad spend per month ($)")
    _ax[0].legend(fontsize=8)
    _ax[1].plot(_x, _monthly.sum(axis=1) / _paid, marker="o", color="#b5482b")
    _ax[1].set_title("Cost per lead ($, GA4 leads)")
    _daily = ga4[ga4.month == MONTH].groupby("date").keyEvents.sum()
    _fig2, _ax2 = plt.subplots(figsize=(11, 2.6))
    _ax2.bar([d[-2:] for d in _daily.index], _daily, color="#4a6fa5")
    _ax2.set_title(f"GA4 leads per day, {MONTH:%B} (the gap is the tracking flag)")
    page = render_page(
        title=f"Monthly marketing report: Example Home Services, {MONTH:%B %Y}",
        subtitle="SAMPLE DATA. A made-up client with synthetic exports shaped like GA4, Google Ads and Meta Ads.",
        summary=drafts[0]["summary"],
        metrics=metrics,
        flags=flags,
        charts=[chart_img(_fig), chart_img(_fig2)],
        footer="Synthetic data generated by 2_agency_report.py. Written summary drafted by a language model from "
        "the figures above and checked number by number.",
    )
    (OUT / "agency-report.html").write_text(page)
    return


@app.cell
def _(OUT, checks, checks_passed, drafts, json, key_found, t_start, time):
    results = {
        "source_checks": f"{checks_passed}/{len(checks)}",
        "checks": {k: list(v) for k, v in checks.items()},
        "answer_key": key_found,
        "drafts": len(drafts),
        "drafts_with_unsupported_numbers": sum(bool(d["unsupported"] or d["unknown_ids"]) for d in drafts),
        "unsupported_numbers": [d["unsupported"] for d in drafts],
        "model_usd_per_draft": round(sum(d["usd"] for d in drafts) / len(drafts), 4),
        "model_seconds_per_draft": round(sum(d["seconds"] for d in drafts) / len(drafts), 1),
        "total_seconds": round(time.time() - t_start, 1),
        "drafts_reused": bool(drafts[0].get("reused")),
    }
    (OUT / "agency-results.json").write_text(json.dumps(results, indent=1))
    print(json.dumps(results, indent=1))
    return


if __name__ == "__main__":
    app.run()
