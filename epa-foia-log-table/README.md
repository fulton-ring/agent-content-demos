# EPA FOIA log PDFs to one table

**Question:** can EPA's FOIA request logs (26 PDFs on the [Historic FOIA Logs](https://www.epa.gov/foia/historic-foia-logs) page, FY2009 to FY2026) become one clean table of who asks EPA for what?

**Answer from three sample years: yes, and more easily than expected.** Every log is a born-digital PDF printed from a spreadsheet, so no OCR is needed. A short word-position parser rebuilt all 22,494 sample requests in 8 to 12 seconds. Row counts match EPA's own printed totals exactly, and 45 of 45 hand-checked rows have their fields in the right columns. The hard part isn't extraction. It's that **the logs themselves are incomplete**: FY2014 has no log at all, and the FY2018 log stops at exactly 10,000 rows, missing about 1,364 requests.

## Run it

```bash
./run.sh
```

It needs [uv](https://docs.astral.sh/uv/) and takes about a minute. No API keys, no paid services, $0. `run.sh` runs the two notebooks as scripts and exports them to HTML with their outputs:

1. [`1_inventory.py`](1_inventory.py): lists every log on the EPA page, downloads them to `data/` (git-ignored), checks for text layers, and compares printed totals with EPA's Annual FOIA Reports to DOJ.
2. [`2_extract.py`](2_extract.py): extracts three sample years, checks every row, compares counts and a hand-checked answer key, and counts requests by organization.

To read them with outputs, open `outputs/1_inventory.html` and `outputs/2_extract.html`, or run `uv run marimo edit 2_extract.py`.

## Data

- **Logs:** the 26 PDFs on EPA's Historic FOIA Logs page, read live and downloaded at run time (17,006 pages). Not committed.
- **Outside answer key for counts:** EPA's [Annual FOIA Reports](https://www.epa.gov/foia/annual-reports) to DOJ, published as XML (FY2010 to FY2025). We take the agency-wide "requests received" figure.
- **Answer key for fields:** [`answer_key.csv`](answer_key.csv), 15 random rows per sample (seed 348), read by hand from rendered pages. Names and description words are stored only as SHA-256 fingerprints, so the repo holds no personal data.

## Results

Numbers from the last `./run.sh` (`outputs/sample_summary.csv`, `outputs/inventory_by_year.csv`).

**All 26 files**

| Check | Result |
|---|---|
| Fiscal years listed | FY2009 to FY2026; **FY2014 missing** (EPA told DOJ it received 10,470 requests that year) |
| Born-digital (text layer) | 26 of 26 files; no OCR needed |
| Printed total vs annual report | FY2010 10,398 vs 10,409; FY2011 10,112 vs 10,123; FY2012 9,689 vs 9,689. Most files from FY2013 onward print no total. |
| Column labels | 5 fields in the same order every sampled year; labels vary ("Tracking Number" / "Request ID") |
| Request ID schemes | change at least four times: `02-RIN-…-09` (2009), `01-FOI-…-10` (2010-12), `EPA-R7-2018-…` (2013-21), `2025-EPA-…` (2022+) |

**Three samples**

| Sample | Pages | Layout | Rows extracted | Printed total | EPA reported (year) | Pass without review | Hand check (15 rows × 6 fields) | Seconds (2 runs) |
|---|---|---|---|---|---|---|---|---|
| FY2010 | 511 | ruled, top-aligned | 10,398 | 10,398 | 10,409 | 10,396 (99.98%) | 89 / 90 | 1.8-2.3 |
| FY2018 | 963 | unruled, bottom-aligned | **10,000** | none | 11,364 | 9,988 (99.88%) | 90 / 90 | 4.6-7.1 |
| FY2025 Q4 | 324 | ruled, split across pages | 2,096 | 2,096 | 8,651 (whole year) | 2,096 (100%) | 90 / 90 | 2.0-2.3 |

![Counts against the answer keys](screenshots/counts_and_accuracy.png)

- **The FY2018 log is truncated.** It holds exactly 10,000 requests, the first dated 2017-11-06. October 2017 and early November are missing: 1,364 requests (12%) that EPA reported to DOJ. That looks like a 10,000-row export cap. Years with more than 10,000 requests need their row counts checked against the annual report.
- **Review queue: 14 rows of 22,494.** 13 have digits in the requester name, and all 13 look like correct extractions: prison inmates who wrote their inmate numbers with their names. One FY2018 row has no received date in the source. The queue's rules catch leaks between columns. In these samples they found none.
- **Hand check: 269 of 270 fields right.** The one miss is a description that wraps in the middle of a contract number ("EP-W-07-" / "023.") and comes out with a space at the break. With 45 rows checked, the honest claim is "no row-placement errors in 45". The rule-of-three upper bound on the row error rate is about 7%.
- **Full run:** the same code over all 17,006 pages would take 1.5 to 2 minutes on a 4-core machine (the notebook prints the estimate from that run's speed), at $0.
- **Who asks (orgs only, `outputs/top_organizations.csv`):** in FY2010 environmental consultants and data resellers lead (Pennoni, DAI Environmental, EDR). In FY2018, E&E News is first and 23% of requests name no organization. In FY2025 Q4, the Oversight Project filed 426 of 2,096 requests (20%), more than any other requester by far.

## What didn't work

- **PyMuPDF's table finder on every page** (`page.find_tables()`, our first try). In an exploration run, not part of `run.sh`, it found the right counts on the ruled files but took 150-190 s per file. On unruled FY2018 it took 452 s and split rows into 3 to 12 columns, keeping 9,655 IDs in the ID column. The notebook now uses it only on page 1, to find the column edges. Its last cell reruns it on 20 FY2018 pages (about 12 s, with rows of 4 and 5 columns) so the failure can be reproduced.
- **Our first header rule** dropped every line above a line made only of header words. A wrapped description reading just "request" counted as a header and lost 22 FY2010 requests. The printed total caught it, and the rule now looks only above a page's first ID line.
- **Counting IDs with a regex on plain text** (an exploration script, not committed) worked for 2009-2018 but found almost none for 2019, 2020 and 2024 Q2 onward, where the ID shares a text line with the name. Column positions are needed.

## What this doesn't show

- Only 3 of 26 files were extracted. The other 23 may hold layouts we haven't seen. The parser detects top- vs bottom-alignment from the data, not by year, but a new layout would need checking.
- Organization names are grouped by case and spacing only. "Whitestone Associates, Inc." and "Whitestone Associates Inc" count separately, and some names are cut off in EPA's own PDF ("…Environmental Stewardshi"). A per-organization ranking needs a crosswalk.
- Requester names are personal, and some are especially sensitive (inmates). The record-level table stays in `data/` and is never committed; the outputs are organization counts only.
- What people ask for (topics) isn't classified here. Descriptions are free text, often whole letters, and the FY2018 file has mojibake (`â€™`) printed in the PDF itself.

## What we looked at first

PyMuPDF `find_tables` (fails on unruled pages, see above) and pdfplumber `extract_tables` (found no table on FY2018's first pages in our exploration). The word-to-column parser is about 40 lines in `2_extract.py`, steps 2-3.
