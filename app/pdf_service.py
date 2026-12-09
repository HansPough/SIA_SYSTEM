"""Server-side PDF for every printable document (RF, REF, PO, TS, AR, RM, DR).

Built with reportlab from the same data the printable page uses (document_ops),
so the screen, the printout and the PDF can never disagree. The PDF does not
depend on the browser's Print dialog.

Signature block rules
  * signed line      drawn signature (if the account has one), the signer's name
                     and role from the account, and the date and time
  * not signed yet   empty line with "Not signed yet"
  * hand signature   empty line (the driver has no login)
  * content changed  a visible warning if the document was altered after signing
"""
import base64
import io
import os
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

INK = colors.HexColor("#111111")
MUTED = colors.HexColor("#666666")
LINE = colors.HexColor("#cfcfcf")
SOFT = colors.HexColor("#f2f2f2")
WARN = colors.HexColor("#9a1b1b")

LOGO_PATH = os.path.join(os.path.dirname(__file__), "static", "img", "logo.png")
PAGE_W, PAGE_H = letter
MARGIN = 16 * mm
CONTENT_W = PAGE_W - 2 * MARGIN
TABLE_W = CONTENT_W - 6 * mm


def _t(value):
    """Plain text -> safe for reportlab's built-in fonts (WinAnsi) and Paragraph markup."""
    if value is None:
        return ""
    text = str(value).encode("cp1252", "replace").decode("cp1252")
    return escape(text)


def _styles():
    base = getSampleStyleSheet()["Normal"]
    base.fontName = "Helvetica"
    base.fontSize = 9
    base.leading = 12
    base.textColor = INK
    s = {"base": base}
    s["small"] = ParagraphStyle("small", parent=base, fontSize=7.5, leading=9.5, textColor=MUTED)
    s["label"] = ParagraphStyle("label", parent=base, fontSize=7, leading=9, textColor=MUTED,
                                fontName="Helvetica-Bold")
    s["h2"] = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=10, leading=13,
                             spaceBefore=10, spaceAfter=4)
    s["title"] = ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=17, leading=20)
    s["right"] = ParagraphStyle("right", parent=base, alignment=TA_RIGHT)
    s["right_b"] = ParagraphStyle("right_b", parent=base, alignment=TA_RIGHT, fontName="Helvetica-Bold")
    s["cell"] = ParagraphStyle("cell", parent=base, fontSize=8.5, leading=10.5)
    s["numhead"] = ParagraphStyle("numhead", parent=base, fontSize=8, leading=10, alignment=TA_RIGHT,
                                  fontName="Helvetica-Bold")
    s["name"] = ParagraphStyle("name", parent=base, fontName="Helvetica-Bold", fontSize=10, leading=12)
    s["warn"] = ParagraphStyle("warn", parent=base, fontSize=7.5, leading=9.5, textColor=WARN,
                               fontName="Helvetica-Bold")
    s["short"] = ParagraphStyle("short", parent=base, alignment=TA_RIGHT, textColor=WARN,
                                fontName="Helvetica-Bold")
    s["zero"] = ParagraphStyle("zero", parent=base, alignment=TA_RIGHT, textColor=MUTED)
    return s


def _diff_cell(value, st, bold=False):
    """Diff column: negative (short) in bold red, zero muted, otherwise plain."""
    if value is None:
        return Paragraph("–", st["right"])
    if value < 0:
        return Paragraph(str(value), st["short"])
    if value == 0:
        return Paragraph("0", st["zero"])
    return Paragraph(str(value), st["right_b"] if bold else st["right"])


def _signature_image(data_url, max_w, max_h):
    """A saved drawn signature (data URL) as a reportlab Image, or None if it cannot be used.

    The image is fully decoded and re-encoded here. A damaged or half-saved picture (the old
    signature pad only checked the text prefix) must never break the whole PDF: the signer's
    name, role and time are still printed, just without the drawing.
    """
    if not data_url or "," not in data_url:
        return None
    try:
        from PIL import Image as PILImage
        raw = base64.b64decode(data_url.split(",", 1)[1], validate=False)
        pil = PILImage.open(io.BytesIO(raw))
        pil.load()                                   # force a full decode now, not later in the build
        pil = pil.convert("RGBA")
        w, h = pil.size
        if not w or not h:
            return None
        clean = io.BytesIO()
        pil.save(clean, format="PNG")
        clean.seek(0)
        scale = min(max_w / w, max_h / h)
        return Image(clean, width=w * scale, height=h * scale)
    except Exception:                                # any bad image: skip the drawing, keep the PDF
        return None


def _header(doc, company, st):
    logo = Image(LOGO_PATH, width=13 * mm, height=13 * mm) if os.path.exists(LOGO_PATH) else ""
    left = [Paragraph("<b>%s</b>" % _t(company.upper()), ParagraphStyle(
                "brand", parent=st["base"], fontSize=13, leading=16))]
    right = [Paragraph(_t(doc["title"]), st["right_b"]),
             Paragraph(_t(doc["doc_no"]), ParagraphStyle("no", parent=st["right_b"], fontSize=12, leading=15)),
             Paragraph("%s: %s" % (_t(doc.get("date_label") or "Date"), _t(doc["date"])), st["right"])]
    if doc.get("status"):
        right.append(Paragraph("Status: %s" % _t(doc["status"]), st["right"]))
    t = Table([[logo, left, right]], colWidths=[16 * mm, CONTENT_W - 16 * mm - 62 * mm, 62 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LINEBELOW", (0, 0), (-1, 0), 1.6, INK),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                           ("LEFTPADDING", (0, 0), (0, 0), 0)]))
    return t


def _parties_and_meta(doc, st):
    (fl, fv), (tl, tv) = doc["party_from"], doc["party_to"]

    def box(label, value):
        lines = value if isinstance(value, (list, tuple)) else [value]
        return [Paragraph(_t(label).upper(), st["label"]),
                Paragraph("<br/>".join("<b>%s</b>" % _t(v) for v in lines), st["base"])]
    parties = Table([[box(fl, fv), box(tl, tv)]], colWidths=[CONTENT_W / 2, CONTENT_W / 2])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 8),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (0, 0), 0)]))
    out = [parties]
    meta = doc.get("meta") or []
    if meta:
        cells = [[Paragraph(_t(k).upper(), st["label"]), Paragraph(_t(v), st["cell"])] for k, v in meta]
        rows, per_row = [], 2
        for i in range(0, len(cells), per_row):
            chunk = cells[i:i + per_row]
            while len(chunk) < per_row:
                chunk.append(["", ""])
            rows.append([chunk[0][0], chunk[0][1], chunk[1][0], chunk[1][1]])
        t = Table(rows, colWidths=[31 * mm, CONTENT_W / 2 - 31 * mm, 31 * mm, CONTENT_W / 2 - 31 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (0, -1), 0)]))
        out += [Spacer(1, 4), t]
    return out


def _qty_items_table(doc, st):
    """Items with a quantity breakdown (TS, AR): requested/dispatched/received, diff, totals."""
    cols = doc["qty_columns"]
    head = [Paragraph("<b>Code</b>", st["cell"]), Paragraph("<b>Item</b>", st["cell"])]
    head += [Paragraph("<b>%s</b>" % label, st["numhead"]) for _, label in cols]
    head += [Paragraph("<b>Diff</b>", st["numhead"])]
    rows = [head]
    for it in doc["lines"]:
        name = _t(it.get("name"))
        if it.get("note"):
            name += "<br/><font size='6.5' color='#666666'>%s</font>" % _t(it["note"])
        row = [Paragraph(_t(it.get("code")), st["cell"]), Paragraph(name, st["cell"])]
        for key, _ in cols:
            value = it.get(key)
            row.append(Paragraph("–" if value is None else str(value), st["right"]))
        row.append(_diff_cell(it.get("diff"), st))
        rows.append(row)
    if not doc["lines"]:
        rows.append([Paragraph("No items.", st["small"])] + [""] * (len(head) - 1))
    totals = doc.get("qty_totals") or {}
    show_totals = bool(totals) and bool(doc["lines"])
    if show_totals:
        row = ["", Paragraph("<b>Total</b>", st["right_b"])]
        for key, _ in cols:
            value = totals.get(key)
            row.append(Paragraph("<b>%s</b>" % ("–" if value is None else value), st["right_b"]))
        row.append(_diff_cell(totals.get("diff"), st, bold=True))
        rows.append(row)
    widths = [22 * mm, 0] + [21 * mm] * len(cols) + [13 * mm]
    widths[1] = TABLE_W - sum(widths)
    t = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [("BACKGROUND", (0, 0), (-1, 0), SOFT), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
             ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("BOX", (0, 0), (-1, -1), 0.4, LINE),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if show_totals:
        style += [("LINEABOVE", (0, -1), (-1, -1), 1.0, INK),
                  ("BACKGROUND", (0, -1), (-1, -1), SOFT)]
    t.setStyle(TableStyle(style))
    return t


def _amount_text(value):
    """A price or amount for a table cell; a dash when there is none yet (an RFQ with no reply)."""
    return "–" if value is None else "{:,.2f}".format(float(value or 0))


def _columns_table(doc, st):
    """A document with its own item columns (the PO: qty, item, size, brand, part no., cost, amount)."""
    cols = doc["columns"]
    head = [Paragraph("<b>%s</b>" % _t(c["label"]), st["numhead"] if c.get("num") else st["cell"])
            for c in cols]
    rows = [head]
    for it in doc["lines"]:
        row = []
        for c in cols:
            value = it.get(c["key"])
            if c.get("name"):
                name = _t(it.get("name"))
                if it.get("note"):
                    name += "<br/><font size='6.5' color='#666666'>%s</font>" % _t(it["note"])
                row.append(Paragraph(name, st["cell"]))
            elif value is None:
                row.append(Paragraph("–", st["right"]))
            elif c.get("money"):
                row.append(Paragraph(_t(_amount_text(value)), st["right"]))
            else:
                row.append(Paragraph(_t(value), st["right"] if c.get("num") else st["cell"]))
        rows.append(row)
    if not doc["lines"]:
        rows.append([Paragraph("No items.", st["small"])] + [""] * (len(cols) - 1))
    show_total = doc.get("total") is not None and bool(doc["lines"])
    if show_total:
        rows.append([Paragraph("<b>%s</b>" % _t(doc.get("total_label") or "Total"), st["right_b"])]
                    + [""] * (len(cols) - 2)
                    + [Paragraph("<b>%s</b>" % _t("{:,.2f}".format(float(doc["total"] or 0))), st["right_b"])])

    fixed = sum(c.get("width") or 0 for c in cols) * mm
    flex = [i for i, c in enumerate(cols) if not c.get("width")]
    widths = [(c.get("width") or 0) * mm for c in cols]
    if flex:
        share = max((TABLE_W - fixed) / len(flex), 12 * mm)
        for i in flex:
            widths[i] = share
    else:
        scale = TABLE_W / fixed
        widths = [w * scale for w in widths]
    t = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [("BACKGROUND", (0, 0), (-1, 0), SOFT), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
             ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("BOX", (0, 0), (-1, -1), 0.4, LINE),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if show_total:
        style += [("LINEABOVE", (0, -1), (-1, -1), 1.0, INK),
                  ("BACKGROUND", (0, -1), (-1, -1), SOFT),
                  ("SPAN", (0, -1), (-2, -1))]
    t.setStyle(TableStyle(style))
    return t


def _items_table(doc, st):
    if doc.get("qty_columns"):
        return _qty_items_table(doc, st)
    if doc.get("columns"):
        return _columns_table(doc, st)
    prices = doc["show_prices"]
    head = ["Code", "Item", "Qty"] + (["Unit price", "Amount"] if prices else [])
    rows = [[Paragraph("<b>%s</b>" % h, st["cell"]) for h in head]]
    for it in doc["lines"]:
        name = _t(it.get("name"))
        if it.get("note"):
            name += "<br/><font size='6.5' color='#666666'>%s</font>" % _t(it["note"])
        row = [Paragraph(_t(it.get("code")), st["cell"]), Paragraph(name, st["cell"]),
               Paragraph(_t(it.get("qty")), st["right"])]
        if prices:
            row += [Paragraph(_t(_amount_text(it.get("price"))), st["right"]),
                    Paragraph(_t(_amount_text(it.get("amount"))), st["right"])]
        rows.append(row)
    if not doc["lines"]:
        rows.append([Paragraph("No items.", st["small"])] + [""] * (len(head) - 1))
    if prices and doc.get("total") is not None:
        pad = [""] * 2
        rows.append(pad + [Paragraph("<b>%s</b>" % _t(doc.get("total_label") or "Total"), st["right"]), "",
                           Paragraph("<b>%s</b>" % _t("{:,.2f}".format(float(doc["total"] or 0))), st["right"])])

    if prices:
        widths = [24 * mm, 0, 14 * mm, 24 * mm, 26 * mm]
    else:
        widths = [24 * mm, 0, 18 * mm]
    widths[1] = TABLE_W - sum(widths)
    t = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [("BACKGROUND", (0, 0), (-1, 0), SOFT), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
             ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("BOX", (0, 0), (-1, -1), 0.4, LINE),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if prices and doc.get("total") is not None:
        style.append(("LINEABOVE", (0, -1), (-1, -1), 1.0, INK))
    t.setStyle(TableStyle(style))
    return t


def _signature_block(doc, st):
    """Prepared-by text, then one box per signature line."""
    flow = []
    prepared = doc.get("prepared") or []
    if prepared:
        txt = "   |   ".join("%s: <b>%s</b>" % (_t(a), _t(b)) for a, b in prepared)
        flow.append(Paragraph(txt, st["small"]))
        flow.append(Spacer(1, 6))

    boxes = []
    sig_w = CONTENT_W / min(max(len(doc["slots"]), 1), 3) - 8 * mm
    for s in doc["slots"]:
        cell = []
        sig = s["signed"]
        if sig:
            img = _signature_image(sig.get("signature_data"), min(52 * mm, sig_w), 16 * mm)
            cell.append(img if img else Spacer(1, 14 * mm))
            cell.append(Paragraph(_t(sig["signer_name"]), st["name"]))
            cell.append(Paragraph(_t(s["role_title"]), st["small"]))
            cell.append(Paragraph("Signed %s" % _t(str(sig["signed_at"])[:16]), st["small"]))
            if sig.get("captured_by_name"):
                cell.append(Paragraph("Captured by %s" % _t(sig["captured_by_name"]), st["small"]))
            if s["changed"]:
                cell.append(Paragraph("WARNING: the document was changed after this signature.", st["warn"]))
        else:
            cell.append(Spacer(1, 16 * mm))
            cell.append(Paragraph("Signature over printed name" if s["mode"] in ("wet", "captured") else "Not signed yet",
                                  st["small"]))
        cell.insert(0, Paragraph(_t(s["label"]).upper(), st["label"]))
        boxes.append(cell)

    if not boxes:
        return flow
    per_row = min(len(boxes), 3)             # signatures sit side by side: up to three in a row
    rows = []
    for i in range(0, len(boxes), per_row):
        row = boxes[i:i + per_row]
        while len(row) < per_row:
            row.append("")
        rows.append(row)
    t = Table(rows, colWidths=[CONTENT_W / per_row] * per_row)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEABOVE", (0, 0), (-1, -1), 0.9, INK),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    flow.append(t)
    return flow


def _tax_block(doc, st):
    """The quotation's tax terms, compact: VAT and the price basis, then Subtotal / VAT / Total when priced."""
    tax = doc["tax"]
    flow = []
    facts = "VAT <b>%s</b>   ·   Prices <b>%s</b>" % (_t(tax["vat_label"]), _t(tax["basis_label"]))
    flow.append(Spacer(1, 8))
    flow.append(Paragraph(facts, st["small"]))
    if tax.get("subtotal") is not None:
        rows = [["Subtotal", _t("{:,.2f}".format(float(tax["subtotal"])))],
                ["VAT (%d%%)" % int(tax["rate"]), _t("{:,.2f}".format(float(tax["vat"])))],
                ["Total", _t("{:,.2f}".format(float(tax["total"])))]]
        t = Table([[Paragraph(_t(a), st["right"]), Paragraph(b, st["right_b"] if a == "Total" else st["right"])]
                   for a, b in rows], colWidths=[CONTENT_W - 34 * mm, 34 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                               ("LINEABOVE", (0, 2), (-1, 2), 0.9, INK),
                               ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        flow.append(t)
    return flow


def build_pdf(doc, company="3T Tire Supply"):
    """Return the PDF bytes for one document (the dict from document_ops.load)."""
    st = _styles()
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=letter, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=14 * mm,
                            bottomMargin=16 * mm, title="%s %s" % (doc["title"], doc["doc_no"]),
                            author=company, subject=doc["title"])
    story = [_header(doc, company, st), Spacer(1, 2)]
    story += _parties_and_meta(doc, st)
    story += [Paragraph("Items", st["h2"]), _items_table(doc, st)]
    if doc.get("tax"):
        story += _tax_block(doc, st)
    if doc.get("notes"):
        story += [Paragraph("Remarks", st["h2"])] + [Paragraph(_t(n), st["base"]) for n in doc["notes"]]
    story += [Spacer(1, 8), KeepTogether([Paragraph("Signatures", st["h2"])] + _signature_block(doc, st))]

    changed = any(s["changed"] for s in doc["slots"])

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN, 9 * mm, doc["doc_no"])
        canvas.drawRightString(PAGE_W - MARGIN, 9 * mm, "Page %d" % canvas.getPageNumber())
        if changed:
            canvas.setFillColor(WARN)
            canvas.setFont("Helvetica-Bold", 8)
            canvas.drawString(MARGIN, 13 * mm, "WARNING: this document was changed after it was signed.")
        canvas.restoreState()

    pdf.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
