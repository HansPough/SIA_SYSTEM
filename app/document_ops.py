"""Printable document data and e-signature slots.

The screens show HTML; this module turns each document into one common shape so
the printable page and the PDF share the same data. Signatures live in
`document_signatures` and are created by app/signing.py (name and role always
come from the account; a signed line is final).
"""
import datetime as dt
from decimal import Decimal

from . import delivery_ops as dop
from . import inventory_service as inv
from . import purchasing_ops as pur
from . import requisition_ops as req
from . import signing
from . import statuses
from .inventory_service import InventoryError

DOC_TYPES = signing.DOC_TYPES
SLOTS = signing.SLOTS

TITLES = {
    "RF": "Requisition Form",
    "REF": "Replenishment Form",
    "RFQ": "Request for Quotation",
    "PO": "Purchase Order",
    "TS": "Transfer Slip",
    "AR": "Acknowledgment Receipt",
    "RM": "Receiving Memo",
    "DR": "Discrepancy Report",
}


def _b():
    return inv.backend()


def _text(value, length=None):
    if value is None:
        return ""
    text = str(value)
    return text[:length] if length else text


def _date(value):
    """A date, or a date and time when the record carries one (a transfer was released at 17:27)."""
    text = _text(value)
    if len(text) >= 16 and text[10] in (" ", "T"):
        return text[:16].replace("T", " ")
    return text[:10]


def _status_label(doc_type, status):
    """What the status badge says, worded the same on the page and in the PDF."""
    raw = _text(status)
    if doc_type == "PO" and raw == "draft":
        return "Ready to send"
    return statuses.label(raw)


def _slot_data(doc_type, doc_id, user, doc_hash):
    """One entry per signature line, ready for the page and the PDF."""
    signatures = signing.signatures_for(doc_type, doc_id)
    out = []
    for spec in SLOTS.get(doc_type, []):
        sig = signatures.get(spec["key"])
        entry = {"key": spec["key"], "label": spec["label"], "mode": spec["mode"],
                 "signed": sig, "role_title": "", "changed": False,
                 "can_capture": (sig is None and spec["mode"] == "captured"
                                 and user.get("role") in spec["roles"]),
                 # only a manager signs, and only lines that are signed from the document page
                 "can_sign": (sig is None and spec["mode"] == "manual"
                              and user.get("role") in spec["roles"] and bool(user.get("id")))}
        if sig:
            entry["role_title"] = signing.role_title(sig.get("signer_role"))
            # tamper check: the fingerprint taken when signing must still match
            entry["changed"] = bool(sig.get("doc_hash")) and sig["doc_hash"] != doc_hash
        out.append(entry)
    return out


LIFECYCLE_TABLES = {
    "RF": "requisitions",
    "REF": "replenishments",
    "RFQ": "rfqs",
    "PO": "purchase_orders",
    "TS": "transfer_slips",
    "AR": "acknowledgment_receipts",
    "RM": "goods_receipts",
    "DR": "discrepancy_reports",
}

LIFECYCLE_ACTIONS = {
    "create": "Created",
    "submit": "Submitted",
    "approve": "Approved",
    "reject": "Rejected",
    "send": "Sent to supplier",
    "receive": "Received",
    "release": "Released",
    "reserve": "Stock reserved",
    "assign": "Driver assigned",
    "load": "Loaded",
    "cancel": "Cancelled",
    "resolve": "Resolved",
    "update": "Updated",
    "driver_paper": "Driver without signature",
    "snooze": "Snoozed",
    "wake": "Woke up",
    "complete": "Alert completed",
}


def lifecycle(doc_type, doc_id):
    """Who did what and when for one document: audit rows + signed lines.

    Read-only and safe on a missing history: an unknown document just returns [].
    """
    doc_type = (doc_type or "").upper()
    table = LIFECYCLE_TABLES.get(doc_type)
    if not table or not doc_id:
        return []
    events = []
    try:
        rows = _b().all(
            "SELECT a.action, a.created_at, u.full_name AS who FROM audit_log a "
            "LEFT JOIN users u ON u.id = a.user_id "
            "WHERE a.table_name = :t AND a.record_id = :i AND a.action <> 'sign' ORDER BY a.id",
            t=table, i=doc_id)
        for row in rows:
            events.append({
                "when": str(row.get("created_at") or "")[:16],
                "what": LIFECYCLE_ACTIONS.get((row.get("action") or "").lower(),
                                              (row.get("action") or "").replace("_", " ").capitalize()),
                "who": row.get("who") or "",
            })
    except Exception:
        inv.rollback()
    try:
        for sig in signing.signatures_for(doc_type, doc_id).values():
            role = signing.role_title(sig.get("signer_role"))
            events.append({
                "when": str(sig.get("signed_at") or "")[:16],
                "what": "Signed (%s)" % role if role else "Signed",
                "who": sig.get("signer_name") or "",
            })
    except Exception:
        inv.rollback()
    events.sort(key=lambda e: e["when"])
    return events


def _document(doc_type, title, doc_no, status, date, party_from, party_to,
              meta, items, user, doc_id, show_prices=False, total=None, notes=None,
              show_amounts=True, prepared=None, qty_columns=None, qty_totals=None,
              fingerprint=None, extra=None):
    # fingerprint: what the signature covers when it must be narrower than what is printed. An RFQ copy
    # shows one supplier's quoted prices, which change when the reply is edited; the signature covers only
    # what was asked (items and quantities), so it never looks "changed after signing". A layout change
    # (an address line, a renamed party label) does not alter what was agreed either.
    fp = fingerprint or {}
    doc_hash = signing.content_hash(doc_type, doc_no, fp.get("from", party_from),
                                    fp.get("to", party_to), fp.get("items", items),
                                    fp.get("total", total))
    doc = {
        "doc_type": doc_type,
        "title": title,
        "doc_no": doc_no,
        "status": _status_label(doc_type, status) if status else None,   # None: no status badge
        "date": _date(date),
        "party_from": party_from,
        "party_to": party_to,
        "meta": meta,
        "lines": items,
        "show_prices": show_prices,
        "show_amounts": show_amounts and show_prices,
        "total": total,
        "qty_columns": qty_columns,
        "qty_totals": qty_totals,
        "notes": [n for n in (notes or []) if n],
        # people who prepared the record: shown as plain text, they do not sign
        "prepared": [(label, name) for label, name in (prepared or []) if name],
        "slots": _slot_data(doc_type, doc_id, user, doc_hash),
        "doc_hash": doc_hash,
        "doc_id": doc_id,
    }
    if extra:
        doc.update(extra)
    return doc


def _qty_totals(lines, keys):
    """Column sums; a total stays unknown (None) while any line is still unknown."""
    totals = {}
    for key in keys:
        values = [line.get(key) for line in lines]
        totals[key] = None if any(v is None for v in values) else sum(values)
    return totals


def _line_note(*parts):
    """One Remarks cell: why the warehouse sent it short, then why the shop rejected it."""
    return " · ".join(p.strip() for p in parts if p and p.strip())


def _location(location_id):
    row = _b().one("SELECT code, name FROM locations WHERE id = :i", i=location_id)
    return ("%s — %s" % (row["code"], row["name"])) if row else "–"


# What the supplier's quotation says about VAT. Standard VAT is 12%; PEZA/ecozone sales and
# exports are zero-rated, and some goods are VAT-exempt. The buyer sets only the price basis:
# whether those prices already include VAT, so the quoted amount can be split either way.
VAT_MODES = {
    "standard": "12%",
    "zero_rated": "0% (zero-rated)",
    "exempt": "Exempt",
    "export": "0% (export)",
}
VAT_RATES = {"standard": Decimal("12"), "zero_rated": Decimal("0"),
             "exempt": Decimal("0"), "export": Decimal("0")}
PRICE_BASIS_LABELS = {"exclusive": "VAT-exclusive", "inclusive": "VAT-inclusive"}


def _tax_info(vat_mode, price_basis, subtotal):
    """The quotation's VAT treatment and the price basis, split out when prices are known.

    A supplier copy without a reply has no VAT treatment yet, so it says "To be stated"."""
    mode = vat_mode if vat_mode in VAT_MODES else None
    rate = VAT_RATES[mode] if mode else Decimal("0")
    basis = price_basis if price_basis in PRICE_BASIS_LABELS else "exclusive"
    out = {"vat_mode": mode, "vat_label": VAT_MODES[mode] if mode else "To be stated", "rate": rate,
           "price_basis": basis, "basis_label": PRICE_BASIS_LABELS[basis],
           "subtotal": None, "vat": None, "total": None}
    if subtotal is not None and mode is not None:
        if basis == "inclusive":
            net = (subtotal * 100 / (100 + rate)).quantize(Decimal("0.01"))
            vat = (subtotal - net).quantize(Decimal("0.01"))
            out.update(subtotal=str(net), vat=str(vat), total=str(subtotal))
        else:
            vat = (subtotal * rate / 100).quantize(Decimal("0.01"))
            out.update(subtotal=str(subtotal), vat=str(vat), total=str(subtotal + vat))
    return out


# ---------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------

def _load_rf(doc_id, user):
    head = req.get_rf(doc_id, user)
    if head is None:
        return None
    items = [{"code": l["item_code"], "name": l["item_name"], "qty": l["qty_requested"],
              "note": "%s delivered" % l["qty_delivered"] if l["qty_delivered"] else ""}
             for l in head["lines"]]
    return _document(
        "RF", TITLES["RF"], head["rf_no"], head["status"], head.get("submitted_at") or head.get("created_at"),
        ("Shop", "%s — %s" % (head["shop"], head["shop_name"])),
        ("Warehouse", "%s — %s" % (head["warehouse"], head["warehouse_name"])),
        [("Requested by", head["requested_by_name"]),
         ("Alert", head["alert_no"] or "–")],
        items, user, doc_id, notes=[head.get("remarks")])


def _load_ref(doc_id, user):
    head = pur.get_ref(doc_id, user)
    if head is None:
        return None
    items = [{"code": l["item_code"], "name": l["item_name"], "qty": l["qty_requested"],
              "note": "%s received" % l["qty_received"] if l["qty_received"] else ""}
             for l in head["lines"]]
    return _document(
        "REF", TITLES["REF"], head["ref_no"], "partly_ordered" if head.get("partly_ordered") else head["status"],
        head.get("submitted_at") or head.get("created_at"),
        ("From", "Warehouse %s" % head["warehouse"]),
        ("To", "Purchasing / Supplier"),
        [("Warehouse", "%s — %s" % (head["warehouse"], head["warehouse_name"])),
         ("Created by", head["created_by_name"])],
        items, user, doc_id, notes=[head.get("remarks")])


def _known(*values):
    """Item facts that are actually filled in (the seed uses N/A for a missing model)."""
    return [str(v) for v in values if v not in (None, "") and str(v).strip().upper() != "N/A"]


def _part_no(line):
    model = _known(line.get("model"))
    return model[0] if model else line["item_code"]


def _party_lines(*lines):
    """Party value for the page and the PDF: one line per non-empty value."""
    return [str(x) for x in lines if x]


def _load_rfq(doc_id, user, supplier_id=None):
    """The RFQ as a quotation request: items with their brand/size/part no., unit price and amount.

    With supplier_id the copy is addressed to that one supplier, does not name the others (suppliers
    should not see who else is quoting) and shows the prices that supplier quoted. Without it, it is the
    internal copy that lists everyone invited and has no prices (there is more than one to show)."""
    rq = pur.get_rfq(doc_id, user)
    if rq is None:
        return None
    chosen = next((s for s in rq["suppliers"] if supplier_id and s["supplier_id"] == supplier_id), None)
    if supplier_id is not None and chosen is None:
        return None
    quote = pur.rfq_supplier_quote(doc_id, chosen["supplier_id"]) if chosen and chosen["quotation_id"] else None
    items, asked = [], []
    for l in rq["items"]:
        info = " · ".join(_known(l.get("brand"), l.get("size"), l.get("model")))
        line = {"code": l["item_code"], "name": l["item_name"], "qty": l["qty_requested"],
                "price": None, "amount": None, "note": info}
        asked.append({"code": l["item_code"], "qty": l["qty_requested"]})      # what the signature covers
        if quote is not None:
            q = quote.get(l["item_id"])
            if q is None:
                line["note"] = "Not offered" + (" · " + info if info else "")
            else:
                taken = min(q["qty_offered"], l["qty_requested"])
                line["price"] = q["unit_price"]
                line["amount"] = str(pur._amount(taken, q["unit_price"]).quantize(Decimal("0.01")))
                if q["qty_offered"] < l["qty_requested"]:
                    line["note"] = "Offers %d of %d" % (q["qty_offered"], l["qty_requested"]) + (
                        " · " + info if info else "")
        items.append(line)
    subtotal = None
    if quote is not None:
        subtotal = sum((Decimal(l["amount"]) for l in items if l["amount"] is not None),
                       Decimal("0")).quantize(Decimal("0.01"))
    tax = _tax_info(chosen.get("quotation_vat_mode") if chosen else None, rq.get("price_basis"), subtotal)
    deadline = _date(rq["reply_deadline"])
    if chosen:
        contact = " · ".join(x for x in (chosen.get("contact_person"), chosen.get("phone")) if x)
        party_to = ("To", _party_lines(
            chosen["supplier_name"] + ("  (Attn: %s)" % contact if contact else ""),
            chosen.get("address"), chosen.get("email")))
        recipients = []
    else:
        party_to = ("To", "Invited suppliers")
        recipients = [("Sent to", ", ".join(s["supplier_name"] for s in rq["suppliers"]) or "–")]
    party_from = ("From", _party_lines(
        "Warehouse %s — %s" % (rq["warehouse"], rq["warehouse_name"]), rq.get("warehouse_address")))
    meta = ([("Reply by", deadline)] if deadline else []) + recipients
    return _document(
        "RFQ", TITLES["RFQ"], rq["rfq_no"], None, rq.get("sent_at") or rq.get("created_at"),
        party_from, party_to, meta, items, user, doc_id, show_prices=True, total=None,
        notes=[rq.get("terms")],
        fingerprint={"from": ("From", "Warehouse %s — %s" % (rq["warehouse"], rq["warehouse_name"])),
                     "to": ("To", "Suppliers"), "items": asked, "total": None},
        extra={"ref_id": rq["ref_id"], "supplier_id": chosen["supplier_id"] if chosen else None,
               "supplier_name": chosen["supplier_name"] if chosen else None,
               "tax": tax})


def _load_po(doc_id, user):
    po = pur.get_po(doc_id, user)
    if po is None:
        return None
    items = [{"code": l["item_code"], "name": l["item_name"], "qty": l["qty_ordered"],
              "size": (_known(l.get("size")) or ["–"])[0],
              "brand": (_known(l.get("brand")) or ["–"])[0],
              "part": _part_no(l),
              "price": l["unit_price"], "amount": l["amount"]}
             for l in po["lines"]]
    contact = " · ".join(x for x in (po.get("supplier_contact"), po.get("supplier_phone")) if x)
    party_from = ("Ship from", _party_lines(
        po["supplier_name"] + ("  (Attn: %s)" % contact if contact else ""), po.get("supplier_address")))
    party_to = ("Ship to", _party_lines(
        "%s — %s" % (po["warehouse_code"], po["warehouse_name"]), po.get("warehouse_address")))
    return _document(
        "PO", TITLES["PO"], po["po_no"], po["status"], po["po_date"],
        party_from, party_to,
        [("REF no.", po["ref_no"]),
         ("Due date", _date(po["expected_date"]) or "–"),
         ("Terms", po.get("terms") or "–")],
        items, user, doc_id, show_prices=True, total=po["total_amount"],
        notes=[po.get("remarks")],
        fingerprint={"from": ("Supplier", po["supplier_name"]),
                     "to": ("Deliver to", "%s — %s" % (po["warehouse_code"], po["warehouse_name"]))},
        extra={"date_label": "Date issued", "total_label": "Total PO amount",
               "columns": [
                   {"label": "Qty", "key": "qty", "num": True, "width": 13},
                   {"label": "Item", "key": "name", "name": True},
                   {"label": "Size", "key": "size", "width": 22},
                   {"label": "Brand", "key": "brand", "width": 19},
                   {"label": "Part no.", "key": "part", "width": 19},
                   {"label": "Unit cost", "key": "price", "num": True, "money": True, "width": 22},
                   {"label": "Amount", "key": "amount", "num": True, "money": True, "width": 23},
               ]})


def _load_ts(doc_id, user):
    ts = dop.get_transfer(doc_id, user)
    if ts is None:
        return None
    items = []
    for l in ts["lines"]:
        received = l.get("qty_received")
        requested = l["qty_requested"]
        items.append({
            "code": l["item_code"], "name": l["item_name"], "qty": l["qty_released"],
            "requested": requested, "dispatched": l["qty_released"], "received": received,
            "diff": None if received is None else received - requested,
            "note": _line_note(l.get("dispatch_note"), l.get("variance_reason")),
        })
    ar = ts.get("ar")
    status = ts["status"]
    if ar and ar["has_variance"] and status == "delivered":
        status = "delivered_with_variance"
    return _document(
        "TS", TITLES["TS"], ts["ts_no"], status,
        ts.get("released_at") or ts.get("created_at"),
        ("From", "%s — %s" % (ts["from_code"], ts["from_name"])),
        ("To", "%s — %s" % (ts["shop_code"], ts["shop_name"])),
        [("RF no.", ts["rf_no"]),
         ("Driver", ts["driver_name"] or "–"),
         ("Vehicle", ts["vehicle_plate"] or "–"),
         ("Driver contact", ts.get("driver_contact") or "–")],
        items, user, doc_id,
        qty_columns=[("requested", "Requested"), ("dispatched", "Dispatched"),
                     ("received", "Received")],
        qty_totals=_qty_totals(items, ["requested", "dispatched", "received", "diff"]),
        notes=[ts.get("remarks"),
               ("The driver could not sign on screen. Released with this reason: %s" % ts["driver_paper_reason"])
               if ts.get("driver_paper_reason") else None],
        prepared=[])


def _load_ar(doc_id, user):
    ar = _b().one(
        "SELECT ar.*, u.full_name AS received_by_name, t.ts_no, t.from_location_id, t.to_location_id "
        "FROM acknowledgment_receipts ar JOIN transfer_slips t ON t.id = ar.ts_id "
        "JOIN users u ON u.id = ar.received_by WHERE ar.id = :i", i=doc_id)
    if ar is None:
        return None
    ts = dop.get_transfer(ar["ts_id"], user)
    if ts is None:
        return None
    rows = _b().all(
        "SELECT ari.*, i.item_code, i.item_name, ti.dispatch_note, "
        "COALESCE(ti.qty_needed, x.qty_requested, ari.qty_expected) AS qty_requested "
        "FROM acknowledgment_receipt_items ari JOIN items i ON i.id = ari.item_id "
        "LEFT JOIN transfer_slip_items ti ON ti.id = ari.ts_item_id "
        "LEFT JOIN requisition_items x ON x.id = ti.rf_item_id "
        "WHERE ari.ar_id = :i ORDER BY i.item_name", i=doc_id)
    items = []
    for l in rows:
        requested = l["qty_requested"]
        items.append({
            "code": l["item_code"], "name": l["item_name"], "qty": l["qty_received"],
            "requested": requested, "received": l["qty_received"],
            "diff": l["qty_received"] - requested,
            "note": _line_note(l.get("dispatch_note"), l.get("variance_reason")),
        })
    diffs = [it["diff"] for it in items]
    return _document(
        "AR", TITLES["AR"], ar["ar_no"],
        "delivered_with_variance" if any(diffs) else "delivered",
        ar["received_at"], ("From", "%s — %s" % (ts["from_code"], ts["from_name"])),
        ("To", "%s — %s" % (ts["shop_code"], ts["shop_name"])),
        [("TS no.", ar["ts_no"]),
         ("Received by", ar["received_by_name"]),
         ("Variance", dop.variance_label(diffs))],
        items, user, doc_id,
        qty_columns=[("requested", "Requested"), ("received", "Received")],
        qty_totals=_qty_totals(items, ["requested", "received", "diff"]),
        notes=[ar.get("remarks")])


def draft_ar(ts_id, user):
    """The AR as it will read once the shop confirms: no signature, nothing counted yet.

    Shown on the receiving screen so the shop sees the document it is about to
    acknowledge. doc_id is 0: there is no saved AR row until confirmation.
    """
    ts = dop.get_transfer(ts_id, user)
    if ts is None or ts["status"] != "in_transit":
        return None
    items = [{"code": l["item_code"], "name": l["item_name"], "qty": l["qty_released"],
              "requested": l["qty_requested"], "received": None, "diff": None,
              "note": _line_note(l.get("dispatch_note"))}
             for l in ts["lines"]]
    return _document(
        "AR", TITLES["AR"], inv.peek_doc_no("AR"), "pending", dt.date.today().isoformat(),
        ("From", "%s — %s" % (ts["from_code"], ts["from_name"])),
        ("To", "%s — %s" % (ts["shop_code"], ts["shop_name"])),
        [("TS no.", ts["ts_no"]), ("Variance", "–")],
        items, user, 0,
        qty_columns=[("requested", "Requested"), ("received", "Received")],
        qty_totals=_qty_totals(items, ["requested", "received", "diff"]))


def _load_rm(doc_id, user):
    rm = dop.get_receiving(doc_id, user)
    if rm is None:
        return None
    def _remarks(l):
        parts = []
        if l["qty_rejected"]:
            parts.append("%d rejected" % l["qty_rejected"])
        if l.get("reject_reason"):
            parts.append(l["reject_reason"])
        return " — ".join(parts)
    items = [{"code": l["item_code"], "name": l["item_name"], "qty": l["qty_accepted"],
              "remarks": _remarks(l)} for l in rm["lines"]]
    return _document(
        "RM", TITLES["RM"], rm["rm_no"], "received", rm["received_date"],
        ("Supplier", rm["supplier_name"]),
        ("Received at", _location(rm["warehouse_id"])),
        [("PO no.", rm["po_no"]), ("REF no.", rm["ref_no"]),
         ("Supplier DR no.", rm["supplier_dr_no"] or "–"),
         ("Recorded", (str(rm.get("created_at") or "")[:16]) or "–")]
        + ([("Supplier invoice no.", rm["supplier_invoice_no"])] if rm.get("supplier_invoice_no") else [])
        + ([("Delivered by", rm["delivered_by"])] if rm.get("delivered_by") else []),
        items, user, doc_id, notes=[rm.get("remarks")],
        prepared=[("Received by", rm["received_by_name"])],
        extra={"date_label": "Received",
               "columns": [
                   {"label": "Code", "key": "code", "width": 14},
                   {"label": "Item", "key": "name", "name": True},
                   {"label": "Accepted", "key": "qty", "num": True, "width": 14},
                   {"label": "Remarks", "key": "remarks", "width": 38},
               ]})


def _load_dr(doc_id, user):
    dr = dop.get_discrepancy(doc_id, user)
    if dr is None:
        return None
    items = [{"code": l["item_code"], "name": l["item_name"], "qty": l["qty_short"],
              "note": "rejected %s · replaced %s · open %s"
                      % (l["qty_rejected"], l["qty_replaced"], l["qty_outstanding"])}
             for l in dr["lines"]]
    return _document(
        "DR", TITLES["DR"], dr["report_no"], dr["status"], dr["created_at"],
        ("Supplier", dr["supplier_name"]),
        ("Warehouse", _location(dr["warehouse_id"])),
        [("PO no.", dr["po_no"]), ("RM no.", dr["rm_no"]),
         ("Outstanding", dr["qty_outstanding"]),
         ("Resolved", _date(dr.get("resolved_at")) or "–")],
        items, user, doc_id, notes=[dr.get("follow_up_notes")])


LOADERS = {"RF": _load_rf, "REF": _load_ref, "RFQ": _load_rfq, "PO": _load_po, "TS": _load_ts,
           "AR": _load_ar, "RM": _load_rm, "DR": _load_dr}


def load(doc_type, doc_id, user, supplier_id=None):
    """supplier_id only matters for an RFQ (the copy addressed to one supplier)."""
    doc_type = (doc_type or "").upper()
    loader = LOADERS.get(doc_type)
    if loader is None:
        return None
    if doc_type == "RFQ":
        return loader(doc_id, user, supplier_id=supplier_id)
    return loader(doc_id, user)


def sign_manual(user, doc_type, doc_id, slot):
    """The manager presses Sign on the document page (RM, DR). Returns the slot label."""
    doc_type = (doc_type or "").upper()
    spec = signing.slot_def(doc_type, slot)
    if spec is None:
        raise InventoryError("Unknown signature line.")
    if spec["mode"] != "manual":
        raise InventoryError("This line is signed by the button that sends the document, not here.")
    doc = load(doc_type, doc_id, user)
    if doc is None:
        raise InventoryError("Document not found, or it is not yours to sign.")
    return signing.sign_slot(user, doc_type, doc_id, slot, doc["doc_hash"])


def sign_on_action(user, doc_type, doc_id, *slots, skip_if_signed=False):
    """Sign inside a workflow action (same transaction). The signer is the
    logged-in account. Raises InventoryError, which rolls the whole action back."""
    doc_type = (doc_type or "").upper()
    doc = load(doc_type, doc_id, user)
    if doc is None:
        raise InventoryError("Could not sign: the document was not found.")
    labels = []
    for slot in slots:
        label = signing.sign_slot(user, doc_type, doc_id, slot, doc["doc_hash"],
                                  skip_if_signed=skip_if_signed)
        if label:
            labels.append(label)
    return labels


def driver_signature(ts):
    """The driver's signature for this TS, or None. A signature only counts for the driver
    who is assigned now (the name must still match), so reassigning the driver never reuses it."""
    sig = signing.signatures_for("TS", ts["id"]).get("driver")
    if sig and sig["signer_name"] == (ts.get("driver_name") or ""):
        return sig
    return None


def capture_driver_signature(user, ts_id, data_url):
    """The driver signs on a warehouse screen after loading (status 'loaded')."""
    ts = dop.get_transfer(ts_id, user)
    if ts is None:
        raise InventoryError("Transfer slip not found.")
    if ts["status"] != "loaded":
        raise InventoryError("The driver signs after the loading check, before the manager releases the TS.")
    if not ts.get("driver_name"):
        raise InventoryError("Assign a driver to this transfer slip first.")
    try:
        png = signing.normalize_signature(signing.decode_data_url(data_url))
    except ValueError as e:
        raise InventoryError(str(e))
    doc = load("TS", ts_id, user)
    signing.capture_driver(user, ts_id, ts["driver_name"], png, doc["doc_hash"])
    return ts["driver_name"]


def require_driver_clearance(user, ts, paper_reason=""):
    """Release gate: the driver has signed on screen, or the manager gives a written reason
    (the driver signed on paper / could not sign). Nothing is released unsigned and unexplained."""
    if driver_signature(ts):
        return
    reason = (paper_reason or "").strip()
    if not reason:
        raise InventoryError("The driver has not signed yet. Ask the warehouse staff to capture the driver's "
                             "signature, or write why it could not be done on screen.")
    if len(reason) > 300:
        raise InventoryError("The reason can be at most 300 characters.")
    inv.backend().execute("UPDATE transfer_slips SET driver_paper_reason = :r WHERE id = :i", r=reason, i=ts["id"])
    inv.write_audit(user["id"], "driver_paper", "transfer_slips", ts["id"], new={"reason": reason})


def pending_signatures(user, limit=50):
    """Documents that wait for THIS manager's Sign button (receiving memos and
    discrepancy reports, which staff may have recorded). Newest first."""
    role = user.get("role")
    loc = user.get("location_id")
    rows = []
    try:
        if role == "warehouse_manager" and loc:
            for r in inv.backend().all(
                    "SELECT gr.id, gr.rm_no AS doc_no, gr.received_date AS doc_date FROM goods_receipts gr "
                    "JOIN purchase_orders po ON po.id = gr.po_id JOIN replenishments r ON r.id = po.ref_id "
                    "WHERE r.warehouse_id = :l AND NOT EXISTS (SELECT 1 FROM document_signatures s "
                    "WHERE s.doc_type = 'RM' AND s.doc_id = gr.id AND s.slot = 'checked_by') "
                    "ORDER BY gr.id DESC LIMIT :n", l=loc, n=limit):
                rows.append(dict(r, doc_type="RM", slot="checked_by", line="Checked by"))
            for r in inv.backend().all(
                    "SELECT d.id, d.report_no AS doc_no, d.created_at AS doc_date FROM discrepancy_reports d "
                    "JOIN purchase_orders po ON po.id = d.po_id JOIN replenishments r ON r.id = po.ref_id "
                    "WHERE r.warehouse_id = :l AND NOT EXISTS (SELECT 1 FROM document_signatures s "
                    "WHERE s.doc_type = 'DR' AND s.doc_id = d.id AND s.slot = 'prepared_by') "
                    "ORDER BY d.id DESC LIMIT :n", l=loc, n=limit):
                rows.append(dict(r, doc_type="DR", slot="prepared_by", line="Prepared by"))
        elif role == "owner":
            for r in inv.backend().all(
                    "SELECT d.id, d.report_no AS doc_no, d.created_at AS doc_date FROM discrepancy_reports d "
                    "WHERE EXISTS (SELECT 1 FROM document_signatures s WHERE s.doc_type = 'DR' "
                    "AND s.doc_id = d.id AND s.slot = 'prepared_by') AND NOT EXISTS (SELECT 1 FROM "
                    "document_signatures s WHERE s.doc_type = 'DR' AND s.doc_id = d.id AND s.slot = 'noted_by') "
                    "ORDER BY d.id DESC LIMIT :n", n=limit):
                rows.append(dict(r, doc_type="DR", slot="noted_by", line="Noted by"))
    except Exception:
        inv.rollback()
        return []
    for r in rows:
        r["doc_date"] = _date(r.get("doc_date"))
        r["title"] = TITLES[r["doc_type"]]
    return rows
