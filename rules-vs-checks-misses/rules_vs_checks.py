import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")

with app.setup:
    import json
    import os
    import re
    import subprocess
    import time
    import urllib.request
    from datetime import UTC, datetime, timedelta
    from pathlib import Path

    import marimo as mo
    import pandas as pd

    HERE = Path(__file__).parent
    REPO_ROOT = HERE.parent
    REPO = "fulton-ring/agent-content-demos"
    THIS_ISSUE = 374  # this spike's own issue is left out
    LABELS_UNTIL = pd.Timestamp("2026-12-23T23:59:59Z")  # the hand labels cover reviews up to this time
    MONTHS = ["2026-10", "2026-11", "2026-12"]


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    # When one of our agents misses, does a written rule fix it?

    Our research workers are Claude sessions that each work one GitHub issue in this repo. A Research manager
    session reviews each one: it re-runs a spike from a clean checkout or re-opens a reading worker's sources, and
    names every problem it finds. When the same kind of miss keeps coming, someone writes a rule: in `AGENTS.md`, in
    the internal instructions page, or in the issue. A few things are enforced by code instead: the board
    dispatcher refuses to start a second worker within 6 hours, or before an issue's `Not before` date.

    The card expected that **most repeated misses come back unless a check or a hard limit enforces the fix, and
    that the worst failures are silent ones.** This notebook counts it two ways:

    - **A. Misses the reviewer caught.** 805 problems the manager named in 181 reviews (Oct 13 to Dec 23), each
      labelled by kind of miss and by the fix that was meant to stop it. Did each kind keep coming after its fix?
    - **B. Rules we can check by machine.** Some written rules can be checked straight from GitHub and the
      folders on disk: PR titles, README length, `ruff`. How often are they broken, next to the rules the
      dispatcher enforces in code?
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## The data: this repo's issues, comments, PRs and label events, read now

    Everything comes from GitHub's REST API for this public repo. Set `GITHUB_TOKEN` to lift the 60-calls-an-hour
    cap on unauthenticated reads; one run makes about 50 calls. Label events come from the repo-wide events list,
    which GitHub keeps for 90 days, so send-back counts will shrink for runs after mid-January 2027.
    """)
    return


@app.cell
def _():
    def get_all(path: str) -> list:
        rows: list = []
        for page in range(1, 61):  # 6,000 rows at most per list
            url = f"https://api.github.com/repos/{REPO}/{path}{'&' if '?' in path else '?'}per_page=100&page={page}"
            request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
            if os.environ.get("GITHUB_TOKEN"):
                request.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
            batch = None
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(request, timeout=60) as response:
                        assert response.status == 200, f"{path}: HTTP {response.status}"
                        batch = json.load(response)
                        break
                except OSError as e:
                    print(f"{path} page {page}: {type(e).__name__}, retrying")
                    time.sleep(5 * (attempt + 1))
            assert isinstance(batch, list), f"GitHub API failed four times or gave no list: {path}"
            rows += batch
            if len(batch) < 100:
                return rows
        raise RuntimeError(f"more than 60 pages: {path}")

    issues = {i["number"]: i for i in get_all("issues?state=all")}
    comments = pd.DataFrame(
        [
            {"id": c["id"], "number": int(c["issue_url"].split("/")[-1]), "at": c["created_at"], "body": c["body"]}
            for c in get_all("issues/comments")
        ]
    )
    comments["at"] = pd.to_datetime(comments["at"])
    comments = comments[comments["number"] != THIS_ISSUE].sort_values("at", ignore_index=True)
    pulls = get_all("pulls?state=all")
    events = pd.DataFrame(
        [
            {
                "number": e["issue"]["number"],
                "event": e["event"],
                "label": (e.get("label") or {}).get("name"),
                "at": e["created_at"],
            }
            for e in get_all("issues/events")
            if e.get("issue")
        ]
    )
    events["at"] = pd.to_datetime(events["at"])
    print(
        f"Read {datetime.now(UTC):%Y-%m-%d %H:%M} UTC: {sum('pull_request' not in i for i in issues.values())} issues, "
        f"{len(pulls)} PRs, {len(comments)} comments, {len(events)} issue events"
    )
    return comments, events, issues, pulls


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## A. Misses the reviewer caught

    The problems come from the earlier spike `agent-report-audit/`, which had a model list every problem the
    manager named in each review (`data/misses.csv`, public text only). This spike adds two hand labels to each:
    the **kind of miss** (16 kinds, such as a run that fails on a clean checkout or a claim stronger than its
    evidence) and whether it was **silent**: something failed but nothing raised, so the run or the worker carried on
    as if it had worked. Four Claude sessions labelled 200 rows each; I re-labelled a random 40 by hand and agreed
    on 37 kinds and all 40 silent flags (`data/hand_check.csv`).

    `data/fixes.csv` says what fix each kind had: the rule's text in our own words, where it lives and when it
    was added. Dates for `AGENTS.md` come from its git history. The internal instructions page keeps edit history
    only from December, so the dates of its rules are unknown.
    """)
    return


@app.cell
def _(comments):
    misses = pd.read_csv(HERE / "data/misses.csv")
    reviewed = pd.read_csv(HERE / "data/reviewed_reports.csv")
    fixes = pd.read_csv(HERE / "data/fixes.csv", dtype={"since": "string"})
    hand = pd.read_csv(HERE / "data/hand_check.csv")

    review_at = comments.set_index("id")["at"]
    missing = set(reviewed["review_id"]) - set(review_at.index)
    assert not missing, f"{len(missing)} labelled reviews are no longer on GitHub: {sorted(missing)[:5]}"
    reviewed["at"] = reviewed["review_id"].map(review_at)
    reviewed["month"] = reviewed["at"].dt.strftime("%Y-%m")
    misses["at"] = misses["review_id"].map(review_at)
    misses["month"] = misses["at"].dt.strftime("%Y-%m")
    assert set(misses["miss_class"]) <= set(fixes["miss_class"]), "a miss kind has no row in fixes.csv"
    assert misses["summary"].is_unique and set(hand["summary"]) <= set(misses["summary"])

    print(
        f"{len(misses)} misses in {misses['review_id'].nunique()} of {len(reviewed)} reviews, "
        f"{reviewed['at'].min():%b %d} to {reviewed['at'].max():%b %d}"
    )
    print(
        f"Hand check of {len(hand)} labels: kind agrees on {(hand['label'] == hand['hand_label']).sum()}, "
        f"silent agrees on {(hand['label_silent'] == hand['hand_silent']).sum()}"
    )
    return fixes, misses, reviewed


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ### Did each kind of miss come back after its fix?

    The rate is misses per 100 reviews in each month, since the number of reviews fell from October to December.
    A kind **came back** if it shows up in any review more than a day after its fix was added. For the internal
    rules with no date, the test is whether it still shows up in December, when the rules were certainly in place
    (the oldest readable version of the page, Dec 1, has them all).
    """)
    return


@app.cell
def _(fixes, misses, reviewed):
    per_month = reviewed["month"].value_counts().reindex(MONTHS, fill_value=0)
    counts = misses.pivot_table(index="miss_class", columns="month", values="summary", aggfunc="count")
    counts = counts.reindex(columns=MONTHS, fill_value=0).fillna(0)
    table = fixes.set_index("miss_class").join(counts).fillna({m: 0 for m in MONTHS})
    table["misses"] = table[MONTHS].sum(axis=1).astype(int)
    for _m in MONTHS:
        table[f"per 100, {_m[5:]}"] = (100 * table[_m] / per_month[_m]).round(1)
    since = pd.to_datetime(table["since"], utc=True)
    cutoff = since.fillna(pd.Timestamp("2026-12-01", tz="UTC")) + timedelta(days=1)
    table["after fix"] = [int(((misses["miss_class"] == k) & (misses["at"] > c)).sum()) for k, c in cutoff.items()]
    table["came back"] = table["after fix"] > 0
    table["silent"] = misses.groupby("miss_class")["silent"].sum().reindex(table.index).astype(int)
    table["blocking"] = misses.groupby("miss_class")["blocking"].sum().reindex(table.index).astype(int)
    table = table.sort_values("misses", ascending=False)
    shown = [
        "fix_type",
        "where",
        "since",
        "misses",
        "per 100, 10",
        "per 100, 11",
        "per 100, 12",
        "after fix",
        "came back",
        "blocking",
        "silent",
    ]
    print(f"\nReviews per month: {dict(per_month)}")
    print(table[shown].to_markdown())
    return (table,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ### By kind of fix

    Every kind of miss the reviewer caught had a written rule or no fix at all. None had a check that runs before
    the review. The only check that ran was the review itself, which is how these misses were found.
    """)
    return


@app.cell
def _(misses, table):
    fixed = table[table["fix_type"] == "written rule"]
    dated = fixed[fixed["since"].notna()]
    by_type = table.groupby("fix_type").agg(
        kinds=("misses", "size"), misses=("misses", "sum"), came_back=("came back", "sum")
    )
    print(by_type.to_markdown())
    print(
        f"\nKinds with a written rule: {len(fixed)}. Came back after the rule: {int(fixed['came back'].sum())} "
        f"({int(dated['came back'].sum())} of {len(dated)} with a dated rule in AGENTS.md)."
    )
    print(
        f"Misses of a kind whose dated rule was already in place: {int(dated['after fix'].sum())} of {len(misses)} "
        f"({100 * dated['after fix'].sum() / len(misses):.0f}%)."
    )
    print(f"Kinds with no fix: {', '.join(table.index[table['fix_type'] == 'none'])}.")
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ### The one rule with a before and after: "Spikes are read by people" (Oct 17)

    Every `AGENTS.md` rule but one was there from the first day of work. The readability rule came two days in, so
    it is the only one with reviews on both sides. Few reviews came before it, so this is a hint, not a test.
    """)
    return


@app.cell
def _(misses, reviewed):
    rule_at = pd.Timestamp("2026-10-18T03:27:40Z")  # commit a09e293, 23:27 Eastern on Oct 17
    for _label, _reviews in [
        ("before", reviewed[reviewed["at"] <= rule_at]),
        ("after", reviewed[reviewed["at"] > rule_at]),
    ]:
        _spikes = _reviews[_reviews["report_kind"] == "spike"]
        _n = misses[(misses["miss_class"] == "readability") & misses["review_id"].isin(_spikes["review_id"])]
        print(
            f"Readability misses {_label} the rule: {len(_n)} in {len(_spikes)} spike reviews "
            f"({100 * len(_n) / max(len(_spikes), 1):.0f} per 100)"
        )
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ### Silent failures

    Are the silent misses the worst ones? "Worst" here is what the reviewer could see: whether it blocked the work,
    and whether the worker's own report had already disclosed it.
    """)
    return


@app.cell
def _(misses):
    _silent = misses[misses["silent"]]
    _loud = misses[~misses["silent"]]
    print(
        f"Silent misses: {len(_silent)} of {len(misses)} ({100 * len(_silent) / len(misses):.0f}%), "
        f"in {_silent['review_id'].nunique()} reviews"
    )
    for _label, _part in [("silent", _silent), ("not silent", _loud)]:
        print(
            f"  {_label}: blocking {100 * _part['blocking'].mean():.0f}%, "
            f"disclosed by the worker first {100 * _part['disclosed'].mean():.0f}%"
        )
    print(f"Silent misses by kind: {dict(_silent['miss_class'].value_counts())}")
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## B. Rules we can check by machine

    Some written rules leave a trace that code can check: a PR's title and branch, a folder's README length, a
    `ruff` run. Others are enforced by the dispatcher's code before a worker starts. Here each is counted over the
    whole history in the same way.

    A **spike PR** is a merged PR whose title or body points at an issue labelled `agent:research` (or the older
    `agent:spike`). A **project folder** is a top-level folder other than `tools/`. Folder checks look at
    the folders as they are on disk now, after the manager's fixes, and use this spike's own `ruff` (0.17.1)
    with each folder's own settings.
    """)
    return


@app.cell
def _(issues, pulls):
    research = {
        n
        for n, i in issues.items()
        if "pull_request" not in i and {lb["name"] for lb in i["labels"]} & {"agent:research", "agent:spike"}
    }
    spike_prs = pd.DataFrame(
        [
            {
                "number": p["number"],
                "month": p["merged_at"][:7],
                "head": p["head"]["ref"],
                "title says Spike:": p["title"].startswith("Spike"),
                "branch is spike/...": p["head"]["ref"].startswith("spike/"),
                "body says Closes #": bool(re.search(r"(?i)\b(closes|fixes|resolves) #\d+", p["body"] or "")),
            }
            for p in pulls
            if p["merged_at"]
            and {int(n) for n in re.findall(r"(?:#|issues/)(\d+)", f"{p['title']} {p['body'] or ''}")} & research
        ]
    )
    print(f"{len(spike_prs)} merged spike PRs")
    return (spike_prs,)


@app.cell
def _(spike_prs):
    folders = sorted(
        d
        for d in REPO_ROOT.iterdir()
        if d.is_dir() and not d.name.startswith(".") and d.name != "tools" and (d / "README.md").exists()
    )
    folder_rows = []
    for _d in folders:
        _py = [f for f in _d.rglob("*.py") if ".venv" not in f.parts]
        _texts = [f.read_text(errors="ignore") for f in _py]
        _ruff = subprocess.run(
            ["ruff", "check", "--quiet", "--output-format", "concise", "."], cwd=_d, capture_output=True, text=True
        )
        assert _ruff.returncode in (0, 1), f"ruff crashed on {_d.name}: {_ruff.stderr[:200]}"
        _merged = spike_prs[spike_prs["head"].str.startswith(f"spike/{_d.name}")]["month"]
        folder_rows.append(
            {
                "folder": _d.name,
                "month": _merged.min() if len(_merged) else None,
                "README over 150 lines": len((_d / "README.md").read_text().splitlines()) > 150,
                "Python over 1,000 lines": sum(len(t.splitlines()) for t in _texts) > 1000,
                "no marimo notebook": not any("marimo.App" in t for t in _texts),
                "no run.sh": not (_d / "run.sh").exists(),
                "no uv.lock": not (_d / "uv.lock").exists(),
                "ruff finds problems": _ruff.returncode == 1,
                "a PDF committed": any(_d.rglob("*.pdf")),
            }
        )
    folder_checks = pd.DataFrame(folder_rows)
    print(f"{len(folder_checks)} project folders, {folder_checks['month'].notna().sum()} matched to a spike PR")
    return (folder_checks,)


@app.cell
def _(comments, events, issues):
    starts = comments[comments["body"].str.match(r"^\W*Worker started", na=False)]
    runs = []
    for _row in starts.itertuples():
        _later = comments[(comments["number"] == _row.number) & (comments["at"] > _row.at)]
        _next = starts[(starts["number"] == _row.number) & (starts["at"] > _row.at)]["at"].min()
        _window = _later[_later["at"] < _next] if pd.notna(_next) else _later
        _body = _window["body"].fillna("")
        _earlier = starts[(starts["number"] == _row.number) & (starts["at"] < _row.at)]["at"]
        runs.append(
            {
                "number": _row.number,
                "at": _row.at,
                "month": f"{_row.at:%Y-%m}",
                "posted a plan": _body.str.contains(r"(?im)^\W*plan\b").any(),
                "posted a finish": _body.str.contains(r"(?i)ready for review|stopped at").any(),
                "gap to previous start": _row.at - _earlier.max(),
            }
        )
    runs = pd.DataFrame(runs)
    _recent = runs["at"] > pd.Timestamp.now(tz="UTC") - timedelta(hours=6)
    print(f"{int(_recent.sum())} runs started in the last 6 hours are still running and left out")
    runs = runs[~_recent].reset_index(drop=True)

    labels = events[events["event"] == "labeled"].sort_values("at")
    sendbacks: dict[int, int] = {}
    in_review: set[int] = set()
    for _e in labels.itertuples():
        if _e.label == "move:review":
            in_review.add(_e.number)
        elif _e.label == "move:ready" and _e.number in in_review:
            sendbacks[_e.number] = sendbacks.get(_e.number, 0) + 1
            in_review.discard(_e.number)

    not_before = {}
    for _n, _i in issues.items():
        _m = re.search(r"Not before:\s*(\d{4}-\d\d-\d\d)", _i.get("body") or "")
        if _m and _n in set(runs["number"]):
            not_before[_n] = _m.group(1)
    early = [n for n, d in not_before.items() if runs[runs["number"] == n]["at"].min().strftime("%Y-%m-%d") < d]
    print(
        f"{len(runs)} dispatched runs on {runs['number'].nunique()} issues; {sum(sendbacks.values())} send-backs "
        f"on {len(sendbacks)} issues"
    )
    return early, not_before, runs, sendbacks


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ### Broken per month: written rules next to the dispatcher's coded checks

    Each line is one rule. "Broken" counts the PRs, folders or runs where the trace says it wasn't followed; the
    month is when the PR merged or the run started. A rule broken in December was broken two months after it was
    written. The last lines are the ones the dispatcher enforces in code.
    """)
    return


@app.cell
def _(early, folder_checks, not_before, runs, sendbacks, spike_prs):
    def broken_by_month(frame: pd.DataFrame, column: str, broken_when: bool) -> dict:
        row = {}
        for m in MONTHS:
            part = frame[frame["month"] == m]
            row[m[5:]] = f"{int((part[column] == broken_when).sum())}/{len(part)}"
        row["all"] = f"{int((frame[column] == broken_when).sum())}/{len(frame)}"
        return row

    lines = []
    for _col in ["title says Spike:", "branch is spike/...", "body says Closes #"]:
        lines.append(
            {
                "rule": _col,
                "enforced by": "written rule (AGENTS.md, Oct 15)",
                "unit": "spike PR",
                **broken_by_month(spike_prs, _col, False),
            }
        )
    _dated = folder_checks[folder_checks["month"].notna()]
    for _col in ["no run.sh", "no uv.lock", "a PDF committed", "ruff finds problems"]:
        lines.append(
            {
                "rule": _col,
                "enforced by": "written rule (AGENTS.md, Oct 15)",
                "unit": "folder",
                **broken_by_month(_dated, _col, True),
            }
        )
    for _col in ["no marimo notebook", "README over 150 lines", "Python over 1,000 lines"]:
        lines.append(
            {
                "rule": _col,
                "enforced by": "written rule and target (AGENTS.md, Oct 17)",
                "unit": "folder",
                **broken_by_month(_dated, _col, True),
            }
        )
    for _col in ["posted a plan", "posted a finish"]:
        lines.append(
            {
                "rule": _col,
                "enforced by": "written rule (AGENTS.md, Oct 15)",
                "unit": "run",
                **broken_by_month(runs, _col, False),
            }
        )
    _over = sum(1 for c in sendbacks.values() if c > 2)
    lines.append(
        {
            "rule": "sent back at most twice",
            "enforced by": "limit in words (manager instructions)",
            "unit": "issue sent back",
            "all": f"{_over}/{len(sendbacks)}",
        }
    )
    _close = runs["gap to previous start"] < timedelta(hours=6)
    lines.append(
        {
            "rule": "no second worker within 6 h",
            "enforced by": "dispatcher code (Oct 13)",
            "unit": "run",
            "all": f"{int(_close.sum())}/{len(runs)}",
        }
    )
    lines.append(
        {
            "rule": "no start before Not before",
            "enforced by": "dispatcher code (Oct 13)",
            "unit": "issue with a Not before line",
            "all": f"{len(early)}/{len(not_before)}",
        }
    )
    print(pd.DataFrame(lines).fillna("").to_markdown(index=False))
    print(
        f"\nRuns that started within 6 h of another on the same issue: "
        f"{runs[_close][['number', 'at']].to_dict('records')}"
    )
    print(f"Issues sent back more than twice: {[n for n, c in sendbacks.items() if c > 2]}")
    print(
        f"Folders not matched to a spike PR (left out of the folder lines): "
        f"{', '.join(folder_checks[folder_checks['month'].isna()]['folder'])}"
    )
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## What could not be counted

    - **Reviews after Dec 23** have no hand labels, so they are counted but not classified (below).
    - **"other"** is the kind for misses that fit none of the 16.
    - **Fix dates on the internal instructions page** are unknown before December.
    - **Founder review notes** in Notion were not read for this count. The card allowed aggregate counts from
      them, but they are a different reviewer and a different period; that is left for a follow-up.
    """)
    return


@app.cell
def _(comments, misses):
    _review = comments["body"].str.match(
        r"^\W*(Research manager review|Spike manager review|Review \(Research)", case=False, na=False
    )
    _late = comments[_review & (comments["at"] > LABELS_UNTIL)]
    print(f"Manager reviews after the labels end (Dec 23): {len(_late)}, not classified")
    print(f"Misses labelled 'other': {int((misses['miss_class'] == 'other').sum())} of {len(misses)}")
    return


if __name__ == "__main__":
    app.run()
