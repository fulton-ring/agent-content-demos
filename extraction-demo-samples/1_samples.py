import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")

with app.setup:
    import importlib.util
    import json
    import os
    import random
    from datetime import date, timedelta
    from pathlib import Path

    import marimo as mo
    import pypdfium2 as pdfium
    from PIL import Image, ImageDraw, ImageFont
    from pypdf import PdfReader
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas

    HERE = Path(__file__).parent
    OUT = Path(os.environ.get("DEMO_OUTPUT_DIR", HERE / "output"))
    PAGES = OUT / "pages"
    K1_NOTEBOOK = HERE.parent / "k1-extraction-review-queue" / "1_documents.py"
    W, H = letter


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    # Extraction demo on sample documents

    **The question.** Can we show a back-office buyer extraction working on documents shaped like theirs, without
    their data? That means invoices or K-1s we make ourselves, fields laid out the way their system takes them, values
    flagged for review, and every value linked to its place on the page. This notebook makes the samples and their
    answer key. `2_extract.py` reads them, checks them with a second model, lays them out and scores them.

    **Two cases.** An accounts-payable case (supplier invoices into a bill-import file) and a tax case (Schedule K-1s
    into a box/code/amount import). Prospects in the first group talk about invoice capture, cash application and
    reconciliations; the second group is CPA firms, where K-1s are the hard intake document.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## Invoices from three made-up suppliers

    A prospect's suppliers each have their own layout, so one invoice template proves little. We draw three, each with
    a trap that real AP documents have:

    - **A, a US distributor.** Invoice, customer and PO numbers sit together in one box, and part of the bill is
      already paid, so *Total* and *Balance due* differ.
    - **B, a UK supplier billing in US dollars.** Dates are printed day first (`04/03/2026` is 4 March), with nothing
      on the page saying so except the London address.
    - **C, a parts manufacturer.** A dense table whose descriptions wrap onto a second line, a sales order number next
      to the PO, quantities with units (`12 EA`), and a remittance stub that repeats the invoice number and amount.

    **One planted supplier error.** On supplier A's invoices from the second seed, line 2 is billed 10.00 more than
    its quantity × unit price, and the totals carry it through. Reading the page right isn't enough here: the demo's
    one flagged value is this line, the kind of mistake an AP clerk is there to catch.

    Every name, number and address is invented, and every page is stamped **SYNTHETIC SAMPLE** in the margin. As the
    invoice is drawn, each value's box on the page is written to the answer key, in 0-1000 page coordinates, so we
    can check where a model says it found the value as well as what it read.
    """)
    return


@app.cell
def _():
    def norm_box(x0: float, y_base: float, width: float, size: float) -> list[float]:
        """A text run's box in 0-1000 page coordinates, top-left origin, from its PDF position."""
        top, bottom = y_base + size * 0.8, y_base - size * 0.25
        return [round(x0 / W * 1000, 1), round((H - top) / H * 1000, 1), round((x0 + width) / W * 1000, 1),
                round((H - bottom) / H * 1000, 1)]  # fmt: skip

    def put(c: canvas.Canvas, key: dict, name: str | None, x: float, y: float, text: str, font: str = "Helvetica",
            size: float = 9, align: str = "l", value: object = None) -> list[float]:  # fmt: skip
        """Draw text; if it has a name, record its value and box in the answer key."""
        width = stringWidth(text, font, size)
        x0 = x - width if align == "r" else x
        c.setFont(font, size)
        c.drawString(x0, y, text)
        box = norm_box(x0, y, width, size)
        if name:
            key[name] = {"value": text if value is None else value, "box": box}
        return box

    def stamp(c: canvas.Canvas) -> None:
        c.setFillColorRGB(0.75, 0.1, 0.1)
        c.setFont("Helvetica-Bold", 8)
        c.drawCentredString(W / 2, 14, "SYNTHETIC SAMPLE - every name and number on this page is made up for a demo")
        c.setFillColorRGB(0, 0, 0)

    return norm_box, put, stamp


@app.cell
def _():
    # fmt: off
    VENDORS = {
        "A": ("Sampleton Industrial Supply", ["4410 Example Pkwy", "Anytown, OH 44000"]),
        "B": ("Placeholder Instruments Ltd", ["Unit 7, Demo Yard", "London EX1 2AM, United Kingdom"]),
        "C": ("Notreal Precision Parts Co.", ["88 Fictional Rd", "Sampleville, MI 48000"]),
    }
    BUYER = ["Example Fabrication Inc.", "Attn: Accounts Payable", "1200 Madeup Ave", "Testtown, WI 53000"]
    ITEMS = {
        "A": [("Nitrile gloves, box of 100", 9.5, 18.0), ("Shop towels, case", 24.0, 41.0),
              ("Hex bolt 3/8 x 2 zinc, box 50", 11.0, 19.5), ("Safety glasses, clear", 3.2, 7.9),
              ("Cutting fluid, 1 gal", 18.0, 32.0), ("Wire brush, stainless", 4.5, 9.0)],
        "B": [("Digital caliper 150 mm", 38.0, 95.0), ("Calibration service, per gauge", 45.0, 120.0),
              ("Dial indicator 0-10 mm", 55.0, 140.0), ("Surface plate cleaner, 500 ml", 12.0, 22.0)],
        "C": [("Bracket, mounting, 6061-T6 aluminum, anodized black, per drawing 4471 rev C", 6.0, 14.0),
              ("Shaft, 12 mm ground, 1045 steel, chamfered both ends, 240 mm", 9.0, 21.0),
              ("Bushing, bronze, flanged, 12 ID x 18 OD x 20 L", 2.1, 5.5),
              ("Spacer, nylon, 8 mm, natural", 0.3, 0.9),
              ("Plate, cover, 304 stainless, laser cut and deburred, 3 mm", 14.0, 33.0)],
    }
    # fmt: on
    return BUYER, ITEMS, VENDORS


@app.cell
def _(BUYER, ITEMS, VENDORS, put):
    def money(x: float) -> str:
        return f"{x:,.2f}"

    def invoice_numbers(rng: random.Random, layout: str, overbilled: bool) -> dict:
        """The invented facts on one invoice: numbers, dates, lines and totals."""
        issued = date(2026, rng.randint(1, 11), rng.randint(1, 12))  # day <= 12, so B's day-first date is ambiguous
        n_lines = rng.randint(3, 5)
        lines = []
        for desc, low, high in rng.sample(ITEMS[layout], min(n_lines, len(ITEMS[layout]))):
            qty = rng.randint(1, 40)
            price = round(rng.uniform(low, high), 2)
            lines.append({"description": desc, "quantity": qty, "unit_price": price, "amount": round(qty * price, 2)})
        if overbilled:  # the supplier's own mistake: line 2 is billed 10.00 more than quantity x unit price
            lines[1]["amount"] = round(lines[1]["amount"] + 10, 2)
        subtotal = round(sum(line["amount"] for line in lines), 2)
        tax = round(subtotal * 0.055, 2) if layout == "A" else 0.0
        freight = round(rng.uniform(12, 90), 2) if layout != "B" else 0.0
        total = round(subtotal + tax + freight, 2)
        paid = round(total * rng.choice([0.25, 0.5]), 2) if layout == "A" else 0.0
        return {
            "invoice_number": f"{layout}{rng.randint(100000, 999999)}",
            "po_number": f"PO-{rng.randint(20000, 29999)}",
            "other_number": f"{rng.randint(30000, 99999)}",  # customer number (A) or sales order (C)
            "invoice_date": issued,
            "due_date": issued + timedelta(days=30),
            "lines": lines,
            "subtotal": subtotal,
            "tax": tax,
            "freight": freight,
            "total": total,
            "paid": paid,
            "amount_due": round(total - paid, 2),
        }

    def draw_parties(c: canvas.Canvas, key: dict, layout: str, y: float) -> None:
        name, address = VENDORS[layout]
        put(c, key, "vendor_name", 40, H - 50, name, "Helvetica-Bold", 15)
        for i, line in enumerate(address):
            put(c, key, None, 40, H - 66 - 11 * i, line)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(40, y, "BILL TO")
        c.drawString(300, y, "SHIP TO")
        for i, line in enumerate(BUYER):
            put(c, key, None, 40, y - 13 - 11 * i, line)
            put(c, key, None, 300, y - 13 - 11 * i, "Receiving Dock 3" if i == 1 else line)

    return draw_parties, invoice_numbers, money


@app.cell
def _(draw_parties, invoice_numbers, money, put, stamp):
    def draw_invoice(rng: random.Random, layout: str, overbilled: bool = False) -> tuple[bytes, dict]:
        """Draw one invoice in a supplier's layout. Returns the PDF and its answer key (value and box per field)."""
        f = invoice_numbers(rng, layout, overbilled)
        key: dict = {}
        out = Path(OUT / "tmp.pdf")
        c = canvas.Canvas(str(out), pagesize=letter)
        stamp(c)
        us = "%m/%d/%Y"
        fmt = "%d/%m/%Y" if layout == "B" else us
        if layout == "A":
            put(c, key, None, W - 40, H - 50, "INVOICE", "Helvetica-Bold", 20, "r")
            rows = [("Invoice No.", "invoice_number", f["invoice_number"]), ("Customer No.", None, f["other_number"]),
                    ("PO Number", "po_number", f["po_number"]), ("Invoice Date", "invoice_date", f["invoice_date"]),
                    ("Terms", None, "Net 30"), ("Due Date", "due_date", f["due_date"])]  # fmt: skip
            c.rect(360, H - 170, W - 400, 92)
        elif layout == "B":
            put(c, key, None, W - 40, H - 50, "Tax Invoice", "Helvetica-Bold", 18, "r")
            rows = [("Invoice ref", "invoice_number", f["invoice_number"]), ("Date", "invoice_date", f["invoice_date"]),
                    ("Your order ref", "po_number", f["po_number"]), ("Payment due", "due_date", f["due_date"]),
                    ("Currency", None, "USD"), ("VAT", None, "0% (export)")]  # fmt: skip
        else:
            put(c, key, None, W - 40, H - 50, "INVOICE", "Courier-Bold", 16, "r")
            rows = [("INVOICE #", "invoice_number", f["invoice_number"]), ("SALES ORDER #", None, f["other_number"]),
                    ("CUST PO #", "po_number", f["po_number"]), ("INV DATE", "invoice_date", f["invoice_date"]),
                    ("DUE DATE", "due_date", f["due_date"])]  # fmt: skip
        for i, (label, name, value) in enumerate(rows):
            y = H - 92 - 13 * i
            text = value.strftime(fmt) if isinstance(value, date) else value
            put(c, key, None, 370, y, label, "Helvetica-Bold" if layout != "C" else "Courier-Bold", 8.5)
            kept = value.isoformat() if isinstance(value, date) else value
            put(c, key, name, W - 48, y, text, "Courier" if layout == "C" else "Helvetica", 9, "r", kept)
        draw_parties(c, key, layout, H - 200)
        y = draw_lines(c, key, layout, f, H - 290)
        draw_totals(c, key, layout, f, y - 20)
        if layout == "C":  # the remittance stub repeats the invoice number and amount, unnamed in the key
            c.setDash(3, 3)
            c.line(40, 130, W - 40, 130)
            c.setDash()
            put(c, key, None, 40, 112, "REMITTANCE - please return this portion with your payment", "Courier-Bold", 8)
            put(c, key, None, 40, 96, f"INVOICE # {f['invoice_number']}", "Courier", 9)
            put(c, key, None, 40, 82, f"AMOUNT DUE {money(f['amount_due'])}", "Courier", 9)
            put(c, key, None, 300, 96, "AMOUNT ENCLOSED ____________", "Courier", 9)
        c.save()
        pdf = out.read_bytes()
        out.unlink()
        return pdf, key

    def draw_lines(c: canvas.Canvas, key: dict, layout: str, f: dict, y: float) -> float:
        font = "Courier" if layout == "C" else "Helvetica"
        cols = [(40, "Description"), (390, "Qty"), (470, "Unit price"), (W - 40, "Amount")]
        c.setFont(font + "-Bold", 8.5)
        c.drawString(40, y, cols[0][1])
        for x, title in cols[1:]:
            c.drawRightString(x, y, title)
        c.line(40, y - 4, W - 40, y - 4)
        y -= 18
        for i, line in enumerate(f["lines"], 1):
            desc = line["description"]
            if layout == "C" and len(desc) > 44:  # wrap the long part descriptions onto a second line
                cut = desc.rfind(" ", 0, 44)
                b1 = put(c, key, None, 40, y, desc[:cut], font, 8.5)
                b2 = put(c, key, None, 40, y - 11, desc[cut + 1 :], font, 8.5)
                key[f"line {i} description"] = {"value": desc, "box": [b1[0], b1[1], max(b1[2], b2[2]), b2[3]]}
            else:
                put(c, key, f"line {i} description", 40, y, desc, font, 8.5)
            qty = f"{line['quantity']} EA" if layout == "C" else str(line["quantity"])
            put(c, key, f"line {i} quantity", 390, y, qty, font, 8.5, "r", line["quantity"])
            put(c, key, f"line {i} unit_price", 470, y, money(line["unit_price"]), font, 8.5, "r", line["unit_price"])
            put(c, key, f"line {i} amount", W - 40, y, money(line["amount"]), font, 8.5, "r", line["amount"])
            y -= 26 if layout == "C" and len(desc) > 44 else 15
        c.line(40, y + 6, W - 40, y + 6)
        return y

    def draw_totals(c: canvas.Canvas, key: dict, layout: str, f: dict, y: float) -> None:
        font = "Courier" if layout == "C" else "Helvetica"
        rows: list[tuple[str, str | None, float]] = [("Subtotal", "subtotal", f["subtotal"])]
        rows += [("Sales tax 5.5%", "tax", f["tax"])] if layout == "A" else []
        rows += [("Freight", "freight", f["freight"])] if layout != "B" else []
        rows += [("Total", "total", f["total"])]
        if layout == "A":
            rows += [("Less payment received", None, -f["paid"]), ("Balance due", "amount_due", f["amount_due"])]
        else:
            rows += [("Amount due (USD)" if layout == "B" else "AMOUNT DUE", "amount_due", f["amount_due"])]
        for label, name, value in rows:
            bold = "-Bold" if name in ("total", "amount_due") else ""
            put(c, key, None, 400, y, label, font + bold, 9)
            text = f"({money(-value)})" if value < 0 else money(value)
            put(c, key, name, W - 40, y, text, font + bold, 9, "r", value)
            y -= 14

    return (draw_invoice,)


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## K-1s, reused from the K-1 spike

    The K-1 case doesn't rebuild anything. We run `k1-extraction-review-queue/1_documents.py` from `main` as it is,
    writing into our own `output/k1/`. It downloads three public sample K-1s published by Enviva Partners and The
    Blackstone Group and checks their hashes. It also fills the blank IRS 1120-S and 1041 K-1s with made-up names and
    amounts, and writes their answer key. We take the three real K-1 pages and its six made-up K-1s from the set it
    used while building its review rules (a clean, an office and a bad scan of each form). The real K-1s' answer key
    is the one keyed by hand in that folder.

    The made-up K-1s' boxes on the page come from the blank form's own field rectangles, the same ones that notebook
    printed into. The real K-1s have no box positions in their key, so their page links are shown but not scored.
    """)
    return


@app.cell
def _():
    os.environ["K1_OUTPUT_DIR"] = str(OUT / "k1")  # the K-1 notebook reads this when it loads
    _spec = importlib.util.spec_from_file_location("k1_documents", K1_NOTEBOOK)
    assert _spec and _spec.loader, f"can't load {K1_NOTEBOOK}"
    k1_notebook = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(k1_notebook)
    _, k1 = k1_notebook.app.run()
    print(f"The K-1 notebook made {len(k1['FILES'])} documents in {OUT / 'k1' / 'samples'}")
    return (k1,)


@app.cell
def _(k1, norm_box):
    def k1_field_boxes(form: str) -> dict[str, list[float]]:
        """Each box's amount rectangle on the blank form, in 0-1000 page coordinates."""
        rects = {}
        blank = OUT / "k1" / "forms" / k1["BLANK_FORMS"][form][0]
        for annot in PdfReader(blank).pages[0].get("/Annots", []):
            if (a := annot.get_object()).get("/Subtype") == "/Widget":
                name = str(a.get("/T") or a["/Parent"].get_object().get("/T")).replace("[0]", "")
                rects.setdefault(name, [float(x) for x in a["/Rect"]])
        boxes = {}
        for box, (amount_field, _code) in k1["PDF_FIELDS"][form].items():
            x0, y0, x1, y1 = rects[amount_field]
            boxes[box] = norm_box(x0, y0 + 0.25 * (y1 - y0), x1 - x0, (y1 - y0) / 1.05)
        return boxes

    REAL_KEY = json.loads((K1_NOTEBOOK.parent / "real_answer_key.json").read_text())
    return REAL_KEY, k1_field_boxes


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    ## The sample set and its answer key

    18 invoices: each supplier layout drawn with two seeds, each as a clean print, an office scan and a bad scan
    (the K-1 spike's `degrade`, reused). 9 K-1s: the three real ones and six made-up. Each document becomes one page
    image, which is what a model reads and what the review page shows. The made-up K-1s and the real ones get the
    same red margin label as the invoices, "SYNTHETIC SAMPLE" or "PUBLIC ISSUER SAMPLE".

    In the key, a K-1 field is named by box and code, like `box 13 G`; a box printed blank is in the key as `null`, so
    a model that reads a value into it is wrong.
    """)
    return


@app.cell
def _(REAL_KEY, draw_invoice, k1, k1_field_boxes):
    def label_page(img: Image.Image, text: str) -> Image.Image:
        img = img.convert("RGB")
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default(size=max(18, img.width // 70))
        draw.text((img.width // 2, img.height - 22), text, fill=(190, 25, 25), font=font, anchor="ms")
        return img

    def page_image(pdf: Path | bytes, index: int = 0) -> Image.Image:
        return pdfium.PdfDocument(pdf)[index].render(scale=200 / 72).to_pil()

    PAGES.mkdir(parents=True, exist_ok=True)
    answer_key: dict = {}
    for _seed in (370, 371):
        _rng = random.Random(_seed)
        for _layout in "ABC":
            for _level in (0, 1, 2):
                _overbilled = (_seed, _layout) == (371, "A")
                _pdf, _fields = draw_invoice(_rng, _layout, _overbilled)
                _name = f"invoice-{_layout}-{_seed}-scan{_level}"
                k1["degrade"](page_image(_pdf), _rng, _level).convert("RGB").save(PAGES / f"{_name}.png")
                answer_key[_name] = {"kind": "invoice", "layout": _layout, "scan_level": _level, "fields": _fields}
                answer_key[_name]["planted"] = ["line 2 amount"] if _overbilled else []

    _samples = OUT / "k1" / "samples"
    for _file, (_url, _sha, _page) in k1["REAL_K1S"].items():
        _img = label_page(page_image(_samples / _file, _page - 1), "PUBLIC ISSUER SAMPLE - published by the issuer")
        _name = Path(_file).stem
        _img.save(PAGES / f"{_name}.png")
        _real = REAL_KEY[_file]
        _fields = {f"box {b}": {"value": v, "box": None} for b, v in _real["fields"].items()}
        _fields["payer_name"] = {"value": _real["header"]["payer_name"], "box": None}
        _fields["payer_ein"] = {"value": _real["header"]["payer_ein"], "box": None}
        answer_key[_name] = {"kind": "k1", "layout": "1065 (real)", "scan_level": 0, "fields": _fields}

    for _file, _doc in k1["made_up_key"].items():
        if _doc["form"] == "BROKER" or not _file.startswith("1"):
            continue
        _boxes = k1_field_boxes(_doc["form"])
        _img = label_page(page_image(_samples / _file), "SYNTHETIC SAMPLE - every name and number is made up")
        _name = Path(_file).stem
        _img.save(PAGES / f"{_name}.png")
        _fields = {f"box {b}": {"value": v, "box": _boxes[b.split()[0]]} for b, v in _doc["fields"].items()}
        _fields |= {k: {"value": v, "box": None} for k, v in _doc["header"].items()}
        _layout = f"{_doc['form']} (made up)"
        answer_key[_name] = {"kind": "k1", "layout": _layout, "scan_level": _doc["scan_level"], "fields": _fields}

    (OUT / "answer_key.json").write_text(json.dumps(answer_key, indent=1, default=str))
    _n = sum(len(d["fields"]) for d in answer_key.values())
    print(f"{len(answer_key)} documents and {_n} answer-key fields in {OUT / 'answer_key.json'}")
    return (answer_key,)


@app.cell
def _(answer_key):
    _name = next(iter(answer_key))
    mo.vstack([mo.md(f"**{_name}**, as a model sees it"), mo.image(str(PAGES / f"{_name}.png"), width=600)])
    return


if __name__ == "__main__":
    app.run()
