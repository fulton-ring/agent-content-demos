# Extraction demo on sample documents

Can we show a back-office buyer extraction working on documents shaped like theirs, without their data? This demo makes its own sample documents: supplier invoices in three layouts and Schedule K-1s. It reads them with one vision model and checks them with a second. It flags values for a person, links every value to its place on the page, and writes the result as the file the buyer's system imports. Everything is scored against an answer key.

**The answer is yes, with a caveat.** On 27 sample pages the pipeline let no wrong value through in the two runs we logged, but a third run (the review re-run) let one through, because both models read an invoice's 0% VAT as a tax of 0 and so agreed. It flagged the planted supplier billing error every time, and placed every page link it was scored on. It cost about a cent a page. The demo works as a small static app: one review page per document, no uploads and no server. What it can't show is accuracy on a prospect's own files. The samples are ours, and the README and every page say so.

![The review screen: an invoice with its one flagged value, and each value linked to its box on the page](screenshots/1-invoice-A-371-scan1.png)

Read the three notebooks in order, each top to bottom (`uv run marimo edit 1_samples.py`, or read them as plain Python):

1. [`1_samples.py`](1_samples.py): the question, the three supplier layouts and their traps, the K-1s reused from [`k1-extraction-review-queue`](../k1-extraction-review-queue/), and the answer key with each value's box on the page.
2. [`2_extract.py`](2_extract.py): the typed schemas, the two models, the flag rules, and the per-prospect output layouts.
3. [`3_results.py`](3_results.py): scoring, page links, cost, every wrong value, the review screen, and what didn't work.

## Run it

```
./run.sh                # samples, both models, scoring, review pages (about 2 minutes, about $0.30)
./run.sh --screenshots  # also retakes screenshots/ (Playwright installs Chromium, or set CHROMIUM_PATH)
```

You need [uv](https://docs.astral.sh/uv/) and `OPENROUTER_API_KEY`, and a full checkout of this repo, because the K-1 samples come from running `../k1-extraction-review-queue/1_documents.py` as it is. That notebook downloads three public sample K-1s from their issuers' sites and two blank IRS forms from irs.gov, and checks their hashes. Nothing downloaded is committed. The first run on a fresh clone calls the models (about $0.30 and 2 minutes). Model answers are then saved under `output/answers/`, and a re-run reuses them. Delete that folder to call the models again. Set `DEMO_OUTPUT_DIR` to write somewhere other than `output/`.

It writes `output/results.md` (every table below), `output/import/*.csv` (the import files) and `output/review/index.html` (the review pages). `run.sh` copies the results and import files into [`sample_output/`](sample_output/).

## The documents

- **18 invoices** from three made-up suppliers, each drawn with two seeds as a clean print, an office scan and a bad scan. Supplier A puts invoice, customer and PO numbers in one box and shows a part payment, so Total and Balance due differ. Supplier B is a UK supplier printing dates day first. Supplier C's descriptions wrap onto two lines, a sales order number sits next to the PO, quantities carry units, and a remittance stub repeats the invoice number. On supplier A's second-seed invoices, line 2 is billed $10 more than quantity × price: a planted supplier mistake.
- **9 K-1s**: three real 1065 K-1 pages that Enviva Partners and The Blackstone Group publish as samples, with the K-1 spike's hand-keyed answer key; and six made-up 1120-S and 1041 K-1s from that spike's generator (clean, office scan, bad scan).
- **Labeling.** Every made-up page carries a red margin line, "SYNTHETIC SAMPLE - every name and number is made up", and the real K-1s say "PUBLIC ISSUER SAMPLE". The review page repeats the label above the record. Names are deliberately fake (Sampleton, Placeholder, Notreal), and the K-1 EINs start with `00-`, which the IRS doesn't assign.

## Results

From `./run.sh --screenshots` on a fresh clone of this branch on 2026-12-26. It took 2 minutes, and the model spend was $0.28. An earlier clean run that day gave the same headline numbers.

**The pipeline.** Gemini 3.8 Flash reads each page. Qwen 3.8 27B reads it again as the check: the pair that let nothing wrong through in eleven runs of our K-1 spike. A value is flagged when the two disagree or only one reports it, when an invoice doesn't add up, or when a K-1 box points to an attached statement. "Wrong but accepted" is the number that matters, because nobody looks at those values. The same saved answers are also scored with the roles swapped and with each model alone, which shows what the check is worth.

| Pipeline | Documents | Values right | Wrong values flagged | Wrong but accepted | False flags |
|---|---|---|---|---|---|
| **Gemini reads, Qwen checks** | 18 invoices | **446 of 446** | 0 of 0 | **0** | 5 |
| **Gemini reads, Qwen checks** | 9 K-1s | **129 of 129** | 0 of 0 | **0** | 9 |
| Qwen reads, Gemini checks | 18 invoices | 441 of 446 | 5 of 5 | 0 | 0 |
| Qwen reads, Gemini checks | 9 K-1s | 125 of 132 | 7 of 7 | 0 | 5 |
| Gemini alone, rules only | 18 invoices | 446 of 446 | 0 of 0 | 0 | 0 |
| Gemini alone, rules only | 9 K-1s | 129 of 129 | 0 of 0 | 0 | 6 |
| Qwen alone, rules only | 18 invoices | 441 of 446 | 0 of 5 | 5 | 0 |
| Qwen alone, rules only | 9 K-1s | 125 of 132 | 0 of 7 | 7 | 5 |

- **Planted billing error:** flagged on all 3 invoices that carry it ("quantity × unit price isn't the amount"). It is the one flagged value in the screenshot above.
- **Flagged-value catch rate:** the second-model check flagged every wrong value in every direction and run: 12 of 12 for Qwen as reader in this run, and 16 of 16 in the earlier clean run. Across the two runs made while building, Gemini made 4 mistakes and all 4 were flagged (see *What didn't work* in `3_results.py`). Without the check, rules alone caught none of them. The review re-run found the limit: 574 of 576 values right, and 15 of 16 wrong values flagged. The miss was invoice B-371 `tax`, where both models read VAT 0% as 0 instead of none, so they agreed and nothing was flagged. The check cannot catch an error both models make. Planted traps are how we find those.
- **Review load:** 20 flags on 575 values. Of those, 3 are the planted error and 6 are K-1 boxes that point to a statement, which go to a person by design. The other 11 are Qwen misreading or mislabeling something Gemini got right: dates read day first on a US supplier's invoice, and K-1 code letters written into the box number.
- **Page links:** 498 of 498 landed on the value (446 invoice values and 52 made-up K-1 values; the real K-1s have no boxes in their key). A link lands if the centre of Gemini's box is inside the key's box, widened by 1.5% of the page to allow for scan rotation.
- **Cost and time:** $0.0111 per invoice and $0.0093 per K-1 for both models together. The models run in parallel, so a page takes about 8 to 10 seconds.

`sample_output/results.md` has the breakdown by layout and scan quality and the list of every wrong value. `sample_output/ap_bill_import.csv` and `k1_import.csv` are the import files from this run.

## What it answers on the card

- **Which document types and layouts matter.** From the prospect evidence on the card, supplier invoices into an AP or ERP bill import come first: invoice capture, coding and matching come up most often. K-1s into tax software matter for the CPA firms. We built those two. Purchase orders, statements and bank reconciliation are the same engine with another schema and layout, and aren't built here.
- **Is one generic demo enough?** For the engine, yes. A prospect's version is their suppliers' layouts drawn as samples (a few lines in `1_samples.py`) plus an entry in `layouts.json` naming their import's columns. What a generic demo can't show is the client-specific part: GL or job coding from their vendor master, PO matching against their open POs, and the connector into their system. That is the paid work.
- **Uploads.** Left out on purpose, as the card asks. Our own samples carry no privacy risk, and the cost per page is known in advance.

## What it doesn't show

- **Accuracy on a prospect's own documents.** We drew these samples, so their layouts are cleaner and more regular than real supplier mail. The numbers say the pipeline works, not what its error rate would be on a client's files.
- **Run-to-run variation.** Gemini was perfect in both clean runs and made two mistakes in each of the two runs made while building. Four runs don't pin down an error rate (a fifth, the review re-run, had one accepted error), and Qwen's answers change from run to run.
- **Strict scoring of names.** A K-1 issuer name read together with its address counts as wrong, since it would go into the import file that way.
- **Coding, matching and posting.** No GL coding, PO matching or system connector. Statement amounts on K-1s aren't read (see the K-1 spike).
- **The day-first trap needs a disagreement to be caught.** Gemini got every UK date right by going on the address. No rule here checks date order.

## What we looked at first

[Pydantic AI](https://ai.pydantic.dev) for typed, validated model output; OpenRouter for both models; Gemini's documented [`box_2d` format](https://ai.google.dev/gemini-api/docs/image-understanding) for page boxes, so no OCR step is needed; ReportLab and the K-1 spike's generator and scan simulation for the samples; Playwright for screenshots. The review page is about 25 lines of HTML, so it uses no UI framework.

## Files

- `1_samples.py`, `2_extract.py`, `3_results.py`: the demo, as three marimo notebooks
- `values.py`: how two values are compared, shared by the check in `2_extract.py` and the scoring in `3_results.py`
- `layouts.json`: the two output layouts (AP bill import, K-1 import); a new prospect is a new entry
- `sample_output/`: results and import files from the run above
- `screenshots/`: review pages from the run above, an invoice with its flagged value and a made-up K-1 scan
- `run.sh`, `pyproject.toml`, `uv.lock`: the one command and its pinned environment
