# When one of our AI agents says a job is done, what did it check?

Our research workers are Claude sessions that each work one GitHub issue in this repo and finish with a comment,
`Ready for review` or `Stopped at:`. A Research manager session then reviews the work: it re-runs a spike from a
clean checkout, or re-opens a reading worker's sources. This spike reads **every finish comment our workers have
posted (200)** and the manager review that followed each one (181), all of it public in this repo.

The card expected reports to **name what was done, but not what was left unchecked**. That turns out wrong.
The reports do name their gaps. What they miss is the errors the worker didn't know about.

## Run it

```bash
./run.sh
```

It needs [uv](https://docs.astral.sh/uv/). It reads the committed GitHub snapshot (`data/github_snapshot.json`)
and the saved model answers (`answers/`), so it runs in a few seconds once uv has installed the environment, with no key and no cost. It prints every
number below to `results/run_output.txt`. A model call is made only for an answer that isn't saved yet, which
needs `OPENROUTER_API_KEY`. `AUDIT_REFRESH=1 ./run.sh` (with `GITHUB_TOKEN`) pulls a fresh snapshot first.

Everything is in one marimo notebook, `audit.py`. Open it with `uv run marimo edit audit.py`.

## How it works

1. **Data.** GitHub's REST API: issues, issue and PR comments, PR reviews and PR commits for this repo
   (snapshot of 2026-12-23: 225 issues, 139 PRs, 886 comments and reviews). The audit's own issue, #362, is left out.
2. **Finding the reports.** Every comment is posted under one account, so authors are told apart by how a comment
   starts (`Worker started`, `Research manager review`, `Plan`...). A finish comment is any other comment that
   says `Ready for review` or `Stopped at`. Each is paired with the next manager review on its issue or its PR.
3. **What each report says.** A typed call (Pydantic AI, Claude Sonnet 5.5 on OpenRouter, temperature 0) lists
   the checks the report says it ran, whether it says it re-ran from a clean checkout, what it says it didn't
   check, and what failed.
4. **Whether the claim held.** A second typed call reads the report and the review together and lists every
   problem the reviewer found, its kind, whether it was blocking, and whether the report had already disclosed it.
   A *claim problem* is numbers that didn't reproduce, a run that failed, a claim stronger than its evidence, or a
   misread source.
5. **Checks from GitHub alone.** Dispatched runs that never posted a finish comment, and spike resubmissions with
   no new commit on the PR since the last `Ready for review` ("green but nothing changed").
6. **Hand labels.** 30 random reports labelled by hand on the four report fields, and 15 of their reviews on
   outcome, re-run and claim problems (`data/hand_labels_*.csv`, with a note per review).

## Results

**The model's labels mostly match the hand labels.** The model and the hand labels agree on 28/30 reports for
"names a check", 30/30 for "clean re-run", 26/30 for "names what it didn't check" and 29/30 for "names what
failed". On the reviews they agree 15/15 on outcome, claim problem and undisclosed claim problem, and 14/15 on
"re-ran". Every disagreement is the model saying yes where the hand label says no. On "didn't check", it counted
stated limits of a method as gaps. Read its 92% below as nearer the hand-labelled 77% (23 of 30).

**What the reports say** (200 finish comments, model labels):

| | all | reading research (60) | spikes (140) |
|---|---|---|---|
| name a check they ran on their own work | 88% | 73% | 94% |
| say they re-ran from a clean checkout | 65% | 5% | 91% |
| name what they didn't check | 92% | 93% | 91% |
| name what failed | 98% | 98% | 99% |
| **no check at all** | **12%** | **27%** | **6%** |

**Whether the claims held** (181 reports with a manager review after them):

- The reviewer re-ran the work or re-opened the sources for 179 (99%). It accepted 169, sent back 10, and sent 2
  to a founder.
- **150 of 181 (83%) had at least one claim problem the report hadn't disclosed.** Reviewers named 397 claim problems in all.
  201 were claims stated more strongly than the evidence. Reports had already disclosed 44 of the 397.
- Of the 122 reviewed spikes whose report said it re-ran from a clean checkout, the reviewer's own re-run found
  numbers that didn't reproduce or a failed run in 59 (48%). 35 of the 114 such problems are about run time, cost,
  memory or disk, not results.
- Only 10 of the 114 undisclosed reproduction problems were blocking, all on the first two spikes (#2, #16, Oct 15).

**Runs with no check at all, from GitHub alone:**

- 196 of 202 dispatched runs posted a finish comment (one is still running). 3 posted a report without the
  finish phrase, and 2 posted only a plan (#189, #326).
- "Green but nothing changed": **0 of 10** spike resubmissions came back with no new commit on the PR.

## What it shows

Our workers' reports are not the "done, and nothing else" the card worried about. Nearly every report lists what
failed and what it couldn't check, and most spikes say they re-ran from a clean checkout. The gap is somewhere
else. A report can only name the limits the worker knew about. When the manager independently re-ran or re-read
the work, it found something wrong that the report hadn't mentioned in 5 of every 6 cases. Usually that was a
claim worded more strongly than the evidence, a number that drifted, or a misread source, and usually it was
small enough to fix in review. So the useful line for a reader isn't "add a verified/unverified section to
your agent's report": ours already have one. It's that the report isn't the check. A second pass that re-runs
the work is what caught the problems. Without it they would have gone into articles.

**The strongest evidence against the card:** reports name their gaps (77 to 92%) and their failures (98%). Runs
that never report are rare (5 of 202), and "green but nothing changed" never happened. Blocking reproduction
failures were all in the first week. The share of reviewed reports with an undisclosed claim problem fell from
86% in October to 42% in December, but December has only 12 reviews.

## What it doesn't show

- **The reviewer is also an agent.** "The claim held" means the manager session found no problem, not that a
  person checked it. The manager can miss things too.
- **Hand labels are by the session that built this**, a Claude model reading each comment in full, not a person.
  The notes in `data/hand_labels_reviews.csv` let a founder check them quickly.
- **Problem kinds are coarse.** "Numbers did not reproduce" lumps a wrong count with a run time that varies by
  machine. The keyword count of timing and cost items above is rough.
- **Rules changed over time.** `AGENTS.md` and the Notion rules got stricter during these two months, so later
  reports were written under different instructions.
- **Only public text.** No private run logs. A run that went wrong silently and still reported well would only
  show up if the reviewer caught it.
- **Authorship is inferred from how a comment starts.** A worker comment that opens like a manager review would be
  misread. We found and fixed one case (#15).

## Cost and what didn't work

- 381 typed calls, $3.91 saved, 3.8 s per call, 0 failures. The total spend was $4.04 of the $5 budget. That
  includes $0.13 on 22 answers we threw away: 19 calls for reports with no review (a `None`/`NaN` check bug) and
  3 for wrong pairs.
- **The first pairing was wrong.** It matched a report to the review on any PR the report mentioned. That paired
  a reading verdict (#84) with the review of another spike it cited (PR #73). We found it while hand-labelling.
  Pairs now use only PRs whose title or body links the issue.
- **Looked at first:** the issue and PR APIs give no author split here, since everything posts under one account.
  We found no existing tool that grades agent completion reports. So the classification is two typed Pydantic AI
  calls, the same pattern as `second-pass-checker/`.

## Files

- `audit.py`: the notebook.
- `data/github_snapshot.json`: the GitHub snapshot.
- `data/hand_labels_reports.csv` and `data/hand_labels_reviews.csv`: the hand labels.
- `answers/report/`, `answers/review/`: saved model answers, with cost and time.
- `results/reports.csv`: one row per finish comment with every label.
- `results/review_problems.csv`: every problem reviewers named.
- `results/run_output.txt`: the printed output of the last run.
