import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _():
    import marimo as mo

    mo.md(r"""
    # Public-data case: a trucking carrier's monthly safety report from FMCSA data

    Issue [#372](https://github.com/fulton-ring/agent-content-demos/issues/372). Can we draft, for one company, the
    monthly report someone would otherwise build by hand, using only public data about that company?

    A motor carrier is the clearest public-data case. Every roadside inspection of an interstate carrier goes into
    FMCSA's files and is published on [data.transportation.gov](https://data.transportation.gov), with the carrier's
    USDOT number. A safety manager builds this report by hand from the carrier's own inspection reports: how many
    inspections, how many put a truck or driver out of service, which violations, and how that compares with the
    national rate.

    The carrier is picked by a rule, not because we know it: an active for-hire carrier with 30 to 60 inspections in
    November 2026, enough for a monthly rate to mean something. We show its USDOT number only. Set `CARRIER_DOT` to
    run the same report for any other carrier, and `REPORT_MONTH` (YYYY-MM) for another month.
    """)
    return (mo,)


@app.cell
def _():
    import json
    import os
    import time
    from datetime import date
    from pathlib import Path

    import httpx
    import matplotlib.pyplot as plt
    import pandas as pd

    from report import Metric, chart_img, draft_summaries, render_page, unknown_metric_ids, unsupported_numbers

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("REPORT_OUTPUT_DIR", HERE / "output"))
    OUT.mkdir(parents=True, exist_ok=True)
    DOT = int(os.environ.get("CARRIER_DOT", "192068"))
    MONTH = pd.Period(os.environ.get("REPORT_MONTH", "2026-11"), freq="M")
    PRIOR = MONTH - 1
    START = MONTH - 12
    t_start = time.time()
    return (
        DOT,
        MONTH,
        Metric,
        OUT,
        PRIOR,
        START,
        chart_img,
        date,
        draft_summaries,
        httpx,
        json,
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
    ## The data

    Four FMCSA datasets, queried through the Socrata API (SoQL) at run time. Nothing is committed. The API often
    answers 429 or 503 without an app token, so every call retries up to six times with a growing wait.

    | Dataset | What we take |
    |---|---|
    | [Vehicle Inspection File](https://data.transportation.gov/d/fx4q-ay7w) | every inspection of the carrier, 13 months; and the national totals for the two months |
    | [Vehicle Inspections and Violations](https://data.transportation.gov/d/876r-jsdb) | the violations cited in this month's and last month's inspections |
    | [SMS Input - Inspection](https://data.transportation.gov/d/rbkj-cgst) | the inspections FMCSA used in this month's Safety Measurement System run (the public BASIC scores) |
    | [SMS Input - Motor Carrier Census](https://data.transportation.gov/d/kjg3-diqy) | fleet size (power units, drivers); no contact fields are requested |
    """)
    return


@app.cell
def _(httpx, time):
    def soql(dataset: str, query: str) -> list[dict]:
        """One SoQL query, retried on 429/5xx up to six times."""
        url = f"https://data.transportation.gov/resource/{dataset}.json"
        for attempt in range(6):
            r = httpx.get(url, params={"$query": query}, timeout=120)
            if r.status_code == 200:
                rows = r.json()
                assert isinstance(rows, list), rows
                return rows
            assert r.status_code in (429, 500, 502, 503, 504), f"{dataset}: HTTP {r.status_code} {r.text[:200]}"
            time.sleep(15 * (attempt + 1))
        raise RuntimeError(f"{dataset}: still failing after 6 attempts")

    return (soql,)


@app.cell
def _(DOT, MONTH, PRIOR, START, pd, soql, time):
    _t0 = time.time()
    _first, _last = START.start_time.strftime("%Y%m%d"), MONTH.end_time.strftime("%Y%m%d")
    insp = pd.DataFrame(
        soql(
            "fx4q-ay7w",
            "SELECT inspection_id, report_state, report_number, insp_date, insp_level_id, viol_total, oos_total, "
            "driver_oos_total, vehicle_oos_total, mcmis_add_date "
            f"WHERE dot_number={DOT} AND insp_date between '{_first}' and '{_last}' LIMIT 20000",
        )
    )
    for _c in ["viol_total", "oos_total", "driver_oos_total", "vehicle_oos_total", "insp_level_id"]:
        insp[_c] = insp[_c].astype(int)
    insp["date"] = pd.to_datetime(insp.insp_date, format="%Y%m%d")
    insp["added"] = pd.to_datetime(insp.mcmis_add_date.str[:8], format="%Y%m%d")
    insp["month"] = insp.date.dt.to_period("M")

    sms = pd.DataFrame(
        soql(
            "rbkj-cgst",
            "SELECT report_state, report_number, insp_date, oos_total, vehicle_oos_total, driver_oos_total "
            f"WHERE dot_number='{DOT}' LIMIT 20000",
        )
    )
    sms["date"] = pd.to_datetime(sms.insp_date, format="%d-%b-%y")  # this file writes dates as 05-NOV-26
    sms["month"] = sms.date.dt.to_period("M")

    census = soql(
        "kjg3-diqy",
        f"SELECT nbr_power_unit, driver_total, carrier_operation, authorized_for_hire WHERE dot_number='{DOT}'",
    )[0]

    _ids = ",".join(insp.loc[insp.month.isin([MONTH, PRIOR]), "inspection_id"])
    viol = pd.DataFrame(
        soql(
            "876r-jsdb",
            "SELECT inspection_id, part_no, viol_code, viol_desc, out_of_service_indicator "
            f"WHERE inspection_id in ({_ids}) LIMIT 20000",
        )
    )
    viol = viol.merge(insp[["inspection_id", "month"]], on="inspection_id")

    def national(period: pd.Period) -> pd.DataFrame:
        """National inspection counts by level for one month, aggregated by the API, not downloaded."""
        q = (
            "SELECT insp_level_id, count(*) AS n, "
            "sum(case(vehicle_oos_total != '0', 1, true, 0)) AS veh_oos, "
            "sum(case(driver_oos_total != '0', 1, true, 0)) AS drv_oos "
            f"WHERE insp_date between '{period.start_time:%Y%m%d}' and '{period.end_time:%Y%m%d}' "
            "GROUP BY insp_level_id"
        )
        return pd.DataFrame(soql("fx4q-ay7w", q)).astype(int)

    nat = {MONTH: national(MONTH), PRIOR: national(PRIOR)}
    fetch_seconds = round(time.time() - _t0, 1)
    print(f"{len(insp)} inspections, {len(sms)} SMS inspections, {len(viol)} violations, {fetch_seconds}s")
    return census, fetch_seconds, insp, nat, sms, viol


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The metrics, and how each is defined

    These follow FMCSA's own conventions, so the rates can be compared with the national figures computed the same
    way:

    - A **vehicle out-of-service (OOS) rate** counts only inspection levels that look at the vehicle (levels 1, 2, 5
      and 6), and a **driver OOS rate** only levels that look at the driver (1, 2, 3 and 6). This is how FMCSA
      computes the national averages shown on a carrier's SAFER snapshot.
    - The **national rate** is every inspection in the same month in the same file, counted by the API.
    - **Violation groups** use the regulation part: 391 driver qualification, 392 driving rules, 393 parts and
      accessories, 395 hours of service, 396 inspection and maintenance.
    """)
    return


@app.cell
def _(MONTH, Metric, PRIOR, insp, nat, viol):
    VEH_LEVELS, DRV_LEVELS = [1, 2, 5, 6], [1, 2, 3, 6]
    GROUPS = {"391": "Driver qualification", "392": "Driving", "393": "Parts and accessories",
              "395": "Hours of service", "396": "Inspection and maintenance"}  # fmt: skip

    def rate(df, levels: list[int], col: str) -> float:
        d = df[df.insp_level_id.isin(levels)]
        return round(100 * (d[col] > 0).sum() / len(d), 1)

    def national_rate(n, levels: list[int], col: str) -> float:
        d = n[n.insp_level_id.isin(levels)]
        return round(100 * d[col].sum() / d.n.sum(), 1)

    cur, pri = insp[insp.month == MONTH], insp[insp.month == PRIOR]
    vcur, vpri = viol[viol.month == MONTH], viol[viol.month == PRIOR]
    _group_counts = {
        p: (len(vcur[vcur.part_no == p]), len(vpri[vpri.part_no == p])) for p in GROUPS
    }
    metrics = [
        Metric(id="inspections", label="Roadside inspections", definition="Inspections of the carrier in the month",
               this_month=len(cur), last_month=len(pri)),
        Metric(id="clean_rate", label="Clean inspections", unit="%",
               definition="Share of inspections with no violation cited", this_month=round(100 * (cur.viol_total == 0).mean(), 1),
               last_month=round(100 * (pri.viol_total == 0).mean(), 1)),
        Metric(id="vehicle_oos_rate", label="Vehicle out-of-service rate", unit="%",
               definition="Level 1, 2, 5 or 6 inspections that put a vehicle out of service, over all such inspections",
               this_month=rate(cur, VEH_LEVELS, "vehicle_oos_total"), last_month=rate(pri, VEH_LEVELS, "vehicle_oos_total"),
               benchmark=national_rate(nat[MONTH], VEH_LEVELS, "veh_oos"), benchmark_label="national, same month"),
        Metric(id="driver_oos_rate", label="Driver out-of-service rate", unit="%",
               definition="Level 1, 2, 3 or 6 inspections that put the driver out of service, over all such inspections",
               this_month=rate(cur, DRV_LEVELS, "driver_oos_total"), last_month=rate(pri, DRV_LEVELS, "driver_oos_total"),
               benchmark=national_rate(nat[MONTH], DRV_LEVELS, "drv_oos"), benchmark_label="national, same month"),
        Metric(id="violations", label="Violations cited", definition="Violation lines in the violations file",
               this_month=len(vcur), last_month=len(vpri)),
        Metric(id="oos_violations", label="Out-of-service violations",
               definition="Violation lines marked out of service", this_month=int((vcur.out_of_service_indicator == "Y").sum()),
               last_month=int((vpri.out_of_service_indicator == "Y").sum())),
        *[
            Metric(id=f"part_{p}", label=f"{name} violations (part {p})", definition=f"Violations of 49 CFR part {p}",
                   this_month=_group_counts[p][0], last_month=_group_counts[p][1])
            for p, name in GROUPS.items()
        ],
    ]  # fmt: skip
    top_violations = vcur.viol_desc.value_counts().head(5)
    top_states = cur.report_state.value_counts().head(5)
    print("\n".join(f"{m.label}: {m.this_month} (last month {m.last_month})" for m in metrics))
    return VEH_LEVELS, cur, metrics, top_states, top_violations


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Accuracy: do the figures match the source?

    Two checks that don't reuse our pandas code:

    1. The API counts the carrier's inspections, clean inspections and out-of-service inspections for the month
       itself (a SoQL `GROUP BY`), and we compare.
    2. The inspection file's own `viol_total` field, summed, must equal the number of violation lines we downloaded
       from the separate violations file.
    """)
    return


@app.cell
def _(DOT, MONTH, VEH_LEVELS, cur, metrics, soql, viol):
    _q = (
        "SELECT count(*) AS n, sum(case(viol_total = '0', 1, true, 0)) AS clean, "
        "sum(case(vehicle_oos_total != '0' and insp_level_id in ('1','2','5','6'), 1, true, 0)) AS veh_oos, "
        "sum(case(insp_level_id in ('1','2','5','6'), 1, true, 0)) AS veh_levels "
        f"WHERE dot_number={DOT} AND insp_date between '{MONTH.start_time:%Y%m%d}' and '{MONTH.end_time:%Y%m%d}'"
    )
    _api = {k: int(v) for k, v in soql("fx4q-ay7w", _q)[0].items()}
    _m = {m.id: m for m in metrics}
    _veh = cur[cur.insp_level_id.isin(VEH_LEVELS)]
    checks = {
        "inspections = API count": (_m["inspections"].this_month, _api["n"]),
        "clean inspections = API count": (int((cur.viol_total == 0).sum()), _api["clean"]),
        "vehicle OOS inspections = API count": (int((_veh.vehicle_oos_total > 0).sum()), _api["veh_oos"]),
        "vehicle-level inspections = API count": (len(_veh), _api["veh_levels"]),
        "sum of viol_total = violation lines (this month)": (
            int(cur.viol_total.sum()),
            int((viol.month == MONTH).sum()),
        ),
    }
    checks_passed = sum(a == b for a, b in checks.values())
    for _name, (_ours, _theirs) in checks.items():
        print(f"{'ok  ' if _ours == _theirs else 'DIFF'} {_name}: ours {_ours}, source {_theirs}")
    return checks, checks_passed


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Flags: where two public sources disagree

    The report's figures come from the daily inspection file. FMCSA's public BASIC scores come from a monthly
    snapshot, the SMS input file. The two count the same inspections, so the owner should see where they differ:

    - the month's inspection count in each file;
    - inspections whose out-of-service count was changed after the snapshot (for example after a DataQs challenge);
    - how late inspections usually reach the file, because the month just ended may still be filling in.
    """)
    return


@app.cell
def _(MONTH, date, insp, sms):
    _key = ["report_state", "report_number"]
    _both = insp.merge(sms, on=_key, suffixes=("", "_sms"))
    _changed = _both[_both.oos_total != _both.oos_total_sms.astype(int)]
    sms_count = int((sms.month == MONTH).sum())
    file_count = int((insp.month == MONTH).sum())
    sms_last_day = sms.date.max().date()
    _days_since = (date.today() - MONTH.end_time.date()).days
    _earlier = insp[insp.month < MONTH]
    late_share = round(100 * ((_earlier.added - _earlier.date).dt.days > _days_since).mean(), 1)
    flags = []
    if sms_count != file_count:
        flags.append(
            f"The daily inspection file has {file_count} inspections for {MONTH:%B %Y}; the SMS snapshot behind the "
            f"public BASIC scores has {sms_count}. The snapshot's latest inspection is dated {sms_last_day:%B %d}."
        )
    if len(_changed):
        flags.append(
            f"{len(_changed)} inspections have a different out-of-service count in the daily file than in the SMS "
            "snapshot, so a record was corrected after the snapshot."
        )
    flags.append(
        f"In the previous 12 months, {late_share}% of this carrier's inspections reached the file more than "
        f"{_days_since} days after the inspection, so {MONTH:%B} figures may still grow."
    )
    print("\n".join(flags))
    return file_count, flags, late_share, sms_count


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The written summary

    The model gets the metric table (values, last month, change, definitions, national rate) and the flags as JSON,
    and returns a typed `Summary`: a headline, three to five points and a note per flag. It's told never to compute
    a number. We draft it three times to see how much it varies, then check every number in every draft against the
    numbers it was given. The page uses the first draft.
    """)
    return


@app.cell
def _(MONTH, OUT, draft_summaries, flags, metrics, unknown_metric_ids, unsupported_numbers):
    _period = f"{MONTH:%B %Y}"
    drafts = draft_summaries(_period, metrics, flags, OUT / "carrier-drafts.json")
    for _i, _d in enumerate(drafts):
        _d["unsupported"] = unsupported_numbers(_d["summary"], metrics, flags, _period)
        _d["unknown_ids"] = unknown_metric_ids(_d["summary"], metrics)
        print(f"draft {_i + 1}: ${_d['usd']:.4f}, {_d['seconds']}s, unsupported numbers {_d['unsupported']}")
    print(drafts[0]["summary"]["headline"])
    return (drafts,)


@app.cell
def _(DOT, MONTH, OUT, census, chart_img, drafts, flags, insp, metrics, nat, plt, render_page, top_states, top_violations):
    _monthly = insp.groupby("month").agg(
        inspections=("inspection_id", "size"),
    )
    _veh = insp[insp.insp_level_id.isin([1, 2, 5, 6])].groupby("month")
    _monthly["vehicle_oos_rate"] = 100 * _veh.apply(lambda d: (d.vehicle_oos_total > 0).mean())
    _fig, _ax = plt.subplots(1, 2, figsize=(11, 3.2))
    _x = [p.strftime("%b %y") for p in _monthly.index]
    _ax[0].bar(_x, _monthly.inspections, color="#4a6fa5")
    _ax[0].set_title("Inspections per month")
    _ax[1].plot(_x, _monthly.vehicle_oos_rate, marker="o", color="#b5482b", label="this carrier")
    _nat_rate = next(m.benchmark for m in metrics if m.id == "vehicle_oos_rate")
    _ax[1].axhline(_nat_rate, color="#888", ls="--", label=f"national, {MONTH:%b %Y}")
    _ax[1].set_title("Vehicle out-of-service rate (%)")
    _ax[1].legend(fontsize=8)
    for _a in _ax:
        _a.tick_params(axis="x", labelrotation=60, labelsize=8)
    _charts = [chart_img(_fig)]
    _fig2, _ax2 = plt.subplots(1, 2, figsize=(11, 2.8))
    top_violations.sort_values().plot.barh(ax=_ax2[0], color="#4a6fa5")
    _ax2[0].set_yticklabels([t.get_text()[:55] for t in _ax2[0].get_yticklabels()], fontsize=7)
    _ax2[0].set_title(f"Most cited violations, {MONTH:%B}")
    top_states.sort_values().plot.barh(ax=_ax2[1], color="#7a9a5a")
    _ax2[1].set_title(f"Inspections by state, {MONTH:%B}")
    _charts.append(chart_img(_fig2))
    page = render_page(
        title=f"Monthly roadside inspection report: USDOT {DOT}, {MONTH:%B %Y}",
        subtitle=(
            f"Drafted from public FMCSA data. Fleet on file: {census['nbr_power_unit']} power units, "
            f"{census['driver_total']} drivers. National rates: {int(nat[MONTH].n.sum()):,} inspections in the same month."
        ),
        summary=drafts[0]["summary"],
        metrics=metrics,
        flags=flags,
        charts=_charts,
        footer="Sources: FMCSA Vehicle Inspection File, Vehicle Inspections and Violations, SMS Input files on "
        "data.transportation.gov. Written summary drafted by a language model from the figures above and "
        "checked number by number.",
    )
    (OUT / "carrier-report.html").write_text(page)
    return


@app.cell
def _(OUT, checks, checks_passed, drafts, fetch_seconds, file_count, json, late_share, sms_count, t_start, time):
    results = {
        "source_checks": f"{checks_passed}/{len(checks)}",
        "checks": {k: list(v) for k, v in checks.items()},
        "inspections_daily_file": file_count,
        "inspections_sms_snapshot": sms_count,
        "late_share_pct": late_share,
        "drafts": len(drafts),
        "drafts_with_unsupported_numbers": sum(bool(d["unsupported"] or d["unknown_ids"]) for d in drafts),
        "unsupported_numbers": [d["unsupported"] for d in drafts],
        "model_usd_per_draft": round(sum(d["usd"] for d in drafts) / len(drafts), 4),
        "model_seconds_per_draft": round(sum(d["seconds"] for d in drafts) / len(drafts), 1),
        "fetch_seconds": fetch_seconds,
        "total_seconds": round(time.time() - t_start, 1),
        "drafts_reused": bool(drafts[0].get("reused")),
    }
    (OUT / "carrier-results.json").write_text(json.dumps(results, indent=1))
    print(json.dumps(results, indent=1))
    return


if __name__ == "__main__":
    app.run()
