## Accuracy and flags

| Pipeline | Documents | Values right | Wrong values flagged | Wrong but accepted | False flags |
|---|---|---|---|---|---|
| Gemini reads, Qwen checks | 18 invoices | 446 of 446 | 0 of 0 (n/a) | 0 | 3 |
| Gemini reads, Qwen checks | 9 K-1s | 129 of 129 | 0 of 0 (n/a) | 0 | 12 |
| Qwen reads, Gemini checks | 18 invoices | 443 of 446 | 3 of 3 (100%) | 0 | 0 |
| Qwen reads, Gemini checks | 9 K-1s | 122 of 135 | 13 of 13 (100%) | 0 | 5 |
| Gemini alone, rules only | 18 invoices | 446 of 446 | 0 of 0 (n/a) | 0 | 0 |
| Gemini alone, rules only | 9 K-1s | 129 of 129 | 0 of 0 (n/a) | 0 | 6 |
| Qwen alone, rules only | 18 invoices | 443 of 446 | 0 of 3 (0%) | 3 | 0 |
| Qwen alone, rules only | 9 K-1s | 122 of 135 | 0 of 13 (0%) | 13 | 5 |

Planted supplier billing errors flagged by the headline pipeline: 3 of 3. They're read right, so they're not in the counts above as wrong values, and not counted as false flags either.
## Headline pipeline by layout and scan

| Layout | Scan | Values right | Wrong values flagged | Wrong but accepted | False flags |
|---|---|---|---|---|---|
| 1041 (made up) | 0 | 11 of 11 | 0 of 0 (n/a) | 0 | 2 |
| 1041 (made up) | 1 | 10 of 10 | 0 of 0 (n/a) | 0 | 1 |
| 1041 (made up) | 2 | 11 of 11 | 0 of 0 (n/a) | 0 | 0 |
| 1065 (real) | 0 | 65 of 65 | 0 of 0 (n/a) | 0 | 9 |
| 1120S (made up) | 0 | 13 of 13 | 0 of 0 (n/a) | 0 | 0 |
| 1120S (made up) | 1 | 9 of 9 | 0 of 0 (n/a) | 0 | 0 |
| 1120S (made up) | 2 | 10 of 10 | 0 of 0 (n/a) | 0 | 0 |
| A | 0 | 52 of 52 | 0 of 0 (n/a) | 0 | 0 |
| A | 1 | 60 of 60 | 0 of 0 (n/a) | 0 | 0 |
| A | 2 | 52 of 52 | 0 of 0 (n/a) | 0 | 0 |
| B | 0 | 40 of 40 | 0 of 0 (n/a) | 0 | 1 |
| B | 1 | 44 of 44 | 0 of 0 (n/a) | 0 | 0 |
| B | 2 | 40 of 40 | 0 of 0 (n/a) | 0 | 0 |
| C | 0 | 58 of 58 | 0 of 0 (n/a) | 0 | 0 |
| C | 1 | 42 of 42 | 0 of 0 (n/a) | 0 | 2 |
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
| invoices | $0.0063, 8.3 s | $0.0050, 8.0 s | $0.0113 |
| K-1s | $0.0041, 6.1 s | $0.0052, 12.5 s | $0.0092 |
| all 27 | $0.0055, 7.6 s | $0.0051, 9.5 s | $0.0106 |

Total model spend for this run: $0.29. Responses with no reported cost: 0. Failed attempts, retried: 0.
## Wrong values

| Pipeline | Document | Field | Key | Got | Flagged because |
|---|---|---|---|---|---|
| Qwen alone, rules only | invoice-B-370-scan0 | due_date | 2026-07-06 | 2026-07-07 | **accepted** |
| Qwen alone, rules only | invoice-C-371-scan1 | due_date | 2026-08-03 | 2026-03-08 | **accepted** |
| Qwen alone, rules only | invoice-C-371-scan1 | invoice_date | 2026-07-04 | 2026-04-07 | **accepted** |
| Qwen alone, rules only | 01-enviva-2018-k1 | box 15 A | None | NL | **accepted** |
| Qwen alone, rules only | 01-enviva-2018-k1 | box 15 B | None | 216999 | **accepted** |
| Qwen alone, rules only | 01-enviva-2018-k1 | box 15 L | None | 22 | **accepted** |
| Qwen alone, rules only | 01-enviva-2018-k1 | box 16 A | NL | None | **accepted** |
| Qwen alone, rules only | 01-enviva-2018-k1 | box 16 B | 216999 | None | **accepted** |
| Qwen alone, rules only | 01-enviva-2018-k1 | box 16 L | 22 | None | **accepted** |
| Qwen alone, rules only | 03-blackstone-2019-k1 | box 17 | STMT | None | **accepted** |
| Qwen alone, rules only | 13-madeup-k1-1041 | box 14 I | 12180 | None | **accepted** |
| Qwen alone, rules only | 13-madeup-k1-1041 | box 14I I | None | 12180 | **accepted** |
| Qwen alone, rules only | 13-madeup-k1-1041 | box 9 B | 2566 | None | **accepted** |
| Qwen alone, rules only | 13-madeup-k1-1041 | box 9B B | None | 2566 | **accepted** |
| Qwen alone, rules only | 14-madeup-k1-1041 | box 14 A | 41291 | None | **accepted** |
| Qwen alone, rules only | 14-madeup-k1-1041 | box 14A | None | 41291 | **accepted** |
