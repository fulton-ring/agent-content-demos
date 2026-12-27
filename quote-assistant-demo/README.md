# Quote assistant from a public catalog

**Question.** Can a demo take a customer's RFQ email, match each line to a product in a company's *public*
online catalog, and draft a quote for a person to check, without the company's prices or ERP?

**Answer.** Yes, for a company whose catalog is online with specs. Against a public door-hardware distributor's
catalog (about 800 products), the assistant got **67 of 72 lines right** over three runs of six synthetic RFQs,
flagged **every trap line** (invented part numbers, an item the catalog doesn't carry, a spec no product meets),
and quoted **no wrong product without a flag**. It costs **$0.0025 per quote** and takes about 6 seconds. Asked
to quote the same RFQs from memory, the same model wrote 24 part numbers, and only 2 of them exist in the catalog.

![The demo page: RFQ on the left, draft quote on the right, each line linked to its catalog page](outputs/quote_page.png)

## Run it

```bash
export OPENROUTER_API_KEY=...   # model spend for one run is about $0.09
./run.sh                         # or ./run.sh --screenshot to retake outputs/quote_page.png
```

The run overwrites the committed `outputs/results.json` and `outputs/quote_page.html`. Model answers vary by one or two lines per run (a re-run gave 68/72 for pick and 50/72 for strict, against the 67/72 and 49/72 below).

Needs [uv](https://docs.astral.sh/uv/). It runs `quote_assistant.py`, a [marimo](https://marimo.io) notebook,
as a script and writes `outputs/results.json` (every scored line) and `outputs/quote_page.html` (the demo page).
To read it step by step or paste your own RFQ: `uv run marimo edit quote_assistant.py`.

## How it works

1. **Catalog.** Downloads seven collections of a public Shopify store's `products.json` when it runs (cached
   for the day in `data/`, not committed): SKU, title, brand, spec text and product page URL. Web prices are
   dropped on purpose.
2. **Extract.** One typed model call (Pydantic AI, schema-validated) turns the email into lines: quantity,
   the customer's words, part number, stated specs.
3. **Retrieve.** BM25 keyword search returns the 12 closest catalog products for each line.
4. **Match.** One typed call per line picks a candidate by number or flags the line with a reason. A validator
   rejects any pick that isn't a candidate, so the assistant **cannot quote a part number that doesn't
   exist**; the worst it can do is pick the wrong real product.
5. **Draft.** Each line links to the catalog page it matched. Every price is a labeled `SAMPLE` placeholder.

Two policies for lines where several products meet every stated spec: **strict** flags them; **pick** chooses
the most standard one and names the alternatives in its reason.

Model: `anthropic/claude-haiku-5.5` on OpenRouter (`QUOTE_MODEL` to change it).

## Results

Six synthetic RFQs, 24 lines (`rfqs/`, `answer_key.csv`), each drafted 3 times per policy. A line is *correct*
if it matched a product that meets every stated spec, or if it was a trap and got flagged. *Dangerous* means a
wrong product, or a trap quoted as if fine. Numbers are from a run on a clean checkout, 2026-12-26.

| | strict | pick |
|---|---|---|
| Lines correct | 49 / 72 | **67 / 72** |
| Matchable lines matched | 37 / 60 | 55 / 60 |
| Trap lines flagged | 12 / 12 | 12 / 12 |
| Matchable lines flagged for a person (safe) | 23 | 5 |
| **Wrong and unflagged (dangerous)** | **0** | **0** |
| Right product among the 12 candidates | 60 / 60 | 60 / 60 |
| Cost per quote | $0.0025 | $0.0025 |
| Median / max seconds per quote | 6.3 / 9.0 | 6.1 / 8.1 |

Baseline without the catalog: 2 of 24 part numbers the model wrote from memory exist in the catalog.

**The five lines the pick policy still flagged** were all defensible: three times a 4" x 16" stainless push plate,
because the listing says "brushed stainless" and the RFQ says "630" (they are the same finish; the model
doesn't know the code); once "42 inch pair doors" (each leaf or the opening?); once a "modern" wall stop where
the catalog says "contemporary".

**Our answer key was wrong once.** It had a 10" x 34" stainless kick plate as "not in the catalog". The model
matched it to a real product on its first run. The key was fixed; it's in the notebook.

### One prospect's own catalog

The same notebook was pointed at one prospect's public store (about 26 products, no SKUs published) by setting
`QUOTE_CATALOG_SOURCES`, with two RFQs (9 lines) written for it. Pick policy: 26 of 27 lines right, 0 dangerous;
strict policy: 21 of 27, with 1 dangerous (it quoted a different product line in the requested finish). The
prospect isn't named here because the repo is public; the RFQs, key and numbers are on the private card. Per
prospect, the build was one environment variable plus about 30 minutes to write test RFQs and a key (support
for catalogs without SKUs, a two-line change, is now in the notebook).

## What it doesn't show

- **Prices, stock and lead times.** All placeholders. A real build reads these from the ERP, and pricing rules
  (margins, discounts) belong in code, not the model.
- **Real RFQs.** 24 lines we wrote; no PDFs, scans, drawings or attachments.
- **Custom or engineered parts.** Manufacturers who quote to a customer's drawing have no catalog to match.
- **Scale.** Retrieval was perfect on 800 products; a 50,000-SKU catalog would test it harder.
- **Trade shorthand.** Finish codes (US26D = 626, US32D = 630) should be a lookup table, not left to the model.

## Where the data comes from

- Catalog: a public door-hardware distributor's online store, read through Shopify's public `products.json`
  endpoint when the notebook runs. Its prices are not used.
- RFQs and answer key: synthetic, written for this demo. Names in them are made up.

## What we looked at first

Pydantic AI for typed model calls with output validators, `rank-bm25` for retrieval, marimo for the notebook,
Shopify's public product JSON instead of scraping pages. No new matching code beyond prompts and the validator.
