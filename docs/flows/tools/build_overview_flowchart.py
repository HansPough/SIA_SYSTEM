#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the concise short-bond overview set (6 sheets, 8.5 x 11 in, 1/2 in margins).

One module story per sheet: a short description, Start, the flow, a decision, End, and the
central database cylinder that stores the forms. The wiring is deliberately orthogonal:
the main path is one column, exceptions branch to the right, and the database sits in a
free block so its dashed "stored" line does not cross the flow.

Run
    python docs/flows/tools/build_overview_flowchart.py
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build_flowchart as bf  # noqa: E402

W, H = 850, 1100
M = 25
X = 25
FW = 360
BR = 420
DBX, DBW = 430, 395
DATA_X = 402
TOTAL = 7
INK = "#111827"
MUTED = "#4B5563"


class Stack:
    def __init__(self, page, x, y=126, w=FW, gap=24):
        self.page, self.x, self.y, self.w, self.gap = page, x, y, w, gap

    def add(self, kind, nid, text="", **kw):
        w = kw.pop("w", self.w)
        x = self.x + (self.w - w) / 2 if kind in ("start", "end") else self.x
        node = self.page.add(kind, nid, x, self.y, text, w=w, **kw)
        self.y = node.bottom + self.gap
        return node


def sheet(pid, tag, desc):
    p = bf.Page(pid, tag, W, H)
    p.text(X, 38, 660, 28, "3T Tire Supply — Proposed System Flowchart", 18, True, INK)
    p.text(620, 44, 205, 18, tag, 10, False, MUTED, align="right")
    p.text(X, 72, 720, 18, desc, 10, False, MUTED)
    return p


def database(p, x, y, names, h=230):
    lines = ["CENTRAL DATABASE", ""] + names
    return p.add("db", f"db-{x}-{y}", x, y, "", w=DBW, h=h, lines=lines,
                 fill="#E8F1F8", stroke="#5B7C99")


def finish(p, idx):
    p.text(700, 1050, 110, 14, f"Sheet {idx} of {TOTAL}", 8.5, True, "#374151")


def data_edge(p, node, db, x, exit_y=0.5, entry_y=0.5):
    """A plain dashed line from a form to the cylinder that stores it."""
    ey = db.y + db.h * entry_y
    p.edge(node, db, exit=(1.0, exit_y), entry=(0.0, entry_y), dashed=True, color="#64748B",
           points=[(x, node.y + node.h * exit_y), (x, ey)], width=1.2)


# --------------------------------------------------------------------------
# 1  requisition
# --------------------------------------------------------------------------


def sheet_req():
    p = sheet("req", "Requisition",
              "The shop manager turns a low-stock alert (or a blank form) into a requisition for the warehouse.")
    s = Stack(p, X, 112, gap=24)
    st = s.add("start", "st", "Start", w=130, h=42)
    f2 = s.add("connector", "f2", "From sheet 2", w=180, link="inv1")
    a2 = s.add("process", "a2", "Low-stock alert")
    rf = s.add("document", "rf", "Generate the RF (electronic form)")
    op = s.add("process", "op", "Sign & submit the RF (status Open)")
    q = s.add("process", "q", "Queue the RF for the warehouse")
    cout = p.add("connector", "cout", X + 80, q.bottom + 24, "To sheet 3", w=180, link="inv2")

    p.down(st, f2)
    p.down(f2, a2)
    p.down(a2, rf)
    p.down(rf, op)
    p.down(op, q)
    p.down(q, cout)

    db = database(p, DBX, 200,
                  ["requisitions", "requisition_items", "document_signatures",
                   "notifications", "audit_log"], h=230)
    data_edge(p, rf, db, DATA_X, entry_y=0.50)

    p.add("note", "opt", 430, 460,
          "A blank RF can also be created without an alert; the alert is the usual trigger.",
          w=300)

    finish(p, 1)
    return p


# --------------------------------------------------------------------------
# 2  inventory 1/2
# --------------------------------------------------------------------------


def sheet_inv1():
    p = sheet("inv1", "Inventory 1/2",
              "Sales and issues reduce the shop stock; the system watches each item's reorder point.")
    s = Stack(p, X, 112, gap=22)
    st = s.add("start", "st", "Start", w=130, h=42)
    a2 = s.add("process", "a2", "Record a sale or issue")
    a3 = s.add("process", "a3", "Deduct the shop stock")
    d1 = s.add("decision", "d1", "At or below ROP?")

    p.down(st, a2)
    p.down(a2, a3)
    p.down(a3, d1)

    yes = p.add("process", "yes", X, d1.bottom + 28, "Low-stock alert", w=FW)
    cout = p.add("connector", "cout", X + 80, yes.bottom + 24, "To sheet 1", w=180, link="req")
    p.down(d1, yes, "YES")
    p.down(yes, cout)

    no = p.add("end", "no", BR, 430, "End", w=130, h=42)
    p.side(d1, no, "NO")

    db = database(p, DBX, 200,
                  ["items", "item_location_settings", "stock_balances",
                   "stock_ledger", "stock_issues", "notifications"], h=220)
    data_edge(p, a3, db, DATA_X, entry_y=0.50)

    finish(p, 2)
    return p


# --------------------------------------------------------------------------
# 3  inventory 2/2
# --------------------------------------------------------------------------


def sheet_inv2():
    p = sheet("inv2", "Inventory 2/2",
              "The warehouse reserves what is available, ships it, and orders the balance.")
    s = Stack(p, X, 112, gap=22)
    cin = s.add("connector", "cin", "From sheet 1", w=180, link="req")
    a1 = s.add("process", "a1", "Check the stock and reserve the request")
    d1 = s.add("decision", "d1", "Shortage?")

    p.down(cin, a1)
    p.down(a1, d1)

    no6 = p.add("connector", "no6", X + 80, d1.bottom + 26, "To sheet 7", w=180, link="del2")
    p.down(d1, no6, "NO")

    alert = p.add("process", "alert", BR, d1.cy + 60,
                  "Ship what is available; raise a restock alert for the balance", w=FW)
    cout7 = p.add("connector", "cout7", BR, alert.bottom + 24, "To sheet 7", w=180, link="del2")
    cout4 = p.add("connector", "cout4", BR + 200, alert.bottom + 24, "To sheet 4", w=180, link="pur1")
    p.side(d1, alert, "YES")
    p.edge(alert, cout7, exit=(0.25, 1.0), entry=(0.5, 0.0))
    p.edge(alert, cout4, exit=(0.75, 1.0), entry=(0.5, 0.0))

    db = database(p, DBX, 126,
                  ["reservations", "stock_balances", "requisition_items", "notifications"], h=200)
    data_edge(p, a1, db, DATA_X, entry_y=0.50)

    finish(p, 3)
    return p


# --------------------------------------------------------------------------
# 4  purchasing
# --------------------------------------------------------------------------


def sheet_pur1():
    p = sheet("pur1", "Purchasing 1/2",
              "The warehouse prepares the REF, the owner approves it, then either the agreed price or an RFQ is chosen.")
    s = Stack(p, X, 112, gap=18)
    st = s.add("start", "st", "Start", w=130, h=42)
    f3 = s.add("connector", "f3", "From sheet 3", w=180, link="inv2")
    a1 = s.add("process", "a1", "Restock alert")
    rf = s.add("document", "rf", "Generate the REF (electronic form)")
    sub = s.add("process", "sub", "Submit & sign the REF (warehouse manager)")
    d1 = s.add("decision", "d1", "Owner approves the REF?")
    d2 = s.add("decision", "d2", "Agreed price available?")
    rfq = s.add("document", "rfq", "Generate the RFQ (electronic form)")

    p.down(st, f3)
    p.down(f3, a1)
    p.down(a1, rf)
    p.down(rf, sub)
    p.down(sub, d1)
    p.down(d1, d2, "YES")
    p.down(d2, rfq, "NO")

    cout = p.add("connector", "cout", X + 80, rfq.bottom + 24, "To sheet 5", w=180, link="pur2")
    p.down(rfq, cout)

    rej = p.add("end", "rej", BR, d1.cy - 21, "REF rejected", w=200, h=42)
    p.side(d1, rej, "NO")

    agreed = p.add("process", "agreed", BR, d2.cy - 24,
                   "Owner approves at the agreed price", w=FW)
    cout2 = p.add("connector", "cout2", BR + 80, agreed.bottom + 24, "To sheet 5", w=180, link="pur2")
    p.side(d2, agreed, "YES")
    p.down(agreed, cout2)

    db = database(p, DBX, 126,
                  ["replenishments", "replenishment_items", "rfqs", "rfq_items",
                   "rfq_suppliers", "document_signatures"], h=230)
    data_edge(p, rf, db, DATA_X, entry_y=0.35)
    data_edge(p, rfq, db, DATA_X + 14, entry_y=0.72)

    finish(p, 4)
    return p


def sheet_pur2():
    p = sheet("pur2", "Purchasing 2/2",
              "Quoted or agreed, the owner's choice becomes the PO; the warehouse manager signs and sends it.")
    s = Stack(p, X, 112, gap=22)
    cin = s.add("connector", "cin", "From sheet 4 (RFQ)", w=220, link="pur1")
    quotes = s.add("process", "quotes", "Record the quotations and close replies")
    choose = s.add("process", "choose", "Owner chooses the supplier")
    po = s.add("document", "po", "Generate & approve the PO(s) (electronic form)")
    send = s.add("process", "send", "Sign & send the PO (warehouse manager)")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(cin, quotes)
    p.down(quotes, choose)
    p.down(choose, po)
    p.down(po, send)
    p.down(send, en)

    cin2 = p.add("connector", "cin2", BR, 126, "From sheet 4 (agreed price)", w=220, link="pur1")
    agreed = p.add("process", "agreed", BR, cin2.bottom + 24,
                   "Owner approves at the agreed price", w=FW)
    p.down(cin2, agreed)
    p.edge(agreed, po, exit=(0.5, 1.0), entry=(1.0, 0.5), points=[(agreed.cx, po.cy)])

    db = database(p, DBX, 600,
                  ["replenishments", "replenishment_items", "purchase_approvals",
                   "rfqs", "rfq_items", "rfq_suppliers", "quotations", "quotation_items",
                   "purchase_orders", "purchase_order_items", "document_signatures"], h=290)
    data_edge(p, po, db, DATA_X, 0.78, entry_y=0.50)

    finish(p, 5)
    return p


# --------------------------------------------------------------------------
# 5  delivery 1/2
# --------------------------------------------------------------------------


def sheet_del1():
    p = sheet("del1", "Delivery 1/2",
              "Every supplier delivery is recorded on an RM; short or rejected units also open a DR that a replacement resolves.")
    s = Stack(p, X, 112, gap=18)
    st = s.add("start", "st", "Start", w=130, h=42)
    a1 = s.add("process", "a1", "Supplier delivers against the PO")
    a2 = s.add("process", "a2", "Inspect the quantities and condition")
    rm = s.add("document", "rm", "Generate the RM (electronic form)")
    a3 = s.add("process", "a3", "Add the accepted stock")
    d1 = s.add("decision", "d1", "Short or rejected?")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(st, a1)
    p.down(a1, a2)
    p.down(a2, rm)
    p.down(rm, a3)
    p.down(a3, d1)
    p.down(d1, en, "NO")

    dr = p.add("document", "dr", BR, d1.cy - 24, "Generate the DR (electronic form)", w=FW)
    fol = p.add("process", "fol", BR, dr.bottom + 22, "Follow up with the supplier", w=FW)
    res = p.add("process", "res", BR, fol.bottom + 22, "Replacement RM resolves the DR", w=FW)
    dend = p.add("end", "dend", BR + 105, res.bottom + 24, "End", w=130, h=42)
    p.side(d1, dr, "YES")
    p.down(dr, fol)
    p.down(fol, res)
    p.down(res, dend)

    db = database(p, DBX, 126,
                  ["goods_receipts", "goods_receipt_items", "discrepancy_reports",
                   "discrepancy_items", "purchase_orders", "stock_ledger",
                   "document_signatures"], h=240)
    data_edge(p, rm, db, DATA_X, entry_y=0.35)
    p.edge(dr, db, exit=(0.5, 0.0), entry=((dr.cx - db.x) / db.w, 1.0), dashed=True,
           color="#64748B", width=1.2)

    finish(p, 6)
    return p


# --------------------------------------------------------------------------
# 7  delivery 2/2
# --------------------------------------------------------------------------


def sheet_del2():
    p = sheet("del2", "Delivery 2/2",
              "The warehouse prepares, loads and releases the TS; the shop checks the goods and signs the AR.")
    s = Stack(p, X, 112, gap=15)
    cin = s.add("connector", "cin", "From sheet 3", w=180, link="inv2")
    ts = s.add("document", "ts", "Generate & sign the TS (warehouse manager)")
    a1 = s.add("process", "a1", "Assign the driver and vehicle")
    a2 = s.add("process", "a2", "Load and check (warehouse staff signs)")
    a3 = s.add("process", "a3", "Driver signs")
    a4 = s.add("process", "a4", "Release the TS (warehouse manager signs)")
    a5 = s.add("process", "a5", "Deliver; the shop checks the goods")
    d1 = s.add("decision", "d1", "Match?")
    ar = s.add("document", "ar", "Sign the AR (electronic form)")
    a6 = s.add("process", "a6", "Add the received stock; update the RF")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(cin, ts)
    p.down(ts, a1)
    p.down(a1, a2)
    p.down(a2, a3)
    p.down(a3, a4)
    p.down(a4, a5)
    p.down(a5, d1)
    p.down(d1, ar, "YES")
    p.down(ar, a6)
    p.down(a6, en)

    var = p.add("process", "var", BR, d1.cy - 24, "Record the variance", w=FW)
    p.side(d1, var, "NO")
    cb1 = p.add("onpage", "cb1", var.cx - 18, var.bottom + 16, "B", w=36, h=36)
    p.down(var, cb1)
    cb2 = p.add("onpage", "cb2", ar.right + 18, ar.cy - 18, "B", w=36, h=36)
    p.edge(cb2, ar, exit=(0.0, 0.5), entry=(1.0, 0.5))

    db = database(p, DBX, 126,
                  ["transfer_slips", "transfer_slip_items", "reservations",
                   "acknowledgment_receipts", "acknowledgment_receipt_items",
                   "stock_ledger", "requisitions", "document_signatures"], h=240)
    data_edge(p, ts, db, DATA_X, entry_y=0.35)
    data_edge(p, ar, db, DATA_X + 14, exit_y=0.05, entry_y=0.80)

    finish(p, 7)
    return p


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def main():
    pages = [sheet_req(), sheet_inv1(), sheet_inv2(), sheet_pur1(), sheet_pur2(),
             sheet_del1(), sheet_del2()]

    problems = bf.validate(pages)
    out_dir = bf.FLOWS
    preview = os.path.join(out_dir, "preview")
    os.makedirs(preview, exist_ok=True)

    xml = bf.emit(pages)
    target = os.path.join(out_dir, "proposed_system_v6.drawio")
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(xml)

    slugs = ["requisition", "inventory-1", "inventory-2", "purchasing-1",
             "purchasing-2", "delivery-1", "delivery-2"]
    for i, p in enumerate(pages):
        path = os.path.join(preview, f"sheet-{i + 1:02d}-{slugs[i]}.png")
        bf.render_page(p, path)
        print(f"sheet {i + 1}: {p.name}")

    for prob in problems:
        print("CHECK:", prob)
    if not problems:
        print("CHECK: no overlaps, out-of-page shapes or edge/node crossings")
    print("wrote", target)


if __name__ == "__main__":
    main()
