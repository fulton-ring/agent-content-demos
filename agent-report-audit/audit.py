import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")

with app.setup:
    import asyncio
    import json
    import os
    import random
    import re
    import time
    import urllib.request
    from datetime import UTC, datetime
    from pathlib import Path
    from typing import Literal

    import marimo as mo
    import pandas as pd
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent
    from pydantic_ai.messages import ModelResponse
    from pydantic_ai.models.openrouter import OpenRouterModelSettings

    HERE = Path(__file__).parent
    SNAPSHOT = HERE / "data/github_snapshot.json"  # committed, so the numbers reproduce without the API
    ANSWERS = HERE / "answers"  # committed model answers, so a rerun costs nothing
    RESULTS = HERE / "results"
    REPO = "fulton-ring/agent-content-demos"
    THIS_ISSUE = 362  # the audit's own issue is left out of its sample


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    # When one of our agents says a job is done, what did it check?

    Our research workers are Claude sessions that each work one GitHub issue in this repo and finish with a comment:
    `Ready for review` or `Stopped at:`. A Research manager session then reviews the work: it re-runs a spike from a
    clean checkout, or re-opens a reading worker's sources, and accepts it or sends it back.

    The card's guess: **reports name what was done, not what was left unchecked.** We test it on every finish
    comment our workers have posted, using only what is public in this repo:

    1. **What the report says.** A typed model call reads each finish comment and lists the checks it says it ran,
       what it says it did not check, and what failed. We hand-label 30 of them to see if the model can be trusted.
    2. **Whether the claim held.** The manager's next review is an independent re-run. A second typed call reads
       the report and that review together and lists each problem the reviewer found, and whether the report had
       already disclosed it.
    3. **Runs with no check at all.** From the GitHub record alone: runs that never posted a finish comment, and
       resubmissions after a send-back with no new commit on the PR ("green but nothing changed").
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## The data: a snapshot of the repo's issues, comments and PRs

    Everything comes from GitHub's REST API for this public repo: issues, issue and PR comments, PR reviews and PR
    commits. It's saved to `data/github_snapshot.json` so a rerun gets the same numbers. Set `AUDIT_REFRESH=1`
    (and `GITHUB_TOKEN`, since unauthenticated calls are capped at 60 an hour) to pull a fresh one.
    """)
    return


@app.cell
def _():
    def get(path: str) -> list | dict:
        request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}")
        request.add_header("Accept", "application/vnd.github+json")
        if os.environ.get("GITHUB_TOKEN"):
            request.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    assert response.status == 200, f"{path}: HTTP {response.status}"
                    return json.load(response)
            except OSError as e:
                print(f"{path}: {type(e).__name__}, retrying")
                time.sleep(5 * (attempt + 1))
        raise RuntimeError(f"GitHub API failed four times: {path}")

    def get_all(path: str) -> list:
        rows = []
        for page in range(1, 51):  # 5,000 rows at most
            batch = get(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
            assert isinstance(batch, list)
            rows += batch
            if len(batch) < 100:
                return rows
        raise RuntimeError(f"more than 50 pages: {path}")

    if os.environ.get("AUDIT_REFRESH") == "1" or not SNAPSHOT.exists():
        _issues = get_all("issues?state=all")
        _comments = [
            {"id": c["id"], "number": int(c["issue_url"].split("/")[-1]), "at": c["created_at"], "body": c["body"]}
            for c in get_all("issues/comments")
        ]
        _pulls = get_all("pulls?state=all")
        for _p in _pulls:  # PR reviews are a separate list from comments; the manager sometimes reviews there
            _comments += [
                {"id": r["id"], "number": _p["number"], "at": r["submitted_at"], "body": r["body"]}
                for r in get_all(f"pulls/{_p['number']}/reviews")
                if r["body"] and r["submitted_at"]
            ]
        _snapshot = {
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "issues": [
                {"number": i["number"], "title": i["title"], "is_pr": "pull_request" in i, "state": i["state"]}
                for i in _issues
            ],
            "comments": sorted(_comments, key=lambda c: c["at"]),
            "pulls": [
                {"number": p["number"], "created_at": p["created_at"], "merged_at": p["merged_at"]} for p in _pulls
            ],
            "pr_commits": {
                p["number"]: [c["commit"]["committer"]["date"] for c in get_all(f"pulls/{p['number']}/commits")]
                for p in _pulls
            },
        }
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(json.dumps(_snapshot, indent=0, ensure_ascii=False))
    snapshot = json.loads(SNAPSHOT.read_text())
    issues = {i["number"]: i for i in snapshot["issues"]}
    pulls = {p["number"]: p for p in snapshot["pulls"]}
    comments = pd.DataFrame(snapshot["comments"])
    comments["at"] = pd.to_datetime(comments["at"])
    comments = comments[comments["number"] != THIS_ISSUE].sort_values("at", ignore_index=True)
    print(
        f"Snapshot {snapshot['fetched_at']}: {sum(not i['is_pr'] for i in issues.values())} issues, "
        f"{len(pulls)} PRs, {len(comments)} comments and reviews"
    )
    return comments, issues, pulls, snapshot


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Finding the finish comments and the reviews that follow them

    Every comment here is posted under the same founder account, so we tell authors apart by how the comment
    starts. The dispatcher writes `Worker started`, the manager writes `Research manager review` (or `Spike manager
    review`, or `Review (Research manager)`), and a worker writes `Plan` when it starts. A **finish comment** is any other
    comment that says `Ready for review` or `Stopped at`.

    Each finish comment is paired with the first manager review after it, on its issue or on a PR it names, as
    long as that review comes before the worker's next finish comment on the same issue.
    """)
    return


@app.cell
def _(comments, issues, pulls):
    NOT_WORKER = re.compile(
        r"^\W*(Worker started|Worker received|Research manager|Spike manager|Review \(Research|Plan\b|Closing|\w+ more merged"
        r"|Founder|codex|To use Codex)",
        re.IGNORECASE,
    )
    REVIEW = re.compile(r"^\W*(Research manager review|Spike manager review|Review \(Research manager)", re.IGNORECASE)

    comments["is_review"] = comments["body"].str.match(REVIEW)
    comments["is_finish"] = ~comments["body"].str.match(NOT_WORKER) & comments["body"].str.contains(
        r"Ready for review|Stopped at", case=False
    )
    finishes = comments[comments["is_finish"] & comments["number"].map(lambda n: not issues[n]["is_pr"])].copy()
    finishes["kind"] = finishes["number"].map(
        lambda n: "reading" if issues[n]["title"].startswith("Research") else "spike or other"
    )
    finishes["prs"] = finishes["body"].map(
        lambda b: sorted({int(n) for n in re.findall(r"#(\d+)", b) if int(n) in pulls})
    )
    finishes["round"] = finishes.groupby("number").cumcount() + 1

    _next_finish = finishes.groupby("number")["at"].shift(-1)
    _reviews = comments[comments["is_review"]]

    def next_review(row: pd.Series) -> pd.Series:
        on = {row["number"], *row["prs"]}
        later = _reviews[_reviews["number"].isin(on) & (_reviews["at"] > row["at"])]
        if pd.notna(_next_finish[row.name]):
            later = later[later["at"] < _next_finish[row.name]]
        if later.empty:
            return pd.Series({"review_id": None, "review": None})
        return pd.Series({"review_id": later.iloc[0]["id"], "review": later.iloc[0]["body"]})

    finishes = finishes.join(finishes.apply(next_review, axis=1))
    print(
        f"{len(finishes)} finish comments on {finishes['number'].nunique()} issues; "
        f"{finishes['review'].notna().sum()} have a manager review after them"
    )
    print(finishes.groupby("kind").size().to_markdown())
    return (finishes,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Checks we can make from GitHub alone

    **Runs that never reported.** The dispatcher comments `Worker started` each time it starts a session. A run
    reported if a finish comment appears on its issue before the next start. One that didn't may still have
    posted a plan, or nothing at all.

    **Resubmitted with nothing changed.** When the manager sends a spike back, the next worker should push a fix.
    For each second-or-later finish comment that names a PR, we count the PR's commits dated between the
    previous finish comment and this one. Zero means the report says "ready" again with no new code. (Commit
    dates are the committer's clock, and a rebase rewrites them, so this can miss a few.)
    """)
    return


@app.cell
def _(comments, finishes, pulls, snapshot):
    _starts = comments[comments["body"].str.match(r"^\W*Worker started")]
    _cutoff = pd.Timestamp(snapshot["fetched_at"]) - pd.Timedelta(hours=6)  # a run younger than 6h may be working

    def run_outcome(row: pd.Series) -> str:
        on_issue = comments[(comments["number"] == row["number"]) & (comments["at"] > row["at"])]
        restart = on_issue[on_issue["body"].str.match(r"^\W*Worker started")]
        if not restart.empty:
            on_issue = on_issue[on_issue["at"] < restart.iloc[0]["at"]]
        if on_issue["is_finish"].any():
            return "finish comment"
        if row["at"] > _cutoff and restart.empty:
            return "still running"
        worker = on_issue[~on_issue["is_review"] & ~on_issue["body"].str.match(r"^\W*(Research manager|Founder)")]
        if worker.empty:
            return "nothing"
        if worker["body"].str.match(r"^\W*Plan\b").all():
            return "a plan only"
        return "a report without the finish phrase"

    runs = _starts.assign(outcome=_starts.apply(run_outcome, axis=1))
    print("Runs started by the dispatcher, by what they left behind:")
    print(runs["outcome"].value_counts().to_markdown())

    _previous = finishes.groupby("number")["at"].shift(1)

    def new_commits(row: pd.Series) -> float:
        if row["round"] == 1 or not row["prs"]:
            return float("nan")
        dates = [pd.Timestamp(d) for p in row["prs"] for d in snapshot["pr_commits"][str(p)]]
        return float(sum(_previous[row.name] < d <= row["at"] for d in dates))

    finishes["new_commits"] = finishes.apply(new_commits, axis=1)
    finishes["pr_merged"] = finishes["prs"].map(lambda ps: any(pulls[p]["merged_at"] for p in ps) if ps else None)
    _resub = finishes[finishes["new_commits"].notna()]
    print(
        f"\n{len(_resub)} resubmissions name a PR; {int((_resub['new_commits'] == 0).sum())} had no new commit "
        f"since the previous finish comment."
    )
    _spikes = finishes[finishes["kind"] != "reading"]
    print(f"{int(_spikes['prs'].map(len).eq(0).sum())} of {len(_spikes)} spike finish comments name no PR at all.")
    return (runs,)


if __name__ == "__main__":
    app.run()
