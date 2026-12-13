# Does the printed-totals check hold up on a larger sample of scanned tables that print totals?

Issue [#330](https://github.com/fulton-ring/agent-content-demos/issues/330), a follow-up to
[#328](https://github.com/fulton-ring/agent-content-demos/issues/328) (`scanned-table-cell-placement`). That spike
added up each column a model extracted from an old scanned table and compared it with the total printed on the page.
The check flagged all 33 of its 42 column checks that held a wrong value, with no false alarms, but only 7 columns
could be checked. Here we draw 18 scanned NRC tables that print totals (120 checks), key them, read each with Claude
Haiku 5.5 two ways (page image, and Tesseract text then the model), and run the same check with no answer key.

**In short:**

- **The 33/33 mostly holds at scale.** On the Tesseract-text reads, the check caught **30 of 32 checks that held an
  error (94%, 95% CI 80-98%)**, in 11 of the 13 tables with errors. It caught every check with a value in the wrong
  cell (4/4) or a missing value (17/17), and 20 of 22 with a misread digit. **No false alarms** on the 184 correct
  reads of totals that add up on the page (0%, CI 0-2%).
- **The two misses hide inside the total's rounding.** Tesseract-then-Haiku read 1.9 as 1.93, and read a total of
  16.2 as "16."; both still round to the printed total. No miss came from swapped values or errors that cancel out.
  So 2 of 32 checks with errors (6%) left the sum looking right.
- **The printed total itself was misread on 11% of the Tesseract-text checks (12 of 108), and never from the page
  image.** Every misread total was caught, because the misread total no longer matched its parts.
- **The page image made no errors at all** on the 1,116 cells these checks use. So the catch rate above is for errors
  in the OCR-text route, where #328 found them too.
- **The bigger problem is the pages: 12 of the 120 printed totals (10%) don't equal their printed parts**, in 5 of
  18 tables, even after rounding to the total's last digit. Some are arithmetic slips (`1.0 + 0.6 + 2.2 = 3`; 79,591
  printed for 79,691). On these, the check flags a perfect read: it flagged all 24 reads there, 18 of them perfect.
  In use, about one flag in ten will point at the page, not the extraction.

Read the notebook top to bottom: [`totals_check.py`](totals_check.py) (`uv run marimo edit totals_check.py`, or
read it as plain Python). The run's printed output is in [`results/run-output.txt`](results/run-output.txt).

## Run it

```
./run.sh
```

You need [uv](https://docs.astral.sh/uv/) and `tesseract` (`apt install tesseract-ocr` or `brew install tesseract`).
The run downloads the 10 reports (73 MB) from OSTI and checks their hashes, runs Tesseract on the 18 pages, rescores
the model answers committed in `answers/`, and writes `results/`. It needs no API key and took about 2 minutes from a
clean checkout. Delete a file in `answers/` and set `OPENROUTER_API_KEY` to call the model again. Set
`REDRAW_SAMPLE=1` to redraw the report order from OSTI. Set `TOTALS_CHECK_OUTPUT_DIR` or `TOTALS_CHECK_RESULTS_DIR` to
move the downloads or the results.

**Cost:** the 36 model reads cost $0.032 (Haiku: 3.8 s a table from the image, 7.1 s from Tesseract text). Drafting
the answer key with Claude Sonnet 5.5 cost $0.38, outside the notebook. Total spend was under $0.50 of the $5 cap.

## Data

- **Reports:** NRC-sponsored reports with full text that OSTI lists for 1975-1989 with "NUREG" in the report
  number, less #328's 10: 78 reports in `random.Random(330)` order. A candidate page has a text-layer line starting
  with "total" and followed by numbers. We looked at candidate pages in seeded order and kept a table if the page is
  a scan, it prints a total that is the sum of parts printed on the same page, and it has at most 400 cells. We kept
  up to 3 tables per report. [`totals_key.json`](totals_key.json) lists all 49 pages looked at in 18 reports and why
  each was kept or passed over. Two TMI reports turned out to be retypeset text rather than scans and were dropped.
  Nine more were 744-cell computer printouts of counts by reactor year.
- **Tables:** 18 tables from 10 reports: decommissioning costs, doses and waste volumes, shipment records, fuel
  burnup counts, plant counts, a 1985 computer printout of radionuclide percentages. Tesseract's mean word
  confidence on the pages runs from 58 to 95. There are 120 checks: 90 column totals and 30 row totals (a "Total"
  column, a PWR subtotal), with 2 to 52 parts each.
- **Answer key:** Claude Sonnet 5.5, which isn't tested here, drafted each table from the page image. The AI
  worker then compared every part and total with a zoomed page image, and no cell needed correcting. One check is set
  aside because a digit in one of its parts is broken on the scan (it reads as 3 or 9).

**The check.** Add up what the model read for the parts. Blanks and placeholders count as 0, as a reviewer adding
up a column would count them. Round the sum to the last printed digit of the total the model read. The check flags
the read if the two differ or the model gave no total. This is #328's rule. Parts and totals sit at the right of a
row, so cells are matched counting from the right. Model rows are matched to key rows by order, or by label when the
counts differ.

## Results

Checks whose page adds up (108 per pipeline; Wilson 95% intervals):

| | Page image | Tesseract text |
|---|---|---|
| Checks with an error | 0 | 32 |
| Caught: any error | n/a | 30/32 = 94% (80-98%) |
| Caught: has a wrong cell | n/a | 4/4 (51-100%) |
| Caught: has a wrong digit | n/a | 20/22 = 91% (72-97%) |
| Caught: has a missing value | n/a | 17/17 (82-100%) |
| Tables with every error caught | n/a | 11 of 13 |
| False alarms on correct reads | 0/108 (0-3%) | 0/76 (0-5%) |
| Printed total misread | 0/108 (0-3%) | 12/108 = 11% (6-18%) |

Errors the check missed: 2, both under the total's rounding (`1.9` read as `1.93`; a total of `16.2` read as `16.`).
Where the page's own total is off (12 checks per pipeline), the check flagged 24 of 24 reads, 18 of them perfect.

The table-level count matters because the errors cluster. On one page Tesseract's text lost two whole columns (63 missing
values across its checks), and in one dose table it garbled the powers of ten (72 wrong values). The intervals treat each check as
independent, and they aren't.

## What this doesn't show

- **Image-read errors.** Haiku reading the page image made no errors here, so we couldn't test the check on them.
- **Other models, other runs.** One model, one run per pipeline, temperature 0.
- **Tables without totals.** Most scanned tables print no total (11 of #328's 13). This sample was chosen to have
  them, so it says nothing about how often the check can be used.
- **Which cell is wrong.** A failed check says a column or row is wrong, not which cell.
- **An AI-made key.** The key was drafted by one model and checked by eye by an AI worker, not by a person.
- **What we looked at first.** We reused #328's approach (rows and values left to right, its outcome labels and its
  rounding rule). Table-structure metrics such as TEDS and GriTS score whole tables, not sums. We found no library
  that checks extracted tables against printed totals, so the check is a few lines in the notebook.
