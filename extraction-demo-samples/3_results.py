import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")

with app.setup:
    import html
    import json
    import os
    from pathlib import Path

    import marimo as mo

    from values import same

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("DEMO_OUTPUT_DIR", HERE / "output"))
    HEADLINE = "Gemini reads, Qwen checks"


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    # 3. Scoring, and the review screen

    `2_extract.py` wrote every pipeline's record and flags to `output/extracted.json`. This notebook scores them
    against the answer key from `1_samples.py`, checks that each page link lands on the value, adds up the cost, lists
    every value that came out wrong, and builds the review screen a buyer would see. Everything it prints is also
    written to `output/results.md`.
    """)
    return


@app.cell
def _():
    answer_key = json.loads((OUT / "answer_key.json").read_text())
    records = json.loads((OUT / "extracted.json").read_text())
    spent = json.loads((OUT / "spent.json").read_text())
    report: list[str] = []
    return answer_key, records, report, spent


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## What counts as right

    A field is scored if it's on the answer key with a value, or if the pipeline reported it. So a value read into a
    box that's blank on the key is wrong, and a key value the pipeline never reported is wrong (it reads as blank in
    the import file). A wrong value is **caught** if it's flagged for review; otherwise it's **wrong but accepted**,
    the number that matters, because nobody looks at it. A right value that's flagged is a **false flag**: it costs a
    reviewer a few seconds, nothing more.

    **Page links.** For each right value whose place on the page is in the key, the link *lands* if the centre of the
    box the model gave is inside the key's box, widened by 1.5% of the page each way. The widening allows for the
    scans being rotated up to 1.8°, which moves text off the box it was drawn in. The real K-1s have no boxes in the
    key, so their links aren't scored.
    """)
    return


@app.cell
def _(answer_key, records):
    def inside(model_box: list[float], key_box: list[float], pad: float = 15) -> bool:
        x, y = (model_box[0] + model_box[2]) / 2, (model_box[1] + model_box[3]) / 2
        return key_box[0] - pad <= x <= key_box[2] + pad and key_box[1] - pad <= y <= key_box[3] + pad

    scored: dict[str, list[dict]] = {}
    for _p, _recs in records.items():
        scored[_p] = []
        for _doc, _key in answer_key.items():
            _rec = _recs[_doc]
            _want = {" ".join(n.replace("*", "").split()): v for n, v in _key["fields"].items()}
            for _name in sorted({n for n, v in _want.items() if v["value"] is not None} | set(_rec["values"])):
                _w, _g = _want.get(_name, {}), _rec["values"].get(_name)
                _right = _g is not None and _w.get("value") is not None and same(_w["value"], _g["value"])
                _landed = inside(_g["box"], _w["box"]) if _right and _w.get("box") and len(_g["box"]) == 4 else None
                scored[_p].append(
                    {"doc": _doc, "kind": _key["kind"], "layout": _key["layout"], "scan": _key["scan_level"],
                     "field": _name, "want": _w.get("value"), "got": None if _g is None else _g["value"],
                     "right": _right, "flagged": _name in _rec["flags"], "why": _rec["flags"].get(_name, []),
                     "landed": _landed, "planted": _name in _key.get("planted", [])}
                )  # fmt: skip
    return (scored,)


@app.cell
def _(report, scored):
    def tally(rows: list[dict]) -> list[str]:
        wrong = [r for r in rows if not r["right"]]
        caught = sum(r["flagged"] for r in wrong)
        false = sum(r["flagged"] and r["right"] and not r["planted"] for r in rows)
        rate = f"{caught / len(wrong):.0%}" if wrong else "n/a"
        right = len(rows) - len(wrong)
        return [f"{right} of {len(rows)}", f"{caught} of {len(wrong)} ({rate})", str(len(wrong) - caught), str(false)]

    _head = "| Pipeline | Documents | Values right | Wrong values flagged | Wrong but accepted | False flags |"
    _lines = ["## Accuracy and flags", "", _head, "|---|---|---|---|---|---|"]
    for _p, _rows in scored.items():
        for _kind, _label in (("invoice", "18 invoices"), ("k1", "9 K-1s")):
            _cells = tally([r for r in _rows if r["kind"] == _kind])
            _lines.append(f"| {_p} | {_label} | " + " | ".join(_cells) + " |")
    _planted = [r for r in scored[HEADLINE] if r["planted"]]
    _lines += ["", "Planted supplier billing errors flagged by the headline pipeline: "]
    _lines[-1] += f"{sum(r['flagged'] for r in _planted)} of {len(_planted)}. They're read right, so they're not in the"
    _lines[-1] += " counts above as wrong values, and not counted as false flags either."
    report.extend(_lines)
    mo.md("\n".join(_lines))
    return (tally,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## By document

    The headline pipeline, broken down by supplier layout or K-1 kind and by scan quality (0 clean, 1 office scan,
    2 bad scan).
    """)
    return


@app.cell
def _(report, scored, tally):
    _rows = scored[HEADLINE]
    _groups = sorted({(r["layout"], r["scan"]) for r in _rows}, key=str)
    _lines = ["## Headline pipeline by layout and scan", ""]
    _lines += ["| Layout | Scan | Values right | Wrong values flagged | Wrong but accepted | False flags |"]
    _lines += ["|---|---|---|---|---|---|"]
    for _layout, _scan in _groups:
        _cells = tally([r for r in _rows if (r["layout"], r["scan"]) == (_layout, _scan)])
        _lines.append(f"| {_layout} | {_scan} | " + " | ".join(_cells) + " |")
    report.extend(_lines)
    mo.md("\n".join(_lines))
    return


@app.cell
def _(report, scored):
    _rows = [r for r in scored[HEADLINE] if r["landed"] is not None]
    _lines = [
        "## Page links (Gemini's boxes)",
        "",
        "| Documents | Scan | Links that land on the value |",
        "|---|---|---|",
    ]
    for _kind, _label in (("invoice", "invoices"), ("k1", "made-up K-1s")):
        for _scan in (0, 1, 2):
            _g = [r for r in _rows if r["kind"] == _kind and r["scan"] == _scan]
            _lines.append(f"| {_label} | {_scan} | {sum(r['landed'] for r in _g)} of {len(_g)} |")
    _misses = [r for r in _rows if not r["landed"]]
    _lines += ["", f"Missed links, by field: {', '.join(sorted({r['field'] for r in _misses})) or 'none'}"]
    report.extend(_lines)
    mo.md("\n".join(_lines))
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Cost and time

    The cost is what OpenRouter reported for every attempt, failed ones included. Time is each model's own wall
    time per page; the two models run at the same time, so a document takes as long as the slower one.
    """)
    return


@app.cell
def _(answer_key, report, spent):
    _lines = ["## Cost and time per document", "", "| Documents | Gemini | Qwen | Both (the pipeline) |"]
    _lines += ["|---|---|---|---|"]
    for _kind, _label in (("invoice", "invoices"), ("k1", "K-1s"), (None, "all 27")):
        _docs = [d for d, k in answer_key.items() if _kind in (None, k["kind"])]
        _usd = [sum(spent[d][i]["usd"] for d in _docs) / len(_docs) for i in (0, 1)]
        _sec = [sum(spent[d][i]["seconds"] for d in _docs) / len(_docs) for i in (0, 1)]
        _cells = [f"${u:.4f}, {s:.1f} s" for u, s in zip(_usd, _sec, strict=True)]
        _lines.append(f"| {_label} | {_cells[0]} | {_cells[1]} | ${sum(_usd):.4f} |")
    _total = sum(a["usd"] for pair in spent.values() for a in pair)
    _missing = sum(a["responses_without_cost"] for pair in spent.values() for a in pair)
    _failed = sum(a["failed_attempts"] for pair in spent.values() for a in pair)
    _lines += ["", f"Total model spend for this run: ${_total:.2f}. Responses with no reported cost: {_missing}. "]
    _lines[-1] += f"Failed attempts, retried: {_failed}."
    report.extend(_lines)
    mo.md("\n".join(_lines))
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Every value that came out wrong

    The headline pipeline's wrong values, and every value a pipeline accepted that was wrong. This is the list to read
    before claiming anything: it says which mistakes the check catches and which it can't.
    """)
    return


@app.cell
def _(report, scored):
    _lines = [
        "## Wrong values",
        "",
        "| Pipeline | Document | Field | Key | Got | Flagged because |",
        "|---|---|---|---|---|---|",
    ]
    for _p, _rows in scored.items():
        for _r in _rows:
            if _r["right"] or (_p != HEADLINE and _r["flagged"]):
                continue
            _why = "; ".join(_r["why"]) if _r["flagged"] else "**accepted**"
            _lines.append(f"| {_p} | {_r['doc']} | {_r['field']} | {_r['want']} | {_r['got']} | {_why} |")
    report.extend(_lines)
    (OUT / "results.md").write_text("\n".join(report) + "\n")
    mo.md("\n".join(_lines))
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## The review screen

    What a buyer sees: the page on the left, the record laid out on the right, and every value linked to its box on
    the page (hover a row to highlight it). Flagged values are amber with the reason, and they're the only ones a
    person has to look at. It's one static page per document under `output/review/`, with an index; nothing is
    uploaded and nothing runs on a server. `./run.sh --screenshots` saves two of them to `screenshots/`.
    """)
    return


@app.cell
def _(answer_key, records):
    PAGE = """<!doctype html><meta charset="utf-8"><title>{title}</title><style>
    body{{font:14px system-ui,sans-serif;margin:0;display:flex;gap:16px;padding:16px;background:#f6f6f4}}
    .page{{position:relative;width:640px;flex:none;align-self:flex-start;box-shadow:0 1px 4px #0003}}
    .page img{{width:100%;display:block}}
    .box{{position:absolute;border:2px solid #2563eb55}} .box.flag{{border-color:#d97706;background:#f59e0b22}}
    .box.on{{border-color:#2563eb;background:#2563eb33}} table{{border-collapse:collapse;width:100%;background:#fff}}
    td,th{{padding:4px 8px;border-bottom:1px solid #e5e5e5;text-align:left;vertical-align:top}}
    tr.flag{{background:#fef3c7}} tr:hover{{background:#dbeafe;cursor:pointer}} .why{{color:#92400e;font-size:12px}}
    .label{{color:#b91c1c;font-weight:600}} h1{{font-size:18px;margin:0 0 4px}}</style>
    <div class="page">{boxes}<img src="../pages/{doc}.png"></div>
    <div style="flex:1"><h1>{title}</h1><p class="label">{label}</p>
    <p>{n} values read by {reader}, checked by {checker}. <b>{nf} flagged for review.</b></p>
    <table><tr><th>Field</th><th>Value</th><th>Printed</th></tr>{rows}</table></div>
    <script>document.querySelectorAll('tr[data-i]').forEach(r=>{{const b=document.getElementById('b'+r.dataset.i);
    r.onmouseenter=()=>b&&b.classList.add('on');r.onmouseleave=()=>b&&b.classList.remove('on');}});</script>"""

    def review_page(doc: str, rec: dict) -> str:
        boxes, rows = [], []
        only_checker = {
            n: {"value": "(not read)", "printed": "", "box": []} for n in rec["flags"] if n not in rec["values"]
        }
        for i, (name, v) in enumerate((rec["values"] | only_checker).items()):
            flag = " flag" if name in rec["flags"] else ""
            if len(v["box"]) == 4:
                x0, y0, x1, y1 = (max(0.0, min(1000.0, c)) / 10 for c in v["box"])
                style = f"left:{x0}%;top:{y0}%;width:{x1 - x0}%;height:{y1 - y0}%"
                boxes.append(f'<div class="box{flag}" id="b{i}" style="{style}"></div>')
            why = "".join(f'<div class="why">{html.escape(w)}</div>' for w in rec["flags"].get(name, []))
            rows.append(
                f'<tr class="{flag.strip()}" data-i="{i}"><td>{html.escape(name)}</td>'
                f"<td>{html.escape(v['value'])}{why}</td><td>{html.escape(v['printed'])}</td></tr>"
            )
        k = answer_key[doc]
        real = k["layout"].endswith("(real)")
        label = (
            "Public sample K-1 published by the issuer."
            if real
            else "Synthetic sample: every name and number is made up."
        )
        return PAGE.format(
            title=html.escape(f"{doc} ({k['layout']}, scan {k['scan_level']})"), label=label, doc=doc,
            boxes="".join(boxes), rows="".join(rows), n=len(rec["values"]), nf=len(rec["flags"]),
            reader=HEADLINE.split()[0], checker=HEADLINE.split()[2],
        )  # fmt: skip

    (OUT / "review").mkdir(parents=True, exist_ok=True)
    _index = []
    for _doc, _rec in records[HEADLINE].items():
        (OUT / "review" / f"{_doc}.html").write_text(review_page(_doc, _rec))
        _index.append(f'<li><a href="{_doc}.html">{_doc}</a>: {len(_rec["flags"])} flagged</li>')
    (OUT / "review" / "index.html").write_text("<!doctype html><title>Review</title><ul>" + "".join(_index) + "</ul>")
    print(f"Review pages in {OUT / 'review'}")
    return


@app.cell
def _(scored):
    SHOW = ["invoice-A-371-scan1", "11-madeup-k1-1120s"]  # the planted billing error, on an office scan; a K-1 scan
    if os.environ.get("DEMO_SCREENSHOTS"):
        from playwright.sync_api import sync_playwright

        (HERE / "screenshots").mkdir(exist_ok=True)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=2)
            for i, doc in enumerate(SHOW, 1):
                page.goto((OUT / "review" / f"{doc}.html").resolve().as_uri())
                page.screenshot(path=HERE / "screenshots" / f"{i}-{doc}.png", full_page=True)
            browser.close()
        print(f"Screenshots of {SHOW} in screenshots/")
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## What didn't work

    From four runs on 2026-12-26: two while building, and two clean runs from a fresh clone (the README reports the
    last).

    - **Boxes in the wrong order.** The first run asked for `[x0, y0, x1, y1]`. Gemini answered in that order on some
      pages and in its own `[ymin, xmin, ymax, xmax]` on others, so only 100 of 497 links landed. Asking for its own
      `box_2d` form fixed it: 497 of 498 links landed in the second run and 498 of 498 in both clean runs.
    - **A literal `\n`.** In the first run Gemini wrote the break in every wrapped description on supplier C as a
      literal backslash-n: 16 descriptions that would have gone into the import file wrong. `flatten` now turns
      breaks into spaces.
    - **Gemini's own misses, all caught by the check.** First run: it read the 5.5% tax *rate* as the tax amount on
      an office scan, and took the Blackstone K-1's name together with its address. Second run: it read
      "VAT 0% (export)" as a tax of 0, and took the 2021 Enviva K-1's name with its address. Clean runs: none. Without
      the second model, each of these would have been accepted, since no rule covers them.
    - **Qwen is a noisy checker.** Most false flags come from Qwen. On a US supplier's invoice it sometimes reads
      dates day first, it writes K-1 code letters into the box number (`14I`), and on the 2018 Enviva K-1 it filed
      box 16's rows under box 15. Each one costs a reviewer a look, and none of them let a wrong value through.
      In the first run it also read the subtotal, total and amount-due rows as invoice lines on three invoices.
    - **The day-first trap didn't trap Gemini.** Every date on supplier B came out right in every run, because Gemini
      went by the London address. With a US address and day-first dates, no rule here would catch it unless the two
      models disagreed.
    - **K-1 statement amounts aren't read.** A box that says `STMT` goes to a person. Reading the attached statement
      is what the K-1 spike does, and it isn't repeated here.
    """)
    return


if __name__ == "__main__":
    app.run()
