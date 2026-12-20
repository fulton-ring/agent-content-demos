# Hidden data center deals: do public filings show the size before the vote?

When a data center comes to a county under a code name, a new LLC or several small filings, can a resident still
find out **how big** it is (megawatts or acres) from some other public filing **before** the first local vote that
commits to it?

**Short answer: acres usually, megawatts rarely, and with little warning.** In 9 of the 14 sampled cases where
the vote has happened, a record posted by a public body showed acres or MW before the vote. Megawatts were
openly visible before the vote in only 4 of 14. The median warning was 36 days. The filings people expect to give
the size away (air permits, utility dockets) came **after** the vote in every held case we found.

## How to run

```bash
./run.sh
```

Needs [uv](https://docs.astral.sh/uv/) and internet access (it downloads the tracker CSV). It runs
`notebook.py` as a script and writes `outputs/`. To read it as a notebook: `uv run marimo edit notebook.py`.

## What it does

1. Downloads the [MaxIntel Data Center Secrecy Tracker](https://maxintel.org/data-center-secrecy-tracker-2026.html)
   (CC BY 4.0). It had 49 rows on 19 December 2026.
2. Drops 12 rows that are not about one local project (congressional letters, statewide surveys, NDAs across several
   cities). From the 37 left it draws 20 with a fixed seed (345), so the sample isn't hand-picked.
3. Reads `research/case_<id>.json`: one file per sampled case with the key vote, every filing we found that gave a
   size (date, MW, acres, link, quote), the size that came out later, and what we searched without result. These
   were researched from public sources for this spike (113 filings, 83 giving MW or acres).
4. Scores each filing as before, after, or same day/unclear relative to the vote. It also tags how a resident could
   reach it: `posted` by a public body, `company` (the developer's own release or presentation), `records_request`,
   or `news_only`.
5. Writes the per-case table, the filings table, a count by filing type and a timeline chart.

`CHECKLIST.md` is the reusable product: where to look, in the order the records showed size in this sample.

## Results (from `outputs/headline.json`)

| Of 14 cases where the vote has happened | Cases |
|---|---|
| a posted public record showed MW or acres before the vote | 9 |
| ... counting developer statements too | 9 |
| ... counting records that came out only by records request | 10 |
| any MW figure openly visible before the vote | 4 |
| median days from first open size record to vote | 36 |

Where acres were visible before the vote, the median early figure was the full acreage that came out later (ratio
1.0). The range ran from 20% (Botetourt, VA: 63 of 313 acres) to more than the final site. For the four cases with
early MW, the figure matched the later load.

The other 6 cases have no vote yet (scheduled, or none). In 5 of them the size is open today. Eldon, MO is the
exception: its 50 MW sat in officials' emails until a resident's records request.

Which records gave size first (`outputs/by_filing_type.csv`): a zoning application or agenda item in 5 of the 9
cases, a port economic-development agenda in 1, utility will-serve letters filed with a zoning application in 1,
and a land sale or annexation record in 2. Air permits were never the first
open size record before a vote. All 9 air-permit filings we found came after the vote, came out only by records
request, or are dated only to the month of the vote.

![timeline](outputs/timeline.png)

## What it doesn't show, and what failed

- **"Size visible" is generous.** In 3 of the 9 cases the pre-vote record gave acres but not the use: Farmington, MN
  annexed school land with no stated use; Temple, TX created a reinvestment zone for "Polmer LLC"; and Botetourt,
  VA rezoned 63 "speculative" acres.
- **No vote at all in some places.** West Virginia's HB 2014 lets the state certify a project with a confidential
  petition and no hearing (Putnam County). In Tucker County the state air permit was the only public step.
- **Five held votes had nothing open before them:**
  - Haskell and Shackelford counties, TX: the abatement hearing was the first step.
  - Douglas, GA: agreements were signed by email poll, then ratified.
  - Putnam County, WV: state certification.
  - Marengo and Hale counties, AL: the first figure was given at the voting meeting.
- **Some records were out of reach** for automated access: Louisiana's and Texas's environmental document systems,
  the Texas Comptroller's abatement database and the Port of Walla Walla packets. Those filings come from news
  accounts and are tagged `evidence: news`.
- **The key vote is a judgement call** for some cases (Farmington: annexation vs. rezoning; Boyce, LA: sub-district
  vs. PILOT). Each case file's `notes` gives the alternative.
- **The tracker needed correcting in places:**
  - Row dates are often article dates, not votes.
  - Morgan County's first rezoning was 391 acres, not about 550.
  - Haskell County merges two campuses.
  - Miami-Dade's company was announced by the developer with the mayor four months after the vote; the tracker
    says it came out only through records.
- **One research pass.** Each case was researched once by a Claude research agent, then tagged (access, MW type) and
  spot-checked by hand. Every filing has a link and a quote so it can be re-checked.
- **Small sample** (20 of 37) from a list built from news reports, so it leans toward cases that became news.

## What an article could honestly claim

- In most sampled cases, a county agenda packet or zoning application showed the acreage before the vote, often
  under the shell LLC's name.
- Megawatts are a different story: they were visible before the vote in under a third of cases (4 of 14).
- The power and air filings that reveal the full size, and often the company, mostly come months after the vote.
- Residents who want the size before a vote should read the full packet, check state regional-impact reviews (such
  as Georgia's DRI), and file a records request early.

## Files

- `notebook.py`: the marimo notebook (question, data, steps, results, failures)
- `research/case_*.json`: the hand-collected filings, one file per case
- `CHECKLIST.md`: the reusable checklist
- `outputs/`: `cases.csv`, `filings.csv`, `by_filing_type.csv`, `headline.json`, `timeline.png`, `run_log.txt`

Built first on what exists: the MaxIntel tracker for the case list, and each state's own permit, docket and agenda
systems for the filings. No tool we found already joins those by project, so the join is done by hand in the case
files.
