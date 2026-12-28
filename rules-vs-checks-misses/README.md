# When one of our agents misses, does a written rule fix it?

Our research workers are Claude sessions that each work one GitHub issue in this repo. A Research manager
session reviews each one, re-running spikes from a clean checkout, and names every problem it finds. When a miss
repeats, the usual fix is a written rule in `AGENTS.md`, the internal instructions page or the issue. A few things
are enforced by code instead: the board dispatcher won't start a second worker within 6 hours, or before an
issue's `Not before` date.

The card (#374) expected that **most repeated misses come back unless a check or a hard limit enforces the fix,
and that the worst failures are silent.** This spike counts our own misses from public GitHub data to test that.

**Answer: half right.** Every kind of miss with a dated rule came back after the rule (10 of 10). But the line
isn't between rules and checks. It's between what a rule asks for. Rules that ask for a visible act (a PR title,
a `run.sh`, a plan comment) were followed 94 to 99% of the time with no check at all. Rules that ask an agent
to verify its own output ("numbers come from the run", "check every result") kept being broken at a steady rate.
Only the second agent's review, which is itself a check that runs, caught those. Silent failures were rare (4%
of misses) and a little more often blocking.

## Run it

```bash
./run.sh
```

It needs [uv](https://docs.astral.sh/uv/) and takes under a minute. It reads this repo's issues, comments, PRs
and label events from GitHub's API at run time (about 50 calls; set `GITHUB_TOKEN` to lift the 60-an-hour cap on
unauthenticated calls), joins them to the committed labels in `data/`, checks every project folder on disk, and
prints every number below to `results/run_output.txt`. No model calls, no cost. Everything is in one marimo
notebook, `rules_vs_checks.py` (`uv run marimo edit rules_vs_checks.py` to open it).

## The data

- **Misses the reviewer caught:** the 805 problems the manager named in 181 reviews of worker reports
  (Oct 15 to Dec 22), taken from the earlier spike `agent-report-audit/`, which had a model list them from public
  review comments. `data/misses.csv` has them with the review's id. The dates come from GitHub at run time.
- **Two hand labels on each:** the kind of miss (16 kinds) and whether it was **silent** (something failed but
  nothing raised, so the run or worker carried on as if it had worked). Four Claude sessions labelled 200 rows each
  using one written guide. I re-labelled a random 40 myself and agreed on 37 kinds and all 40 silent flags
  (`data/hand_check.csv`).
- **The fix for each kind** (`data/fixes.csv`): the rule in our own words, where it lives, and when it was
  added. `AGENTS.md` dates come from its git history. The internal instructions page keeps edit history only from
  December, so its rules have no date.
- **Rules a machine can check:** PR titles, branches and bodies, project folders on disk, worker comments and
  `move:*` label events, all read from GitHub or the checkout at run time.

## Results

**A. Misses the reviewer caught** (805 misses, 181 reviews: 101 in October, 67 in November, 13 in December)

| kind of miss | fix | misses | per 100 reviews Oct / Nov / Dec | came back after the fix |
|---|---|---|---|---|
| claim stronger than the evidence | rule, instructions page | 201 | 107 / 134 / 23 | yes (3 in Dec) |
| numbers don't match the run | rule, AGENTS.md Oct 15 | 124 | 71 / 72 / 31 | yes, 117 |
| source misread | rule, instructions page | 89 | 66 / 33 / 0 | not in Dec |
| hard to follow | rule, AGENTS.md Oct 17 | 75 | 28 / 54 / 85 | yes, 74 |
| run time, disk or cost wrong | rule, AGENTS.md Oct 15 | 58 | 27 / 40 / 31 | yes, 56 |
| silent error | rule, AGENTS.md Oct 15 | 31 | 14 / 25 / 0 | yes, 28 |
| run fails on a clean checkout | rule, AGENTS.md Oct 15 | 15 | 12 / 4 / 0 | yes, 14 |
| outside service, no retry | rule, AGENTS.md Oct 15 | 15 | 7 / 10 / 8 | yes, 15 |
| not repeatable | none | 42 | 27 / 21 / 8 | (no fix) |

The notebook prints all 17 rows. In summary:

- **No kind of miss got a check that runs before the review.** 15 kinds (730 misses) had a written rule and 2
  (75) had none. The only check was the review itself, which is how all 805 were found.
- **All 10 kinds with a dated rule in `AGENTS.md` came back after it.** 334 misses (41%) happened more than a day
  after the rule for their kind was in place. Of the 5 kinds whose rule has no date, only claims stronger than the
  evidence showed up again in December. December had only 13 reviews, so the others may just not have come up.
- **A new rule can raise the count.** The readability rule (Oct 17) is the only one with reviews on both sides:
  1 readability miss in 9 spike reviews before it, 72 in 121 after. The rule also gave the reviewer something to
  look for, so counts after a rule measure catching as much as happening.
- **Silent failures were 35 of 805 misses (4%).** 9% of them were blocking, against 6% of the rest. Workers had
  disclosed 6% of them before the review, against 14% of the rest. The worst in the sense that the worker didn't
  know. But too few to call them the worst failures overall.

**B. Rules a machine can check** (broken / checked; month the PR merged or the run started)

| rule | enforced by | Oct | Nov | Dec | all |
|---|---|---|---|---|---|
| PR title starts `Spike:` | written rule | 3/49 | 1/63 | 0/21 | 4/133 |
| PR body says `Closes #` | written rule | 2/49 | 0/63 | 0/21 | 2/133 |
| folder has no `run.sh` | written rule | 2/32 | 0/55 | 0/18 | 2/105 |
| `ruff` finds problems in the folder | written rule | 2/32 | 0/55 | 0/18 | 2/105 |
| README over 150 lines | written target | 6/32 | 2/55 | 0/18 | 8/105 |
| Python over 1,000 lines | written target | 20/32 | 15/55 | 4/18 | 39/105 |
| worker posted no plan | written rule | 10/107 | 2/78 | 0/24 | 12/209 |
| worker posted no finish | written rule | 0/107 | 2/78 | 0/24 | 2/209 |
| sent back more than twice | limit in words | | | | 1/7 issues |
| second worker within 6 hours | dispatcher code | | | | 1/209 |
| started before `Not before` | dispatcher code | | | | 0/7 |

Folder checks look at the folders as merged, after the manager's fixes. The one early second worker (#11, Oct 13)
was started by hand, outside the dispatcher. The issue sent back four times (#2) was the first spike.

## What it shows

A written rule was enough when it asked for something the agent does and can see: name the PR, add `run.sh`,
post a plan. Those were broken a few times in October and almost never after. A written rule was not enough when
it asked the agent to judge or verify its own output: that the numbers come from this run, that every result is
checked, that a claim isn't stronger than its evidence. Those kinds came back every month the rule was in place.
What stopped them reaching an article was a second agent that re-ran the work, not the rule. The one size
target nothing enforces (about 1,000 lines) was missed by 37% of folders.

For a reader: before adding another rule after a miss, ask whether the rule asks for an act or a judgement. If
it's a judgement about the agent's own work, plan for a check that runs, such as a re-run by a second agent, an
assert, or CI.

## What it doesn't show

- **No kind of miss had a check before review, so there's no direct rules-against-checks comparison** for the
  misses that matter. The coded checks we do have (the dispatcher) cover easy things.
- **Misses are what the reviewer found.** The reviewer is an agent and misses things. A rule may prevent misses
  we never see, and a new rule makes the reviewer look harder (see readability).
- **Fix dates for the instructions page are unknown** before December. December has only 13 labelled reviews.
- **Labels are by Claude sessions**, checked by a fourth on 40 rows, not by a person. "other" holds 33 misses.
- **Not counted:** 10 manager reviews after Dec 23 (no labels yet), founder review notes in Notion (allowed in
  aggregate by the issue, but a different reviewer; left for a follow-up), and `ty`, which needs each project's
  environment. `ruff` here is this spike's 0.17.1, not each project's pinned version.
- **Send-backs come from label events,** which GitHub keeps for 90 days.

## What I looked at first

The earlier spike `agent-report-audit/` already had every review problem listed, so this reuses its table rather
than calling a model again. GitHub's API has no author split (everything posts under one account), so
comments are told apart by how they start, as there. No existing tool labels agent misses by fix type.

## Files

- `rules_vs_checks.py`: the notebook. `run.sh`: the one command.
- `data/misses.csv`: 805 misses with kind and silent labels. `data/fixes.csv`: the fix for each kind.
- `data/reviewed_reports.csv`: the 181 reviews (the denominator). `data/hand_check.csv`: the 40-row hand check.
- `results/run_output.txt`: the printed output of the last run.
