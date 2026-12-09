#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the existing (manual) system flowchart set for comparison with the proposed one.

5 short-bond sheets (8.5 x 11 in, 1/2 in margins):
    Requisition, Inventory, Purchasing, Delivery (receiving), Delivery (transfer)

Run
    python docs/flows/tools/build_existing_flowchart.py
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build_flowchart as bf  # noqa: E402

W, H = 850, 1100
X = 25
FW = 360
BR = 440
DBX, DBW = 430, 395
TOTAL = 5
INK = "#111827"
MUTED = "#4B5563"

PAPER = "#F4F1EC"
PAPER_LINE = "#6B7280"
FORM_LINE = "#8A6D3B"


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
    p.text(X, 58, 660, 28, "3T Tire Supply — Existing System Flowchart", 18, True, INK)
    p.text(600, 64, 190, 18, tag, 10, False, MUTED, align="right")
    p.text(X, 92, 700, 18, desc, 10, False, MUTED)
    return p


def records(p, x, y, names, h=210):
    lines = ["MANUAL RECORDS", ""] + names
    return p.add("db", f"rec-{x}-{y}", x, y, "", w=DBW, h=h, lines=lines,
                 fill="#F5EFE6", stroke="#8A6D3B")


def paper(p, nid, x, y, text, w=FW):
    return p.add("document", nid, x, y, text, w=w, fill="#FFFFFF", stroke=FORM_LINE)


def finish(p, idx):
    p.text(690, 1026, 100, 14, f"Sheet {idx} of {TOTAL}", 8.5, True, "#374151")


def paper_edge(p, node, rec, x, y):
    p.edge(node, rec, exit=(1.0, 0.5), entry=(0.0, 0.5), dashed=True, color="#8A6D3B",
           points=[(x, node.cy), (x, y)], width=1.2)


def proc(stack, nid, text, **kw):
    return stack.add("process", nid, text, fill=PAPER, stroke=PAPER_LINE, **kw)


# --------------------------------------------------------------------------
# 1  requisition
# --------------------------------------------------------------------------


def sheet_req():
    p = sheet("exreq", "Requisition",
              "The shop writes a paper request and sends a photo on WhatsApp; the warehouse records it.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    a1 = proc(s, "a1", "Notice the low stock on the shelf")
    form = paper(p, "form", X, s.y, "Write the request on a paper form")
    s.y = form.bottom + s.gap
    a2 = proc(s, "a2", "The shop manager signs it")
    d1 = s.add("decision", "d1", "Approved?")
    a3 = proc(s, "a3", "Photograph the signed request and send it on WhatsApp")
    a4 = proc(s, "a4", "Record the request in the warehouse logbook")
    cout2 = s.add("connector", "cout2", "To sheet 2", w=130, link="exinv")

    p.down(st, a1)
    p.down(a1, form)
    p.down(form, a2)
    p.down(a2, d1)
    p.down(d1, a3, "YES")
    p.down(a3, a4)
    p.down(a4, cout2)

    dis = proc(_Side(p, BR, d1.y), "dis", "Revise or discard the request")
    p.side(d1, dis)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)
    dend = p.add("end", "dend", BR + 105, dis.bottom + 26, "End", w=130, h=42)
    p.down(dis, dend)

    rec = records(p, DBX, 120,
                  ["paper request forms", "warehouse logbook", "stock cards", "WhatsApp photos"], h=230)
    paper_edge(p, form, rec, 430, rec.cy)

    finish(p, 1)
    return p


# --------------------------------------------------------------------------
# 2  inventory
# --------------------------------------------------------------------------


def sheet_inv():
    p = sheet("exinv", "Inventory",
              "Stock is kept on cards; the warehouse checks a request, then issues it or asks purchasing to buy.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    a1 = proc(s, "a1", "Write the sale in the sales logbook")
    a2 = proc(s, "a2", "Update the stock card by hand")
    d1 = s.add("decision", "d1", "Looks low on the shelf?")

    p.down(st, a1)
    p.down(a1, a2)
    p.down(a2, d1)

    yes = p.add("process", "yes", 165, 540, "Send a WhatsApp message to the shop manager", w=130,
                fill=PAPER, stroke=PAPER_LINE)
    no = p.add("end", "no", 440, 540, "End", w=130, h=42)
    p.down(d1, yes, "YES")
    p.side(d1, no)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)

    cout = p.add("connector", "cout", 165, 616, "To sheet 1", w=130, link="exreq")
    p.down(yes, cout)

    rec = records(p, DBX, 126, ["sales logbook", "stock cards", "count sheets", "WhatsApp messages"], h=220)
    paper_edge(p, a2, rec, 430, 290)

    p.add("note", "count", 460, 380, "Stock is counted physically once a month.", w=310)

    # The warehouse checks the request from the shop on this page.
    p.text(X, 684, 300, 18, "Request from the shop", 10, True, MUTED)
    bs = Stack(p, X, 704, gap=10)
    cin = bs.add("connector", "cin", "From sheet 1", w=130, h=42, link="exreq")
    bcheck = proc(bs, "bcheck", "Check the stock for the request")
    bd = bs.add("decision", "bd", "Items in stock?")
    bissue = proc(bs, "bissue", "Issue the items from stock")
    cout5 = bs.add("connector", "cout5", "To sheet 5", w=130, h=42, link="extr")

    p.down(cin, bcheck)
    p.down(bcheck, bd)
    p.down(bd, bissue, "YES")
    p.down(bissue, cout5)

    bno = proc(_Side(p, BR, bd.y), "bno", "Send the request to purchasing")
    p.side(bd, bno)
    p.text(bd.right + 8, bd.cy - 26, 40, 16, "NO", 9, True, MUTED)
    cout3 = p.add("connector", "cout3", BR + 115, bno.bottom + 20, "To sheet 3", w=130, h=42, link="expur")
    p.down(bno, cout3)

    finish(p, 2)
    return p


# --------------------------------------------------------------------------
# 3  purchasing
# --------------------------------------------------------------------------


def sheet_pur():
    p = sheet("expur", "Purchasing",
              "The warehouse asks suppliers for prices on WhatsApp and sends the typed PO the same way.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    a1 = proc(s, "a1", "Receive the paper request from the warehouse")
    a2 = proc(s, "a2", "Check the stock card")
    a3 = proc(s, "a3", "Ask suppliers for prices on WhatsApp")
    req = paper(p, "req", X, s.y, "Write the purchase request")
    s.y = req.bottom + s.gap
    sent = proc(s, "sent", "Photograph the request and send it to the owner on WhatsApp")
    a4 = proc(s, "a4", "The owner approves the paper")
    d1 = s.add("decision", "d1", "Approved?")
    po = paper(p, "po", X, s.y, "Type the PO in Word or Excel")
    s.y = po.bottom + s.gap
    a5 = proc(s, "a5", "Send the PO on WhatsApp to the supplier")
    cout4 = s.add("connector", "cout4", "To sheet 4", w=130, link="exrecv")

    p.down(st, a1)
    p.down(a1, a2)
    p.down(a2, a3)
    p.down(a3, req)
    p.down(req, sent)
    p.down(sent, a4)
    p.down(a4, d1)
    p.down(d1, po, "YES")
    p.down(po, a5)
    p.down(a5, cout4)

    rej = proc(_Side(p, BR, d1.y), "rej", "No order placed")
    p.side(d1, rej)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)
    rend = p.add("end", "rend", BR + 105, rej.bottom + 26, "End", w=130, h=42)
    p.down(rej, rend)

    rec = records(p, DBX, 126,
                  ["purchase requests", "PO folder", "supplier price list", "WhatsApp messages"], h=230)
    paper_edge(p, req, rec, 430, rec.cy)

    finish(p, 3)
    return p


# --------------------------------------------------------------------------
# 4  delivery - receiving
# --------------------------------------------------------------------------


def sheet_recv():
    p = sheet("exrecv", "Delivery 1/2",
              "The supplier delivers; the signed receipt photo is sent on WhatsApp; a shortage stays on paper.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    a1 = proc(s, "a1", "Supplier delivers the goods")
    a2 = proc(s, "a2", "Count the items by hand")
    d1 = s.add("decision", "d1", "All items correct?")
    doc = paper(p, "doc", X, s.y, "Sign the receipt and send a photo on WhatsApp")
    s.y = doc.bottom + s.gap
    a3 = proc(s, "a3", "Update the stock card by hand")
    cout5 = s.add("connector", "cout5", "To sheet 5", w=130, link="extr")

    p.down(st, a1)
    p.down(a1, a2)
    p.down(a2, d1)
    p.down(d1, doc, "YES")
    p.down(doc, a3)
    p.down(a3, cout5)

    var = proc(_Side(p, BR, d1.y), "var", "Write the shortage and send a photo")
    p.side(d1, var)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)
    fix = proc(_Side(p, BR, var.bottom + 26), "fix", "Update the stock card by hand")
    p.down(var, fix)
    cout5b = p.add("connector", "cout5b", BR + 115, fix.bottom + 26, "To sheet 5", w=130, link="extr")
    p.down(fix, cout5b)

    rec = records(p, DBX, 690, ["delivery receipts", "stock cards", "WhatsApp photos"], h=210)
    paper_edge(p, doc, rec, 430, rec.cy)

    finish(p, 4)
    return p


# --------------------------------------------------------------------------
# 5  delivery - transfer
# --------------------------------------------------------------------------


def sheet_transfer():
    p = sheet("extr", "Delivery 2/2",
              "The transfer is handwritten; the signed copy is photographed and sent on WhatsApp.")
    s = Stack(p, X, 126)
    st = s.add("start", "st", "Start", w=130, h=42)
    slip = paper(p, "slip", X, s.y, "Write the transfer slip by hand")
    s.y = slip.bottom + s.gap
    a1 = proc(s, "a1", "Load the goods")
    a2 = proc(s, "a2", "Driver delivers to the shop")
    a3 = proc(s, "a3", "The shop counts, signs, and sends a WhatsApp photo")
    d1 = s.add("decision", "d1", "Complete?")
    a4 = proc(s, "a4", "Update both stock cards by hand")
    en = s.add("end", "en", "End", w=130, h=42)

    p.down(st, slip)
    p.down(slip, a1)
    p.down(a1, a2)
    p.down(a2, a3)
    p.down(a3, d1)
    p.down(d1, a4, "YES")
    p.down(a4, en)

    var = proc(_Side(p, BR, d1.y), "var", "Write the shortage and send a photo")
    p.side(d1, var)
    p.text(d1.right + 8, d1.cy - 26, 40, 16, "NO", 9, True, MUTED)
    fix = proc(_Side(p, BR, var.bottom + 26), "fix", "Correct the stock card by hand")
    p.down(var, fix)
    dend = p.add("end", "dend", BR + 105, fix.bottom + 26, "End", w=130, h=42)
    p.down(fix, dend)

    rec = records(p, DBX, 126, ["transfer slips", "delivery receipts", "stock cards", "WhatsApp photos"], h=230)
    paper_edge(p, slip, rec, 430, rec.cy)

    finish(p, 5)
    return p


# --------------------------------------------------------------------------


class _Side(Stack):
    """A one-node helper so side boxes share the same look."""

    def __init__(self, page, x, y):
        super().__init__(page, x, y)


def main():
    pages = [sheet_req(), sheet_inv(), sheet_pur(), sheet_recv(), sheet_transfer()]

    problems = bf.validate(pages)
    out_dir = bf.FLOWS
    preview = os.path.join(out_dir, "preview")
    os.makedirs(preview, exist_ok=True)

    xml = bf.emit(pages)
    target = os.path.join(out_dir, "existing_system.drawio")
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(xml)

    slugs = ["requisition", "inventory", "purchasing", "receiving", "transfer"]
    for i, p in enumerate(pages):
        path = os.path.join(preview, f"existing-{i + 1:02d}-{slugs[i]}.png")
        bf.render_page(p, path)
        print(f"sheet {i + 1}: {p.name}")

    for prob in problems:
        print("CHECK:", prob)
    if not problems:
        print("CHECK: no overlaps, out-of-page shapes or edge/node crossings")
    print("wrote", target)


if __name__ == "__main__":
    main()
