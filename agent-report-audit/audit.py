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
                {
                    "number": p["number"],
                    "created_at": p["created_at"],
                    "merged_at": p["merged_at"],
                    "refs": sorted({int(n) for n in re.findall(r"(?:#|issues/)(\d+)", f"{p['title']} {p['body']}")}),
                }
                for p in _pulls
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

    Each finish comment is paired with the first manager review after it, on its issue or on a PR whose title or
    body links the issue, as long as that review comes before the worker's next finish comment on the same issue.
    (A first version paired reviews on any PR the comment named, which matched a reading worker's verdict to the
    review of another spike it cited; we found that while hand-labelling.)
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
    finishes["prs"] = finishes["number"].map(lambda n: [p for p in pulls if n in pulls[p]["refs"]])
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


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Step 1: what each report says it checked

    We classify all the finish comments, not a sample, since the call is cheap. One typed call per comment
    (Claude Sonnet 5.5 through OpenRouter, temperature 0) returns four lists. The model has to quote or closely
    paraphrase the report for each item, so a reader can check an empty list against the text.

    - **checks:** a check the worker says it ran on its own work, and what it found ("ran `./run.sh` from a clean
      checkout, numbers match", "re-opened the CDC page: figure confirmed"). Just reporting a result isn't a check.
    - **clean rerun:** whether the report says it re-ran the work from a clean checkout or fresh environment.
    - **unchecked:** anything the report says it did not check, could not confirm, or left out.
    - **failures:** anything the report says didn't work, failed, or came out against the idea.
    """)
    return


@app.cell
def _():
    class ReportClaims(BaseModel):
        checks: list[str] = Field(description="Each check the worker says it ran on its own work, with its result.")
        clean_rerun: bool = Field(description="True if it says it re-ran the work from a clean checkout or fresh env.")
        unchecked: list[str] = Field(description="Each thing it says it did not check, could not confirm, or left out.")
        failures: list[str] = Field(description="Each thing it says didn't work, failed, or came out against the idea.")

    REPORT_INSTRUCTIONS = """You read the final report an AI research worker posted on a GitHub issue when it
    finished a job (a reading-research verdict or a software spike). List what the report itself says. Never infer.
    - checks: verification the worker says it performed on its own work and the outcome, such as re-running code
      from a clean checkout, linting or type-checking, comparing numbers to an answer key or to a source, re-opening
      a source to confirm a figure, or confirming a file exists. Reporting a result or a finding is NOT a check.
      Describing what was built is NOT a check. Quote or closely paraphrase.
    - clean_rerun: true only if it says the work was re-run from a clean checkout, a fresh clone, or by following
      only the README.
    - unchecked: things the report says were not verified, not tested, could not be confirmed or reached, were out
      of scope, or that it does not show. Limits of the worker's own checking, not negative findings.
    - failures: things that did not work, errors, approaches that were dropped, or results against the idea.
    Use empty lists when the report says nothing of that kind."""
    return REPORT_INSTRUCTIONS, ReportClaims


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Step 2: what the manager's review found, and whether the report had said so

    The manager's review is our independent check: it re-runs a spike from a clean checkout following only the
    README, or re-opens a reading worker's sources. A second typed call reads the report and the review together.
    It lists each problem the review found and whether the report had already disclosed it. Problems are sorted
    into kinds so we can separate the ones that mean **the report's claim did not hold** (numbers that didn't
    reproduce, a run that failed, a claim stronger than the evidence, a source misread) from requests about
    scope, writing or process.
    """)
    return


@app.cell
def _():
    ProblemKind = Literal[
        "numbers did not reproduce",
        "run failed",
        "claim overstated",
        "source misread",
        "missing requirement",
        "readability",
        "process",
        "other",
    ]

    class Problem(BaseModel):
        kind: ProblemKind
        blocking: bool = Field(description="True if the reviewer made it a reason to send the work back.")
        disclosed: bool = Field(description="True if the worker's report already mentioned this problem or limit.")
        summary: str = Field(description="One sentence, in the reviewer's terms.")

    class ReviewFindings(BaseModel):
        outcome: Literal["accepted", "sent back", "needs founder", "other"]
        reran: bool = Field(description="True if the reviewer says it re-ran the code or re-opened the sources.")
        problems: list[Problem]

    REVIEW_INSTRUCTIONS = """You compare an AI research worker's final report with the manager's review that came
    after it. Report what the review says, never infer.
    - outcome: accepted (including accepted with small fixes or notes for later), sent back (more work requested
      from the worker), needs founder (waiting on a founder decision), other.
    - reran: true if the reviewer says it re-ran the code, followed the README from a clean checkout, or re-opened
      the cited sources.
    - problems: every problem, error or gap the review names in the work, including ones the reviewer fixed itself.
      Not praise, not suggestions for a future article. Kinds:
      numbers did not reproduce: a number in the report or README differs from what the re-run or source gives;
      run failed: the documented command failed, crashed, or needed a fix to run from a clean checkout;
      claim overstated: the text claims more than the results or sources support;
      source misread: a source is quoted or represented wrongly, or a citation is wrong;
      missing requirement: something the issue asked for is missing;
      readability: structure, size or clarity of the notebook, README or verdict;
      process: PR body, labels, branch, card fields, committed files;
      other: anything else.
      disclosed: true only if the worker's report already named this problem or limitation."""
    return REVIEW_INSTRUCTIONS, ReviewFindings


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    Each answer is saved in `answers/report/<comment id>.json` or `answers/review/<comment id>-<review id>.json` with
    OpenRouter's reported cost and the seconds taken, and reused on the next run. A call that fails four times is
    saved as a failure and counted as unanswered.
    """)
    return


@app.cell
async def _(REPORT_INSTRUCTIONS, REVIEW_INSTRUCTIONS, ReportClaims, ReviewFindings, finishes, issues):
    MODEL = "openrouter:anthropic/claude-sonnet-5.5"
    SETTINGS = OpenRouterModelSettings(temperature=0, max_tokens=3000, openrouter_usage={"include": True})

    async def ask(saved: Path, agent: Agent, text: str, slots: asyncio.Semaphore) -> None:
        answer = {"output": None, "usd": 0.0, "seconds": 0.0, "error": ""}
        async with slots:
            for attempt in range(4):
                t0 = time.time()
                try:
                    result = await agent.run(text, model_settings=SETTINGS)
                except Exception as e:  # rate limits, network errors, output that failed the schema
                    answer["seconds"] += time.time() - t0
                    answer["error"] = f"{type(e).__name__}: {e!s:.200}"
                    await asyncio.sleep(5 * (attempt + 1))
                    continue
                answer["seconds"] += time.time() - t0
                answer["usd"] += sum(
                    float((m.provider_details or {}).get("cost") or 0)
                    for m in result.new_messages()
                    if isinstance(m, ModelResponse)
                )
                assert isinstance(result.output, BaseModel), "the model answered with text, not the schema"
                answer["output"], answer["error"] = result.output.model_dump(), ""
                break
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(answer, indent=1, ensure_ascii=False))

    _calls = []  # (where the answer is saved, which call, prompt)
    for _id, _row in finishes.iterrows():
        _issue = f"ISSUE #{_row['number']}: {issues[_row['number']]['title']}"
        _calls.append((ANSWERS / f"report/{_row['id']}.json", "report", f"{_issue}\n\nREPORT:\n{_row['body']}"))
        if pd.notna(_row["review_id"]):
            _text = f"{_issue}\n\nWORKER REPORT:\n{_row['body']}\n\nMANAGER REVIEW:\n{_row['review']}"
            _calls.append((ANSWERS / f"review/{_row['id']}-{int(_row['review_id'])}.json", "review", _text))
    _missing = [c for c in _calls if not c[0].exists()]
    print(f"{len(_calls)} answers needed, {len(_missing)} not saved yet")
    if _missing and os.environ.get("OPENROUTER_API_KEY"):
        _agents = {
            "report": Agent(MODEL, output_type=ReportClaims, instructions=REPORT_INSTRUCTIONS, retries=2),
            "review": Agent(MODEL, output_type=ReviewFindings, instructions=REVIEW_INSTRUCTIONS, retries=2),
        }
        _slots = asyncio.Semaphore(8)
        _t0 = time.time()
        await asyncio.gather(*(ask(saved, _agents[kind], text, _slots) for saved, kind, text in _missing))
        print(f"asked {len(_missing)} in {time.time() - _t0:.0f} s")
    return (MODEL,)


if __name__ == "__main__":
    app.run()
