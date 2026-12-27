# Monthly report drafted from public or sample data

Issue [#372](https://github.com/fulton-ring/agent-content-demos/issues/372). Can we generate, for one company, the
monthly report someone there builds by hand: from public data where it exists, and from labeled sample data where it
doesn't?

**Short answer:** yes for the mechanics, for less than 2 cents a draft. Both reports matched their sources on every
figure checked. Every number in six drafted summaries traced back to the inputs, and both reports flagged a real
disagreement between two sources. But public data covers few kinds of company, and where it does, it describes
something narrower than the report the owner actually builds. For a carrier, it's the safety record, not the monthly
financial package.

| | Public-data case | Sample-data case |
|---|---|---|
| Company | One motor carrier, USDOT 192068 (picked by a rule, see below) | "Example Home Services", made up |
| Data | FMCSA open data on data.transportation.gov, downloaded at run time | Synthetic GA4, Google Ads and Meta exports, generated with a fixed seed |
| Report | Monthly roadside inspection report, November 2026 | Monthly marketing client report, November 2026 |
| Figures checked against source | **5 of 5** (counted again by the FMCSA API, and against a second FMCSA file) | **6 of 6** (computed again with SQL over the raw CSVs) |
| Drafts with a number not in the input | **0 of 3** | **0 of 3** |
| Flag between two sources | Daily inspection file has **60** November inspections; the SMS snapshot behind the public BASIC scores has **52** | GA4 recorded **0** leads on Nov 18-20 while the platforms reported **114**; Meta claims **1.42** leads per GA4 lead |
| Planted events found (answer key) | n/a | **3 of 3** |
| Model cost per draft | $0.0133 | $0.0147 |
| Time per report | 100 s (78 s of it waiting on the FMCSA API) | 20 s |

Numbers are from the run in `output/*-results.json` and `output/*-run.txt`, made from a clean clone with
`./run.sh`. Model: `anthropic/claude-sonnet-5.6` through OpenRouter. The whole spike spent under $0.25 of the $5 budget. A re-run overwrites those files; cost and time shift by a few percent and the FMCSA API time varies (a re-run took 54 s, not 100 s), but the checked figures and flags are the same.

![Carrier report](screenshots/carrier-report.png)

## Run it

```
./run.sh
```

Needs [uv](https://docs.astral.sh/uv/) and network access to data.transportation.gov. With `OPENROUTER_API_KEY`
set, it drafts each summary three times again (about $0.09 for both reports). Without it, it reuses the drafts saved
in `output/*-drafts.json`. It runs the number-check tests, then both notebooks as scripts, and writes:

- `output/carrier-report.html` and `output/agency-report.html`: the report pages (one file each, charts inline)
- `output/*-results.json`: checks, cost and timing; `output/sample-exports/`: the synthetic CSVs and `answer-key.json`

To read them as notebooks: `uv run marimo edit 1_carrier_report.py` (or `2_agency_report.py`). Set `CARRIER_DOT` and
`REPORT_MONTH=YYYY-MM` to build the carrier report for any carrier and month.

## How a report is built

Each notebook does the same five steps, top to bottom:

1. **Pull the data.** FMCSA files through the Socrata API, or the three sample exports as they'd come from each tool.
2. **Compute the metrics in code**, with each definition written next to it and shown on the page. This is the
   per-company part: which inspection levels count toward an out-of-service rate (FMCSA's own convention,
   [OOS rates report](https://ai.fmcsa.dot.gov/downloadfile.axd/Enforcement_Programs_Roadside_Inspection_OOS_Rates.pdf)),
   or that this client's "lead" is a GA4 form submission, not what Meta reports.
3. **Check the figures against the source** by a second route that doesn't reuse the pandas code.
4. **Flag where two sources disagree**, with generic checks that don't read the answer key.
5. **Draft the "what changed" section.** One typed Pydantic AI call gets the metric table and the flags as JSON and
   returns a headline, three to five points (each naming the metrics it uses) and a note per flag. `report.py`
   then checks every number in the text. A point may only use numbers from the metrics it names, so a right number on
   the wrong metric fails (`tests/test_number_check.py`).

`report.py` holds what both notebooks share: the metric type, the model call, the number check and the HTML page.

## Which companies have public data about their own operations

The card's held prospects, by kind of business (no names here, the repo is public):

| Kind of company | Public data about its own operations | Enough for a monthly report? |
|---|---|---|
| Trucking carrier | FMCSA inspections, violations, crashes, fleet census, by USDOT number, updated daily | **Yes, for safety.** Not for the financial package (revenue per mile, margins), which is in the TMS and accounting system |
| Public library | IMLS Public Libraries Survey: circulation, visits, programs, per library system | **No.** Annual, and FY2024 files came out in June 2026 ([documentation](https://www.imls.gov/sites/default/files/2026-06/PublicLibrariesSurvey_FiscalYear2024_DataDocumentationandUsersGuide.pdf)). Good for a yearly peer comparison, not monthly. Board minutes and budgets are public but not data |
| Marketing agency (client reports) | None. GA4 and ad accounts are private | Sample data |
| Investment / wealth firm | SEC Form ADV: assets under management, accounts, once a year | Sample data for portfolio reporting |
| Accounting firm | None | Sample data |
| Home goods wholesaler or manufacturer | None at a useful grain | Sample data |

So one held prospect of eight has public data worth reporting on monthly, and only for part of its reporting.

## Does it read as "your report" or as a stunt?

Judged from the two pages, not tested with an owner:

- **The carrier report reads as theirs.** It names their USDOT number, their 60 inspections, their tire violations and
  the states they were stopped in, against the national rate for the same month. A safety manager would recognise
  every number. That is also its risk: unsolicited, it reads as "we looked you up". It compares a carrier with the
  national average without context (fleet mix, lanes), and its biggest finding is FMCSA's own lag.
- **The sample report reads as a template, but a convincing one.** Its value is the part no generic dashboard has:
  the client's lead definition, cost per lead using GA4 not the platforms, and the tracking-gap and over-claim flags.
  An owner can picture their own exports going in. Nobody will think it describes their business.
- **The best demo is probably both together:** the public page shows we can reach their real data; the sample page
  shows the report they actually asked for, built from exports they'd hand over.

## What didn't work, and failure cases

- **The FMCSA API is unreliable without an app token.** Calls often returned 429 or 503. The census file
  (`az4n-8mr2`) refused every request for half an hour, so the notebook reads fleet size from the SMS census file
  instead. Each call retries six times with backoff. A scheduled report would need an app token or the bulk CSVs.
- **The month just ended is not final.** The SMS snapshot stops at November 25. 1.2% of this carrier's inspections
  usually reach the file more than 26 days late. The report says so; it can't fix it.
- **The first version of the number check had false positives.** It rejected "part 395" and "part 393" in one draft
  because regulation numbers from metric labels weren't allowed. Fixed; the check now accepts numbers from labels
  and definitions.
- **The number check doesn't judge emphasis.** All six drafts used correct numbers, but two of three carrier headlines led
  with violation counts, and none with the vehicle out-of-service rate sitting above the national figure. A person still has to read it.
- **The "real change" answer-key check is loose.** It only tests that each draft mentions Google or the Services
  campaign. All three did, and named the conversion rate falling from 6.6% to 4.3%.
- **Synthetic answer keys are circular for totals.** The SQL check proves the pipeline reads the files correctly,
  not that the generator is realistic. The planted events are the real test, and they're only as hard as we made them.

## What it doesn't show

- No owner has read either report. "Reads as theirs" is our judgment.
- The carrier is a stand-in. Not a prospect, just one picked by a rule: an active for-hire carrier with 30-60
  inspections in November 2026. The page shows only its USDOT number.
- No connection to real GA4 or ad accounts, and no scheduling, delivery or follow-up questions.
- Charts use matplotlib. Looker Studio, Databox, Supermetrics and Whatagraph already build charts and pull these
  exports. We didn't rebuild that; the spike is about the definitions, the cross-source flags and the checked summary.
