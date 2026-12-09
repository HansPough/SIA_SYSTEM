#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the concise short-bond overview set (6 sheets, 8.5 x 11 in, 1/2 in margins).

One module story per sheet: a short description, Start, the flow, a decision, End, and the
central database cylinder that stores the forms.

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
M = 50
X = 60
FW = 340
BR = 440
DBX, DBW = 460, 300
TOTAL = 6
INK = "#111827"
MUTED = "#4B5563"


class Stack:
    def __init__(self, page, x, y=126, w=FW, gap=26):
        self.page, self.x, self.y, self.w, self.gap = page, x, y, w, gap

    def add(self, kind, nid, text="", **kw):
        w = kw.pop("w", self.w)
        x = self.x + (self.w - w) / 2 if kind in ("start", "end") else self.x
        node = self.page.add(kind, nid, x, self.y, text, w=w, **kw)
        self.y = node.bottom + self.gap
        return node


def sheet(pid, tag, desc):
    p = bf.Page(pid, tag, W, H)
    p.text(X, 58, 640, 28, "3T Tire Supply — Proposed System Flowchart", 18, True, INK)
    p.text(600, 64, 190, 18, tag, 10, False, MUTED, align="right")
    p.text(X, 92, 700, 18, desc, 10, False, MUTED)
    return p


def database(p, x, y, names, h=210):
    lines = ["CENTRAL DATABASE", ""] + names
    return p.add("db", f"db-{x}-{y}", x, y, "", w=DBW, h=h, lines=lines,
                 fill="#E8F1F8", stroke="#5B7C99")


def finish(p, idx):
    p.text(690, 1026, 100, 14, f"Sheet {idx} of {TOTAL}", 8.5, True, "#374151")


def data_edge(p, node, db, x, y):
    p.edge(node, db, exit=(1.0, 0.5), entry=(0.0, 0.5), dashed=True, color="#64748B",
           points=[(x, node.cy), (x, y)], width=1.2)


# --------------------------------------------------------------------------
# 1  requisition
# --------------------------------------------------------------------------


def sheet_req():
    p = sheet("req", "Requisition",
              "The shop manager turns a low-stock alert into a requisition form for the warehouse.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    a2 = s.add("process", "a2", "Low-stock alert")
    d1 = s.add("decision", "d1", "Dismiss the alert?")
    rf = s.add("document", "rf", "Generate the RF (electronic form)")
    op = s.add("process", "op", "Submit the RF (status Open)")
    q = s.add("process", "q", "Queue the RF for the warehouse")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(st, a2)
    p.down(a2, d1)
    p.down(d1, rf, "NO")
    p.down(rf, op)
    p.down(op, q)
    p.down(q, en)

    dis = p.add("process", "dis", BR, d1.y, "Dismiss the alert with a reason", w=FW)
    dend = p.add("end", "dend", BR + 105, dis.bottom + 26, "End", w=130, h=42)
    p.side(d1, dis)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "YES", 9, True, MUTED)
    p.down(dis, dend)

    db = database(p, DBX, 560,
                  ["requisitions", "requisition_items", "notifications",
                   "document_signatures"], h=250)
    data_edge(p, rf, db, 430, 650)

    finish(p, 1)
    return p


# --------------------------------------------------------------------------
# 2  inventory 1/2
# --------------------------------------------------------------------------


def sheet_inv1():
    p = sheet("inv1", "Inventory 1/2",
              "Sales and issues reduce the shop stock; the system watches the reorder point.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    a2 = s.add("process", "a2", "Record a sale or issue")
    a3 = s.add("process", "a3", "Deduct the shop stock")
    d1 = s.add("decision", "d1", "At or below ROP?")

    p.down(st, a2)
    p.down(a2, a3)
    p.down(a3, d1)

    yes = p.add("process", "yes", 165, 540, "Low-stock alert", w=130)
    no = p.add("end", "no", 440, 540, "End", w=130, h=42)
    p.down(d1, yes, "YES")
    p.side(d1, no)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)

    cout = p.add("connector", "cout", 165, 616, "To sheet 1", w=130)
    p.down(yes, cout)

    db = database(p, DBX, 126, ["items", "rop", "stock_balances", "stock_movements"], h=210)
    data_edge(p, a3, db, 430, 300)

    p.add("note", "ropnote", 460, 380,
          "The owner sets the ROP, maximum level and lead time for every item and location.",
          w=310)

    finish(p, 2)
    return p


# --------------------------------------------------------------------------
# 3  inventory 2/2
# --------------------------------------------------------------------------


def sheet_inv2():
    p = sheet("inv2", "Inventory 2/2",
              "The warehouse reserves the request and records the stock that leaves and arrives.")
    s = Stack(p, X, 126)
    cin = s.add("connector", "cin", "From sheet 1", w=180)
    a1 = s.add("process", "a1", "Check the stock and reserve the request")
    d1 = s.add("decision", "d1", "Shortage?")
    a2 = s.add("process", "a2", "Release the transfer slip and deduct warehouse stock")
    a3 = s.add("process", "a3", "Sign the acknowledgment and add the received stock")
    a4 = s.add("process", "a4", "Update the RF status")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(cin, a1)
    p.down(a1, d1)
    p.down(d1, a2, "NO")
    p.down(a2, a3)
    p.down(a3, a4)
    p.down(a4, en)

    alert = p.add("process", "alert", BR, d1.y, "Raise a restock alert", w=FW)
    cout = p.add("connector", "cout", 520, alert.bottom + 26, "To sheet 4", w=180)
    p.side(d1, alert)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "YES", 9, True, MUTED)
    p.down(alert, cout)

    db = database(p, DBX, 600,
                  ["reservations", "stock_balances", "stock_movements", "requisitions"], h=220)
    data_edge(p, a3, db, 430, 660)

    p.add("note", "adjnote", 460, 430,
          "Approved stock adjustments change the balance and are written to the audit log.",
          w=310)

    finish(p, 3)
    return p


# --------------------------------------------------------------------------
# 4  purchasing
# --------------------------------------------------------------------------


def sheet_pur():
    p = sheet("pur", "Purchasing",
              "The warehouse raises a replenishment form, the owner approves it, and the order is issued.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    a1 = s.add("process", "a1", "Restock alert")
    rf = s.add("document", "rf", "Generate the REF (electronic form)")
    a2 = s.add("process", "a2", "The owner approves the REF")
    d1 = s.add("decision", "d1", "Approved?")
    rfq = s.add("document", "rfq", "Generate the RFQ (electronic form)")
    a3 = s.add("process", "a3", "Record the quotations and choose the supplier")
    po = s.add("document", "po", "Generate the PO (electronic form) and send it")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(st, a1)
    p.down(a1, rf)
    p.down(rf, a2)
    p.down(a2, d1)
    p.down(d1, rfq, "YES")
    p.down(rfq, a3)
    p.down(a3, po)
    p.down(po, en)

    rej = p.add("process", "rej", BR, d1.y, "Cancel the REF", w=FW)
    rend = p.add("end", "rend", BR + 105, rej.bottom + 26, "End", w=130, h=42)
    p.side(d1, rej)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)
    p.down(rej, rend)

    db = database(p, DBX, 126,
                  ["replenishments", "rfqs", "quotations", "purchase_orders", "suppliers"], h=230)
    data_edge(p, rf, db, 430, 290)

    finish(p, 4)
    return p


# --------------------------------------------------------------------------
# 5  delivery 1/2
# --------------------------------------------------------------------------


def sheet_del1():
    p = sheet("del1", "Delivery 1/2",
              "The warehouse receives a supplier delivery and records the accepted stock.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    a1 = s.add("process", "a1", "Supplier delivers against the PO")
    a2 = s.add("process", "a2", "Inspect the quantities and condition")
    d1 = s.add("decision", "d1", "Complete?")
    rm = s.add("document", "rm", "Generate the RM (electronic form)")
    a3 = s.add("process", "a3", "Add the accepted stock")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(st, a1)
    p.down(a1, a2)
    p.down(a2, d1)
    p.down(d1, rm, "YES")
    p.down(rm, a3)
    p.down(a3, en)

    dr = p.add("document", "dr", BR, d1.y, "Generate the DR (electronic form)", w=FW)
    fol = p.add("process", "fol", BR, dr.bottom + 26, "Follow up with the supplier", w=FW)
    dend = p.add("end", "dend", BR + 105, fol.bottom + 26, "End", w=130, h=42)
    p.side(d1, dr)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)
    p.down(dr, fol)
    p.down(fol, dend)

    db = database(p, DBX, 560,
                  ["deliveries", "receiving_memos", "discrepancy_reports", "purchase_orders"], h=240)
    data_edge(p, rm, db, 430, 640)

    finish(p, 5)
    return p


# --------------------------------------------------------------------------
# 6  delivery 2/2
# --------------------------------------------------------------------------


def sheet_del2():
    p = sheet("del2", "Delivery 2/2",
              "The warehouse transfers the reserved stock and the shop acknowledges receipt.")
    s = Stack(p, X, 126)
    cin = s.add("connector", "cin", "From sheet 3", w=180)
    ts = s.add("document", "ts", "Generate the TS (electronic form)")
    a1 = s.add("process", "a1", "Assign the driver, load the goods and release the transfer")
    a2 = s.add("process", "a2", "Deliver the goods; the shop checks them")
    d1 = s.add("decision", "d1", "Match?")
    ar = s.add("document", "ar", "Sign the AR (electronic form)")
    a3 = s.add("process", "a3", "Add the received stock and update the RF")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(cin, ts)
    p.down(ts, a1)
    p.down(a1, a2)
    p.down(a2, d1)
    p.down(d1, ar, "YES")
    p.down(ar, a3)
    p.down(a3, en)

    var = p.add("process", "var", BR, d1.y, "Record the variance", w=FW)
    p.side(d1, var)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)
    p.edge(var, ar, exit=(0.5, 1.0), entry=(1.0, 0.5),
           points=[(var.cx, ar.cy)])

    db = database(p, DBX, 126,
                  ["transfer_slips", "acknowledgements", "stock_movements", "requisitions"], h=230)
    data_edge(p, ts, db, 430, 210)

    finish(p, 6)
    return p


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def main():
    pages = [sheet_req(), sheet_inv1(), sheet_inv2(), sheet_pur(), sheet_del1(), sheet_del2()]

    problems = bf.validate(pages)
    out_dir = bf.FLOWS
    preview = os.path.join(out_dir, "preview")
    os.makedirs(preview, exist_ok=True)

    xml = bf.emit(pages)
    target = os.path.join(out_dir, "proposed_system_v6.drawio")
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(xml)

    slugs = ["requisition", "inventory-1", "inventory-2", "purchasing", "delivery-1", "delivery-2"]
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
