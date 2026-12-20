# EPA FOIA log PDFs to one table

**Question:** can EPA's FOIA request logs (26 PDFs on the [Historic FOIA Logs](https://www.epa.gov/foia/historic-foia-logs) page, FY2009 to FY2026) become one clean table of who asks EPA for what?

**Answer: yes. All 26 logs now make one table of 147,772 requests**, built in about 75 seconds of parsing at $0, with 98.8% of rows passing every check without review. Every log is a born-digital PDF printed from a spreadsheet, so no OCR is needed. The hard part isn't extraction. It's that **the public record has holes**: in five fiscal years, the logs hold 15,467 fewer requests than EPA reported receiving to the Department of Justice. FY2014 has no log. FY2017 starts on 28 November 2016. FY2018 stops at exactly 10,000 rows. FY2024's April is almost empty, and FY2025 is 6% short.

## Run it

```bash
./run.sh
```

It needs [uv](https://docs.astral.sh/uv/) and takes about 6 minutes, most of it the HTML exports. No API keys, no paid services, $0. `run.sh` runs three notebooks as scripts and exports them to HTML with their outputs:

1. [`1_inventory.py`](1_inventory.py): lists every log on the EPA page, downloads them to `data/` (git-ignored), checks for text layers, and compares printed totals with EPA's Annual FOIA Reports to DOJ.
2. [`2_extract.py`](2_extract.py): extracts three sample years and checks them against printed totals and a hand-checked answer key.
3. [`3_full_run.py`](3_full_run.py): runs a generalized parser over all 26 logs, checks each fiscal year's completeness, hand-checks the new layouts, and counts requests by organization.

To read them with outputs, open `outputs/*.html`, or run `uv run marimo edit 3_full_run.py`.

## Data

- **Logs:** the 26 PDFs on EPA's Historic FOIA Logs page, read live and downloaded at run time (17,006 pages). Not committed.
- **Outside answer key for counts:** EPA's [Annual FOIA Reports](https://www.epa.gov/foia/annual-reports) to DOJ, published as XML (FY2010 to FY2025). We take the agency-wide "requests received" figure.
- **Answer keys for fields:** [`answer_key.csv`](answer_key.csv) (45 rows from the three samples) and [`answer_key_full_run.csv`](answer_key_full_run.csv) (120 rows from the 12 files with new layouts, seed 353), read by hand from rendered pages. Names, organizations and description words are stored only as SHA-256 fingerprints, so the repo holds no personal data.

## Results: every fiscal year

Numbers from the last `./run.sh` (`outputs/full_run_by_year.csv`, per file in `outputs/full_run_by_file.csv`).

| FY | Files | Rows | EPA reported | Share | Pass without review | First received | Last received | Flag |
|---|---|---|---|---|---|---|---|---|
| 2009 | 1 | 10,281 | | | 99.94% | 2008-10-01 | 2009-09-30 | no report to compare |
| 2010 | 1 | 10,398 | 10,409 | 99.9% | 99.98% | 2009-10-01 | 2010-09-30 | |
| 2011 | 1 | 10,112 | 10,123 | 99.9% | 99.97% | 2010-10-01 | 2011-09-30 | |
| 2012 | 1 | 9,689 | 9,689 | 100.0% | 99.97% | 2011-10-03 | 2012-09-28 | |
| 2013 | 1 | 9,783 | 9,951 | 98.3% | 99.70% | 2012-10-01 | 2013-09-27 | |
| 2014 | 0 | 0 | 10,470 | 0% | | | | **no log** |
| 2015 | 1 | 10,764 | 10,910 | 98.7% | 99.83% | 2014-10-01 | 2015-09-29 | |
| 2016 | 1 | 10,258 | 10,403 | 98.6% | 99.84% | 2015-10-01 | 2016-09-29 | |
| 2017 | 1 | 9,157 | 11,518 | 79.5% | 99.69% | 2016-11-28 | 2017-09-29 | **starts late, under 98%** |
| 2018 | 1 | 10,000 | 11,364 | 88.0% | 99.88% | 2017-11-06 | 2018-09-28 | **round-number cap, starts late, under 98%** |
| 2019 | 1 | 8,845 | 8,869 | 99.7% | 81.91% | 2018-10-01 | 2019-09-30 | 1,600 dates not printed |
| 2020 | 1 | 6,851 | 6,891 | 99.4% | 99.93% | 2019-10-01 | 2020-09-30 | |
| 2021 | 1 | 6,425 | 6,485 | 99.1% | 99.97% | 2020-10-01 | 2021-09-30 | |
| 2022 | 1 | 6,666 | 6,636 | 100.5% | 99.88% | 2021-10-01 | 2022-09-30 | |
| 2023 | 1 | 6,524 | 6,588 | 99.0% | 99.91% | 2022-10-03 | 2023-09-29 | |
| 2024 | 4 | 6,779 | 7,551 | 89.8% | 99.94% | 2023-10-01 | 2024-09-30 | **Q3 starts late, under 98%** |
| 2025 | 4 | 8,151 | 8,651 | 94.2% | 99.90% | 2024-10-01 | 2025-09-30 | **under 98%** |
| 2026 | 4 | 7,089 | | | 99.89% | 2025-10-01 | 2026-09-30 | no report yet |

**Incomplete years** (under 98% of the reported count, a round-number row count, or a log starting or ending more than 7 days inside its period):

| FY | Missing vs reported | What the log shows |
|---|---|---|
| 2014 | 10,470 (all) | no log on EPA's page |
| 2017 | 2,361 (20%) | first request dated 2016-11-28: October and most of November 2016 are missing (87 November rows) |
| 2018 | 1,364 (12%) | exactly 10,000 rows, first dated 2017-11-06: an apparent export cap |
| 2024 | 772 (10%) | the Q3 log starts 2024-04-30, so April 2024 has 24 rows against about 550 in other months |
| 2025 | 500 (6%) | no date gap; every month is present, just thinner |

FY2013, FY2015 and FY2016 are 1.3% to 1.7% short (145 to 168 requests each), under the flag line. FY2022 holds 30 more rows than EPA reported. The annual report counts requests received and the log lists requests logged, so small gaps either way are expected. FY2009 and FY2026 have no annual report on EPA's page to compare with.

**Printed totals:** 8 of the 10 files that print one match it exactly. Two don't, and in both the gap is in EPA's total: FY2026 Q4 prints 1,868 and holds 1,867 request IDs and 1,867 received dates; FY2022 prints 6,677 (split over two lines, which notebook 1 first missed) and holds 6,666 received dates, our row count.

**Review queue: 1,759 of 147,772 rows (1.2%).** 1,600 of them are one source defect: **the FY2019 log prints `#########` instead of the date** for 1,600 requests (Excel's sign that the column was too narrow when the PDF was made). Those dates are not in the PDF. FY2017 drops the glyph "1" in places (`12/30/20 6`); we read the gap as "1" in 812 dates, and every repaired date falls inside the fiscal year. 153 request IDs appear in two consecutive quarterly files with different dates, so the table holds 147,618 distinct IDs.

**Hand check of the new layouts: 719 of 720 fields right** (120 random rows, 10 from each of FY2019, FY2020 and the 10 quarterly files from FY2024 Q2 on, FY2025 Q4 excepted; seed 353). Readers transcribed the rendered pages without seeing our output. The first comparison found 717 of 720. Two misses were ours to fix: the page title "3rd Quarter 2025 FOIA Log" leaked into 159 names and IDs in that file, and the key had "N/A" where the table, by rule, has a blank organization. The one remaining miss is an unprintable glyph in an FY2019 description that the reader could only mark as unknown. With 120 rows checked, the rule-of-three bound on the row error rate is about 2.5%.

## Results: who asks

[`outputs/organizations_by_year.csv`](outputs/organizations_by_year.csv) counts requests per fiscal year for the top 200 organizations, plus "(individual or none)" and "(all other organizations)". Names are merged by normalizing (case, punctuation, `&`, legal suffixes) and then by [`org_crosswalk.csv`](org_crosswalk.csv), 45 hand-accepted merges with a reason for each. Renames and acquisitions are kept separate, as are look-alikes that are different bodies ("Oversight Project" and "Project On Government Oversight").

- **E&E News** is the largest single requester across the whole run: 3,384 requests, 260 to 372 a year since FY2015.
- **18% of requests name no organization** (26,370), and 42% come from organizations outside the top 200 (62,050): the long tail of environmental consultants doing property due diligence. Merging cut 20,751 distinct organization spellings to 17,265.
- **Consultants rise and fall.** DAI Environmental filed 186 requests in FY2010 and none in FY2025. Whitestone Associates peaked at 260 in FY2018.
- **The Heritage Foundation and its Oversight Project**: none before FY2024, then 534 requests under "Heritage Foundation" in FY2024, and 480 (FY2025) and 398 (FY2026) under "Oversight Project". The crosswalk keeps the two names apart.

## What didn't work

- **Notebook 2's parser on the other 23 files** found 0 rows in FY2009-12 at first: their header labels are centred, so label positions are not column edges. It then got dates wrong in FY2017 and FY2019, lost names in FY2022 where the ID wraps across lines, and (found by the hand check) appended page titles to IDs and names in FY2025 Q3. `3_full_run.py` step 1 lists the four changes that fixed these.
- **A "centre-aligned" mode** for FY2019-20. FY2020's text looked centred in its cells; it is bottom-aligned, with long descriptions overflowing and printing over the next row. That text is garbled in the PDF itself ("incide t reports", "epo ts").
- **rapidfuzz `token_set_ratio`** to propose organization merges: every pair sharing the word "environmental" scored 87 or more. The notebook uses plain `ratio` (88 or more) plus "one name begins the other".
- From notebook 2: PyMuPDF's table finder on every page (slow, breaks on unruled pages), and regex ID counting on plain text (misses wrapped IDs).

## What this doesn't show

- **Descriptions where text overflows its cell** (FY2020, some FY2019) are as garbled as EPA's PDF. Counts, IDs, names, organizations and dates are unaffected.
- **Organizations outside the top 200** are normalized but not crosswalked. Corporate renames are not merged.
- **Topics** (what people ask for) aren't classified.
- **Requester names are personal**, and some are especially sensitive (inmates). The record-level table stays in `data/` and is never committed. The committed outputs are counts and organizations.

## What we looked at first

PyMuPDF `find_tables` (used only on page 1, for column edges) and pdfplumber `extract_tables` (no table found on unruled pages), then our word-to-column parser in `3_full_run.py` steps 1-2. rapidfuzz for proposing organization merges.
