## Accuracy and flags

| Pipeline | Documents | Values right | Wrong values flagged | Wrong but accepted | False flags |
|---|---|---|---|---|---|
| Gemini reads, Qwen checks | 18 invoices | 446 of 447 | 0 of 1 (0%) | 1 | 2 |
| Gemini reads, Qwen checks | 9 K-1s | 128 of 129 | 1 of 1 (100%) | 0 | 10 |
| Qwen reads, Gemini checks | 18 invoices | 444 of 452 | 7 of 8 (88%) | 1 | 1 |
| Qwen reads, Gemini checks | 9 K-1s | 125 of 133 | 8 of 8 (100%) | 0 | 7 |
| Gemini alone, rules only | 18 invoices | 446 of 447 | 0 of 1 (0%) | 1 | 0 |
| Gemini alone, rules only | 9 K-1s | 128 of 129 | 0 of 1 (0%) | 1 | 6 |
| Qwen alone, rules only | 18 invoices | 444 of 452 | 0 of 8 (0%) | 8 | 1 |
| Qwen alone, rules only | 9 K-1s | 125 of 133 | 0 of 8 (0%) | 8 | 6 |

Planted supplier billing errors flagged by the headline pipeline: 3 of 3. They're read right, so they're not in the counts above as wrong values, and not counted as false flags either.
## Headline pipeline by layout and scan

| Layout | Scan | Values right | Wrong values flagged | Wrong but accepted | False flags |
|---|---|---|---|---|---|
| 1041 (made up) | 0 | 11 of 11 | 0 of 0 (n/a) | 0 | 0 |
| 1041 (made up) | 1 | 10 of 10 | 0 of 0 (n/a) | 0 | 0 |
| 1041 (made up) | 2 | 10 of 11 | 1 of 1 (100%) | 0 | 2 |
| 1065 (real) | 0 | 65 of 65 | 0 of 0 (n/a) | 0 | 8 |
| 1120S (made up) | 0 | 13 of 13 | 0 of 0 (n/a) | 0 | 0 |
| 1120S (made up) | 1 | 9 of 9 | 0 of 0 (n/a) | 0 | 0 |
| 1120S (made up) | 2 | 10 of 10 | 0 of 0 (n/a) | 0 | 0 |
| A | 0 | 52 of 52 | 0 of 0 (n/a) | 0 | 0 |
| A | 1 | 60 of 60 | 0 of 0 (n/a) | 0 | 0 |
| A | 2 | 52 of 52 | 0 of 0 (n/a) | 0 | 0 |
| B | 0 | 40 of 41 | 0 of 1 (0%) | 1 | 0 |
| B | 1 | 44 of 44 | 0 of 0 (n/a) | 0 | 0 |
| B | 2 | 40 of 40 | 0 of 0 (n/a) | 0 | 0 |
| C | 0 | 58 of 58 | 0 of 0 (n/a) | 0 | 2 |
| C | 1 | 42 of 42 | 0 of 0 (n/a) | 0 | 0 |
| C | 2 | 58 of 58 | 0 of 0 (n/a) | 0 | 0 |
## Page links (Gemini's boxes)

| Documents | Scan | Links that land on the value |
|---|---|---|
| invoices | 0 | 150 of 150 |
| invoices | 1 | 146 of 146 |
| invoices | 2 | 150 of 150 |
| made-up K-1s | 0 | 20 of 20 |
| made-up K-1s | 1 | 15 of 15 |
| made-up K-1s | 2 | 17 of 17 |

Missed links, by field: none
## Cost and time per document

| Documents | Gemini | Qwen | Both (the pipeline) |
|---|---|---|---|
| invoices | $0.0063, 9.3 s | $0.0051, 7.0 s | $0.0114 |
| K-1s | $0.0041, 7.0 s | $0.0045, 6.1 s | $0.0085 |
| all 27 | $0.0055, 8.5 s | $0.0049, 6.7 s | $0.0104 |

Total model spend for this run: $0.28. Responses with no reported cost: 0. Failed attempts, retried: 0.
## Wrong values

| Pipeline | Document | Field | Key | Got | Flagged because |
|---|---|---|---|---|---|
| Gemini reads, Qwen checks | invoice-B-371-scan0 | tax | None | 0 | **accepted** |
| Gemini reads, Qwen checks | 15-madeup-k1-1041 | payer_name | Meridian Basalt Family Trust | Meridian Basalt Family Trust 677 Sample Ave, Anytown, NY 10000 | the second model read Meridian Basalt Family Trust |
| Qwen reads, Gemini checks | invoice-B-371-scan0 | tax | None | 0 | **accepted** |
| Gemini alone, rules only | invoice-B-371-scan0 | tax | None | 0 | **accepted** |
| Gemini alone, rules only | 15-madeup-k1-1041 | payer_name | Meridian Basalt Family Trust | Meridian Basalt Family Trust 677 Sample Ave, Anytown, NY 10000 | **accepted** |
| Qwen alone, rules only | invoice-B-370-scan0 | tax | None | 0 | **accepted** |
| Qwen alone, rules only | invoice-C-370-scan0 | due_date | 2026-11-07 | 2026-07-11 | **accepted** |
| Qwen alone, rules only | invoice-C-370-scan0 | invoice_date | 2026-10-08 | 2026-08-10 | **accepted** |
| Qwen alone, rules only | invoice-B-371-scan0 | tax | None | 0 | **accepted** |
| Qwen alone, rules only | invoice-C-371-scan2 | line 6 amount | None | 171.38 | **accepted** |
| Qwen alone, rules only | invoice-C-371-scan2 | line 6 description | None | Bushing, bronze, flanged, 12 ID x 18 OD x 20 L | **accepted** |
| Qwen alone, rules only | invoice-C-371-scan2 | line 6 quantity | None | 38 | **accepted** |
| Qwen alone, rules only | invoice-C-371-scan2 | line 6 unit_price | None | 4.51 | **accepted** |
| Qwen alone, rules only | 02-enviva-2021-k1 | box 15 A | None | 67 | **accepted** |
| Qwen alone, rules only | 02-enviva-2021-k1 | box 15 B | None | -1 | **accepted** |
| Qwen alone, rules only | 02-enviva-2021-k1 | box 17 A | 67 | None | **accepted** |
| Qwen alone, rules only | 02-enviva-2021-k1 | box 17 B | -1 | None | **accepted** |
| Qwen alone, rules only | 15-madeup-k1-1041 | box 14 A | 42029 | None | **accepted** |
| Qwen alone, rules only | 15-madeup-k1-1041 | box 14A | None | 42029 | **accepted** |
| Qwen alone, rules only | 15-madeup-k1-1041 | box 9 B | 3794 | None | **accepted** |
| Qwen alone, rules only | 15-madeup-k1-1041 | box 9B | None | 3794 | **accepted** |
