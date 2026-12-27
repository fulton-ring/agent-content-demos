import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")

with app.setup:
    import asyncio
    import csv
    import hashlib
    import html
    import json
    import os
    import re
    import time
    from decimal import Decimal
    from pathlib import Path

    import httpx
    import marimo as mo
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent, ModelRetry, RunContext
    from pydantic_ai.models.openrouter import OpenRouterModel
    from rank_bm25 import BM25Okapi

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("QUOTE_OUTPUT_DIR", HERE / "outputs"))
    RFQ_DIR = Path(os.environ.get("QUOTE_RFQ_DIR", HERE / "rfqs"))
    ANSWER_KEY = Path(os.environ.get("QUOTE_ANSWER_KEY", HERE / "answer_key.csv"))
    MODEL_NAME = os.environ.get("QUOTE_MODEL", "anthropic/claude-haiku-5.5")
    RUNS = int(os.environ.get("QUOTE_RUNS", "3"))
    BUDGET_USD = Decimal("5")
    SAMPLE_UNIT_PRICE = Decimal("50.00")
    CANDIDATES = 12
    PAGE_POLICY = "pick"


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    # A quote assistant built from a public catalog

    **The question.** Can a demo take a customer's RFQ email, match each line to a product in a company's
    *public* catalog, and draft a quote for a person to check, without the company's price list or ERP?

    **What counts.** The dangerous result is a line that is matched to the wrong product, or to a product
    that doesn't exist, *without being flagged*, because a busy rep may send it. A line flagged for a person
    when it could have been matched only costs a minute of review. So we score three things per line:
    correct, flagged (safe), and wrong-and-unflagged (dangerous).

    **The data.** A public door-hardware distributor's online catalog (Shopify's public `products.json`),
    about 800 products across hinges, closers, exit devices, deadbolts, levers, stops and push/pull plates.
    It is downloaded when the notebook runs, not committed. Six synthetic RFQ emails (24 lines) written in
    the styles RFQs arrive in: a GC estimator's bullet list, a restaurant owner's one-liner, a spec section.
    Four of the 24 lines are traps: an item the catalog doesn't carry, two invented part numbers, and a spec
    that no product meets. The answer key (`answer_key.csv`) was made by hand from the catalog. It accepts
    any product that meets every stated spec, so a line can have more than one right answer.

    The key had a fifth trap, a 10" x 34" stainless kick plate we believed the catalog didn't carry. The
    model matched it to a real product, `DEL-KP1034U32D`, on the first run: the key was wrong, not the model,
    and that line is now scored as a match.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 1. Download the catalog

    One row per product variant: SKU, title, brand, a spec excerpt from the description, and the URL of its
    product page, so every quoted line can be traced back to a page a person can open. The catalog's own
    web prices are dropped on purpose: the point is to work without the company's prices.
    """)
    return


@app.cell
def _():
    default_sources = [
        f"https://www.doorware.com/collections/{c}/products.json"
        for c in [
            "commercial-door-closers",
            "hinges",
            "door-stops-bumpers-and-holders",
            "don-jo-push-plates-and-kick-plates",
            "schlage-levers",
            "deadbolts",
            "pdq-exit-devices",
        ]
    ]
    sources = os.environ.get("QUOTE_CATALOG_SOURCES", " ".join(default_sources)).split()
    # The download is cached for the day in data/ (not committed), so reruns don't hit the store again.
    cache = (
        HERE
        / "data"
        / f"catalog-{hashlib.sha256(' '.join(sources).encode()).hexdigest()[:8]}-{time.strftime('%Y-%m-%d')}.json"
    )
    catalog: dict[str, dict[str, str]] = json.loads(cache.read_text()) if cache.exists() else {}
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0 (catalog demo)"}, timeout=30) as client:
        for source in [] if catalog else sources:
            store = source.split("/collections/")[0].split("/products.json")[0]
            for page_number in range(1, 11):  # bounded: at most 10 pages of 250 per source
                for attempt in range(6):  # the store rate-limits; back off and retry
                    response = client.get(source, params={"limit": 250, "page": page_number})
                    if response.status_code != 429:
                        break
                    time.sleep(int(response.headers.get("Retry-After", 0)) or 10 * (attempt + 1))
                response.raise_for_status()
                time.sleep(1)
                products = response.json()["products"]
                for product in products:
                    spec = html.unescape(re.sub(r"<[^>]+>", " ", product["body_html"] or ""))
                    for variant in product["variants"]:
                        variant_name = "" if variant["title"] == "Default Title" else variant["title"]
                        # Some stores publish no SKUs; the product handle and option name then identify the item.
                        sku = (variant["sku"] or "").strip() or f"{product['handle']}:{variant_name}"
                        catalog[sku] = {
                            "sku": sku,
                            "title": f"{product['title']} {variant_name}".strip(),
                            "brand": product["vendor"],
                            "spec": re.sub(r"\s+", " ", spec).strip()[:700],
                            "url": f"{store}/products/{product['handle']}?variant={variant['id']}",
                        }
                if len(products) < 250:
                    break
    assert len(catalog) > 20, f"catalog download returned only {len(catalog)} items"
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(catalog))
    catalog_items = list(catalog.values())
    mo.md(f"Downloaded **{len(catalog_items)} catalog items** from {len(sources)} catalog pages.")
    return catalog, catalog_items


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 2. Retrieval: narrow 800 products to 12 candidates per line

    A model can't read the whole catalog for every line, and it shouldn't be trusted to remember part
    numbers. Plain keyword search (BM25) over SKU, title, brand and spec text returns the 12 closest
    products. SKUs are indexed with and without the catalog's three-letter brand prefix, so a customer's
    "LCN 4040XP" finds `LCN-4040XP`.
    """)
    return


@app.cell
def _(catalog_items):
    def tokens(text: str) -> list[str]:
        return re.findall(r"[a-z0-9]+(?:[./][a-z0-9]+)*", text.lower())

    def item_text(item: dict[str, str]) -> str:
        bare_sku = item["sku"].split("-", 1)[-1]
        return f"{item['sku']} {bare_sku} {bare_sku.replace('-', '')} {item['title']} {item['brand']} {item['spec']}"

    index = BM25Okapi([tokens(item_text(item)) for item in catalog_items])

    def search(query: str) -> list[dict[str, str]]:
        scores = index.get_scores(tokens(query))
        best = sorted(range(len(catalog_items)), key=lambda i: -scores[i])[:CANDIDATES]
        return [catalog_items[i] for i in best]

    return (search,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 3. Two typed model calls per line

    **Extract.** One call turns the email into lines: quantity, the customer's words, any part number they
    gave, and the specs they stated. Its output is validated against a schema.

    **Match.** One call per line sees only the 12 candidates and must either pick one by its number or flag
    the line with a reason. The schema check rejects any pick that isn't one of the candidates, so the
    assistant *cannot* quote a part number that isn't in the catalog: the worst it can do is pick the wrong
    real product. It is told to flag when a stated spec isn't met, when the customer's part number isn't in
    the list, or when it is unsure.

    **Two policies for ties.** Often several products meet every stated spec (three ADA delayed-action
    closers, two 4-1/2" x .060 shims). A first run flagged all of those for a person. So the matcher runs
    under two policies and we compare them: **strict** flags a tie; **pick** chooses the most standard
    product and names the alternatives in its reason, for the reviewer to see.
    """)
    return


@app.cell
def _():
    class RfqLine(BaseModel):
        quantity: int = Field(ge=1)
        customer_text: str = Field(description="The line as the customer wrote it")
        part_number: str | None = Field(
            description="Manufacturer part or model number the customer gave, if any. Line labels such as "
            "HW-1 or 1. are not part numbers."
        )
        specs: list[str] = Field(description="Every requirement stated: size, finish, grade, material, door width")

    class LineMatch(BaseModel):
        candidate: int | None = Field(description="Number of the chosen candidate, or null when flagged")
        flag: bool = Field(description="True when a person must check this line")
        reason: str = Field(description="One sentence: why this product, or why flagged")

    model = OpenRouterModel(MODEL_NAME)
    extractor = Agent(
        model,
        output_type=list[RfqLine],
        instructions="Extract every product line requested in this RFQ email, in order. Do not add lines.",
    )
    rules = (
        "You match one line of a customer's request for quote to a distributor's catalog. "
        "You see numbered candidate products. Pick the candidate that meets every stated spec. "
        "Catalog SKUs start with a brand prefix (LCN-, SCH-, GLO-, PDQ-, DJO-...) that customers omit. "
        "Set flag=true and candidate=null when: no candidate meets every stated spec; the customer gave a "
        "part number that no candidate carries; the product type isn't among the candidates; or you are "
        "unsure. Never guess. A flagged line goes to a person, a wrong match may go to a customer. "
    )
    tie_rules = {
        "strict": "If more than one candidate meets every stated spec, flag the line.",
        "pick": (
            "If more than one candidate meets every stated spec, pick the most standard one (base model, "
            "standard finish) and name the alternatives in the reason."
        ),
    }

    def make_matcher(tie_rule: str) -> Agent[int, LineMatch]:
        matcher = Agent(model, output_type=LineMatch, deps_type=int, instructions=rules + tie_rule)

        @matcher.output_validator
        def candidate_exists(ctx: RunContext[int], output: LineMatch) -> LineMatch:
            if output.flag:
                return output
            if output.candidate is None or not 1 <= output.candidate <= ctx.deps:
                raise ModelRetry(f"candidate must be a number from 1 to {ctx.deps}, or flag the line")
            return output

        return matcher

    matchers = {policy: make_matcher(rule) for policy, rule in tie_rules.items()}
    return LineMatch, RfqLine, extractor, matchers


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 4. Draft a quote

    The one function the notebook calls more than once: for the six test RFQs, and for any RFQ you paste
    below. Lines are matched in parallel. Every unit price is the same **labeled sample price**, because the
    demo has no access to the company's price book; a real build reads prices from the ERP.
    """)
    return


@app.cell
def _(LineMatch, RfqLine, extractor, matchers, search):
    async def draft_quote(rfq_text: str, policy: str) -> dict:
        started = time.perf_counter()
        extracted = await extractor.run(rfq_text)
        lines: list[RfqLine] = extracted.output

        async def match_line(
            line: RfqLine,
        ) -> tuple[RfqLine, list[dict[str, str]], LineMatch, Decimal]:
            query = " ".join([line.customer_text, line.part_number or "", *line.specs])
            candidates = search(query)
            listing = "\n".join(
                f"{n}. {c['sku']} | {c['title']} | {c['brand']} | {c['spec']}" for n, c in enumerate(candidates, 1)
            )
            prompt = (
                f"Customer line (quantity {line.quantity}): {line.customer_text}\n"
                f"Part number given: {line.part_number or 'none'}\nStated specs: {'; '.join(line.specs) or 'none'}\n\n"
                f"Candidates:\n{listing}"
            )
            result = await matchers[policy].run(prompt, deps=len(candidates))
            return line, candidates, result.output, result.usage.cost or Decimal(0)

        matched = await asyncio.gather(*(match_line(line) for line in lines))
        quote_lines = []
        for line, candidates, decision, _ in matched:
            item = None if decision.flag or decision.candidate is None else candidates[decision.candidate - 1]
            quote_lines.append(
                {
                    "quantity": line.quantity,
                    "request": line.customer_text,
                    "sku": item["sku"] if item else None,
                    "title": item["title"] if item else None,
                    "url": item["url"] if item else None,
                    "flag": item is None,
                    "reason": decision.reason,
                    "sample_unit_price": None if item is None else str(SAMPLE_UNIT_PRICE),
                    "candidate_skus": [c["sku"] for c in candidates],
                }
            )
        cost = (extracted.usage.cost or Decimal(0)) + sum((m[3] for m in matched), Decimal(0))
        return {
            "lines": quote_lines,
            "seconds": time.perf_counter() - started,
            "cost_usd": cost,
        }

    return (draft_quote,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 5. Run the six RFQs against the answer key

    Each RFQ is drafted `QUOTE_RUNS` times (default 3) under each policy, because the same input can give
    different output.
    """)
    return


@app.cell
async def _(catalog, draft_quote):
    with ANSWER_KEY.open() as key_file:
        key = list(csv.DictReader(key_file))
    missing = [r for r in key if r["expected"] != "FLAG" and not set(r["expected"].split("|")) & catalog.keys()]
    assert not missing, f"answer-key SKUs no longer in the live catalog: {missing}"

    rfq_names = sorted({r["rfq"] for r in key})
    rfq_texts = {name: (RFQ_DIR / f"{name}.txt").read_text() for name in rfq_names}
    runs: list[dict] = []
    for _policy in ("strict", "pick"):
        for run in range(1, RUNS + 1):
            drafts = await asyncio.gather(*(draft_quote(rfq_texts[name], _policy) for name in rfq_names))
            runs.extend(
                {"policy": _policy, "run": run, "rfq": name, **draft}
                for name, draft in zip(rfq_names, drafts, strict=True)
            )
    total_cost = sum((r["cost_usd"] for r in runs), Decimal(0))
    assert total_cost < BUDGET_USD, f"spent ${total_cost}, over the ${BUDGET_USD} budget"
    return key, rfq_texts, runs, total_cost


@app.cell
def _(key, runs):
    scored = []
    for draft in runs:
        expected_lines = [r for r in key if r["rfq"] == draft["rfq"]]
        for n, expected in enumerate(expected_lines):
            got = draft["lines"][n] if n < len(draft["lines"]) else None
            accepted = set(expected["expected"].split("|"))
            should_flag = expected["expected"] == "FLAG"
            if got is None:
                outcome = "line missed"
            elif should_flag:
                outcome = "correct" if got["flag"] else "dangerous"
            elif got["flag"]:
                outcome = "flagged"
            else:
                outcome = "correct" if got["sku"] in accepted else "dangerous"
            scored.append(
                {
                    "policy": draft["policy"],
                    "run": draft["run"],
                    "rfq": draft["rfq"],
                    "line": expected["line"],
                    "case": expected["case"],
                    "expected": expected["expected"],
                    "got": None if got is None else ("FLAG" if got["flag"] else got["sku"]),
                    "outcome": outcome,
                    "answer_in_candidates": None
                    if should_flag or got is None
                    else bool(accepted & set(got["candidate_skus"])),
                    "reason": None if got is None else got["reason"],
                }
            )
        draft["extra_lines"] = max(len(draft["lines"]) - len(expected_lines), 0)
    return (scored,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ### Results by policy

    *Correct* counts a matchable line matched to an accepted product, or a trap line flagged.
    *Flagged* is a matchable line sent to a person (safe, costs review time). *Dangerous* is a wrong product,
    or a trap line quoted as if it were fine. *Retrieval recall* is how often an accepted product was among
    the 12 candidates the matcher saw.
    """)
    return


@app.cell
def _(runs, scored):
    summary = {}
    for policy in ("strict", "pick"):
        rows = [r for r in scored if r["policy"] == policy]
        policy_runs = [r for r in runs if r["policy"] == policy]
        matchable = [r for r in rows if r["expected"] != "FLAG"]
        traps = [r for r in rows if r["expected"] == "FLAG"]
        seconds = sorted(r["seconds"] for r in policy_runs)
        retrieved = [r["answer_in_candidates"] for r in matchable if r["answer_in_candidates"] is not None]
        cost = sum((r["cost_usd"] for r in policy_runs), Decimal(0))
        summary[policy] = {
            "lines_scored": len(rows),
            "correct": sum(r["outcome"] == "correct" for r in rows),
            "flagged_but_matchable": sum(r["outcome"] == "flagged" for r in rows),
            "dangerous": sum(r["outcome"] == "dangerous" for r in rows),
            "lines_missed": sum(r["outcome"] == "line missed" for r in rows),
            "extra_lines": sum(r["extra_lines"] for r in policy_runs),
            "matchable_correct": f"{sum(r['outcome'] == 'correct' for r in matchable)}/{len(matchable)}",
            "traps_flagged": f"{sum(r['outcome'] == 'correct' for r in traps)}/{len(traps)}",
            "retrieval_recall": f"{sum(retrieved)}/{len(retrieved)}",
            "cost_per_quote_usd": round(float(cost / len(policy_runs)), 5),
            "median_seconds_per_quote": round(seconds[len(seconds) // 2], 1),
            "max_seconds_per_quote": round(seconds[-1], 1),
        }
    by_case = [
        {
            "policy": policy,
            "case": case,
            "lines": sum(1 for r in scored if r["policy"] == policy and r["case"] == case),
            **{
                outcome: sum(
                    1 for r in scored if r["policy"] == policy and r["case"] == case and r["outcome"] == outcome
                )
                for outcome in ("correct", "flagged", "dangerous")
            },
        }
        for policy in ("strict", "pick")
        for case in sorted({r["case"] for r in scored})
    ]
    print(json.dumps({"model": MODEL_NAME, "runs_per_policy": RUNS, **summary}, indent=2))
    mo.vstack(
        [
            mo.ui.table([{"policy": k, **v} for k, v in summary.items()], selection=None),
            mo.ui.table(by_case, selection=None),
        ]
    )
    return (summary,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 6. Every line that wasn't right

    The failures are the article: what kind of line goes wrong, and whether it was caught.
    """)
    return


@app.cell
def _(scored):
    misses = [r for r in scored if r["outcome"] != "correct"]
    mo.ui.table(misses) if misses else mo.md("No misses in this run.")
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 7. Baseline: the same model without the catalog

    To show why the catalog step matters, the same model is asked to quote each RFQ with SKUs from memory.
    We count how many of the part numbers it writes exist in the catalog.
    """)
    return


@app.cell
async def _(catalog, rfq_texts):
    class GuessedLine(BaseModel):
        quantity: int
        sku: str = Field(description="The distributor SKU you would quote")

    guesser = Agent(
        OpenRouterModel(MODEL_NAME),
        output_type=list[GuessedLine],
        instructions="You are a door hardware distributor. Quote every line of this RFQ with your SKU.",
    )
    guesses = await asyncio.gather(*(guesser.run(text) for text in rfq_texts.values()))
    guessed_skus = [line.sku for g in guesses for line in g.output]
    real = sum(1 for sku in guessed_skus if sku in catalog)
    baseline = {
        "guessed_skus": len(guessed_skus),
        "exist_in_catalog": real,
        "cost_usd": float(sum((g.usage.cost or Decimal(0) for g in guesses), Decimal(0))),
    }
    print(json.dumps({"baseline_without_catalog": baseline}))
    mo.md(
        f"Without the catalog, **{real} of {len(guessed_skus)}** quoted SKUs exist in the catalog; "
        "every other one is a plausible-looking part number a customer could receive."
    )
    return (baseline,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 8. The demo page

    The page a prospect would see: the RFQ on the left, the draft on the right, each line linked to the
    catalog page it matched, flagged lines marked for a person, and every price labeled as a sample.
    It is written for the first run's drafts under the "pick" policy to `outputs/quote_page.html`.
    """)
    return


@app.cell
def _(baseline, rfq_texts, runs, scored, summary, total_cost):
    def page_section(name: str, draft: dict) -> str:
        rows = []
        for line in draft["lines"]:
            if line["flag"]:
                product = '<span class="rounded bg-amber-100 px-2 py-0.5 text-amber-900">Needs a person</span>'
                price = "-"
            else:
                product = (
                    f'<a class="text-blue-700 underline" href="{html.escape(line["url"])}">'
                    f"{html.escape(line['sku'])}</a><div class='text-slate-600'>{html.escape(line['title'])}</div>"
                )
                price = f'${line["sample_unit_price"]} <span class="text-xs text-rose-700">SAMPLE</span>'
            rows.append(
                f"<tr class='border-t align-top'><td class='p-2'>{line['quantity']}</td>"
                f"<td class='p-2'>{html.escape(line['request'])}</td><td class='p-2'>{product}</td>"
                f"<td class='p-2 text-slate-600'>{html.escape(line['reason'])}</td><td class='p-2'>{price}</td></tr>"
            )
        return (
            f"<section class='mb-10 grid grid-cols-1 gap-4 lg:grid-cols-3'><div class='rounded border bg-white p-4'>"
            f"<h2 class='mb-2 font-semibold'>{name}: RFQ as received</h2>"
            f"<pre class='whitespace-pre-wrap text-sm'>{html.escape(rfq_texts[name])}</pre></div>"
            f"<div class='rounded border bg-white p-4 lg:col-span-2'><h2 class='mb-2 font-semibold'>Draft quote "
            f"for review</h2><table class='w-full text-sm'><thead><tr class='text-left text-slate-500'><th class='p-2'>"
            f"Qty</th><th class='p-2'>Requested</th><th class='p-2'>Catalog match</th><th class='p-2'>Why</th>"
            f"<th class='p-2'>Unit price</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
            f"<p class='mt-2 text-xs text-slate-500'>Drafted in {draft['seconds']:.1f} s for "
            f"${draft['cost_usd']:.4f}.</p></div></section>"
        )

    first_run = [r for r in runs if r["run"] == 1 and r["policy"] == PAGE_POLICY]
    page = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Quote assistant demo</title>"
        "<script src='https://cdn.tailwindcss.com'></script></head><body class='bg-slate-50 p-8 text-slate-900'>"
        "<h1 class='text-2xl font-semibold'>Quote assistant: draft from a public catalog</h1>"
        "<p class='mb-2 text-slate-600'>Synthetic RFQs matched against a public online catalog. "
        "<strong class='text-rose-700'>All prices are sample placeholders, not quotes.</strong> "
        "A person approves every draft before it is sent.</p>"
        f"<p class='mb-6 text-sm text-slate-600'>Policy '{PAGE_POLICY}', over {RUNS} runs: "
        f"{summary[PAGE_POLICY]['correct']}/{summary[PAGE_POLICY]['lines_scored']} lines right, "
        f"{summary[PAGE_POLICY]['dangerous']} wrong and unflagged. Without the catalog, "
        f"{baseline['exist_in_catalog']}/{baseline['guessed_skus']} guessed SKUs existed.</p>"
        + "".join(page_section(r["rfq"], r) for r in first_run)
        + "</body></html>"
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "quote_page.html").write_text(page)
    (OUT / "results.json").write_text(
        json.dumps(
            {
                "model": MODEL_NAME,
                "runs_per_policy": RUNS,
                "total_cost_usd": float(total_cost + Decimal(str(baseline["cost_usd"]))),
                "summary": summary,
                "baseline": baseline,
                "lines": scored,
            },
            indent=2,
        )
    )
    mo.Html(page)
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## What didn't work, and what this doesn't show

    - **The strict policy sends too much to a person.** Flagging every tie left about a third of matchable
      lines for review, though each had a right answer. The pick policy, which names alternatives instead,
      fixed most of that without adding wrong matches in our runs.
    - **The model doesn't know trade shorthand.** It flags "4 x 16 push plate, stainless (630)" because the
      listing says "brushed stainless" and never "630", though 630 *is* satin (brushed) stainless. A real build
      needs a finish-code table (US26D = 626, US32D = 630) applied before matching, not left to the model.
    - **Retrieval was never the bottleneck here:** every accepted product was in the 12 candidates. A larger or
      messier catalog would test that harder.
    - **No prices, stock or lead times.** Every price is a placeholder. RFQ-01 says "lead time on the closers
      matters most", and the assistant can only say it doesn't know. That needs the ERP.
    - **Small, synthetic test set.** 24 lines written by us, not real RFQs; no PDFs, scans, drawings or
      attachments, which is how many RFQs arrive.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## 9. Paste your own RFQ

    Open the notebook with `uv run marimo run quote_assistant.py` to paste an RFQ and get a draft. Run as a
    script, it drafts the default text.
    """)
    return


@app.cell
def _():
    pasted = mo.ui.text_area(
        value="Please quote 12 ea 4-1/2 x 4-1/2 stainless ball bearing hinges and 2 LCN 4040XP closers.",
        full_width=True,
        rows=6,
    )
    pasted
    return (pasted,)


@app.cell
async def _(draft_quote, pasted):
    pasted_draft = await draft_quote(pasted.value, PAGE_POLICY)
    mo.ui.table(pasted_draft["lines"])
    return


if __name__ == "__main__":
    app.run()
