#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the SIA system flowchart (Requisition, Inventory, Purchasing, Delivery).

Outputs
    docs/flows/proposed_system_v6.drawio    editable, 5 pages
    docs/flows/preview/page-N-*.png         one preview per page

Run
    python docs/flows/tools/build_flowchart.py
"""

from __future__ import annotations

import html
import math
import os
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FLOWS = os.path.dirname(HERE)
OUT_DRAWIO = os.path.join(FLOWS, "proposed_system_v6_screen.drawio")  # legacy screen layout, not the print set
OUT_PREVIEW = os.path.join(FLOWS, "preview")

# --------------------------------------------------------------------------
# palette
# --------------------------------------------------------------------------

MOD = {
    "requisition": ("#2F5DA8", "#EAF2FD"),
    "inventory": ("#2E7D4F", "#EAF6EE"),
    "purchasing": ("#A86B12", "#FCF3E3"),
    "delivery": ("#4B4FA8", "#EDEFFB"),
    "system": ("#4B5563", "#F3F4F6"),
    "external": ("#6D28D9", "#F5F0FE"),
    "neutral": ("#374151", "#FFFFFF"),
}
MOD_LABEL = {
    "requisition": "1  Requisition",
    "inventory": "2  Inventory",
    "purchasing": "3  Purchasing",
    "delivery": "4  Delivery",
}

INK = "#111827"
MUTED = "#4B5563"
ARROW = "#374151"

FONT_DIR = r"C:\Windows\Fonts"


def _font(size, bold=False):
    names = ("arialbd.ttf", "segoeuib.ttf") if bold else ("arial.ttf", "segoeui.ttf")
    for name in names:
        path = os.path.join(FONT_DIR, name)
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


F11 = _font(11)
F12 = _font(12)
F12B = _font(12, True)
F10 = _font(10)
F10B = _font(10, True)

BODY_H = 16


def measure(text, font):
    return font.getlength(text)


def wrap_px(text, font, maxw):
    words = str(text).split()
    lines, cur = [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if not cur or measure(trial, font) <= maxw:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def esc(value):
    return html.escape(str(value), quote=True)


# --------------------------------------------------------------------------
# model
# --------------------------------------------------------------------------


@dataclass
class Node:
    id: str
    kind: str
    x: float
    y: float
    w: float
    h: float
    text: str
    role: Optional[str] = None
    fill: str = "#FFFFFF"
    stroke: str = "#374151"
    dashed: bool = False
    link: Optional[str] = None
    body_lines: List[str] = field(default_factory=list)
    role_lines: List[str] = field(default_factory=list)
    font: int = 12
    bold_lines: int = 0

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h


@dataclass
class Edge:
    src: str
    dst: str
    label: str = ""
    points: List[Tuple[float, float]] = field(default_factory=list)
    exit: Tuple[float, float] = (0.5, 1.0)
    entry: Tuple[float, float] = (0.5, 0.0)
    dashed: bool = False
    color: str = ARROW
    link: Optional[str] = None
    width: float = 1.4
    label_dx: float = 0.0
    label_dy: float = 0.0


class Page:
    def __init__(self, name, pid, width=1300, height=1200):
        self.name = name
        self.pid = pid
        self.width = width
        self.height = height
        self.nodes: List[Node] = []
        self.edges: List[Edge] = []
        self.texts = []
        self.columns = []

    def text(self, x, y, w, h, value, size=11, bold=False, color=MUTED, align="left"):
        self.texts.append((x, y, w, h, value, align, size, bold, color))

    def column(self, x, y, w, h, label=""):
        self.columns.append((x, y, w, h, label))

    def add(self, kind, nid, x, y, text="", role=None, w=None, h=None,
            mod="neutral", wrapw=None, link=None, dashed=False, fill=None, stroke=None,
            lines=None):
        if w is None:
            w = {
                "process": 300, "document": 300, "decision": 300, "note": 320,
                "start": 250, "end": 250, "connector": 240, "onpage": 36, "db": 160,
            }[kind]

        pad = 12
        inner = w - 2 * pad
        if kind == "note":
            body_font, role_font = F11, F10
        elif kind == "decision":
            body_font, role_font = F12, F10
            inner = w * 0.60
        elif kind in ("start", "end"):
            body_font, role_font = F12B, F10
            inner = w - 36
        elif kind == "connector":
            body_font, role_font = F11, F10
            inner = w - 30
        elif kind == "onpage":
            body_font, role_font = F12B, F10
            inner = w - 10
        else:
            body_font, role_font = F12, F10

        if wrapw:
            inner = wrapw

        role_lines = wrap_px(role, role_font, inner) if role else []
        bold_lines = 0
        if lines is not None:
            body_lines = list(lines)
        elif kind == "document" and "|" in text:
            head, tail = text.split("|", 1)
            head_lines = wrap_px(head, F12B, inner)
            bold_lines = len(head_lines)
            body_lines = head_lines + wrap_px(tail, body_font, inner)
        else:
            body_lines = wrap_px(text, body_font, inner)

        if h is None:
            if kind == "process":
                h = 12 + (14 if role_lines else 0) + BODY_H * len(body_lines) + 12
            elif kind == "document":
                h = 14 + (14 if role_lines else 0) + BODY_H * len(body_lines) + 18
            elif kind == "decision":
                h = max(112, 40 + 22 * len(body_lines))
            elif kind == "note":
                h = 12 + 15 * len(body_lines) + 12
            elif kind in ("start", "end"):
                h = 48 + 13 * max(0, len(body_lines) - 1)
            elif kind == "connector":
                h = 16 + (14 if role_lines else 0) + 15 * len(body_lines) + 26
            elif kind == "onpage":
                h = 36
            else:
                h = 80

        if fill is None:
            if kind in ("process", "document"):
                fill = MOD[mod][1] if kind == "process" else "#FFFFFF"
            elif kind == "decision":
                fill = "#FFFFFF"
            elif kind == "start":
                fill = "#E7F4EA"
            elif kind == "end":
                fill = "#FDE9E7"
            elif kind == "connector":
                fill = "#EEF2FF"
            elif kind == "note":
                fill = "#FFFBEB"
            else:
                fill = "#F1F5F9"

        if stroke is None:
            if kind == "start":
                stroke = "#1E7A47"
            elif kind == "end":
                stroke = "#B3261E"
            elif kind == "connector":
                stroke = "#4338CA"
            elif kind == "note":
                stroke = "#B45309"
            elif kind == "decision":
                stroke = "#1F2937"
            else:
                stroke = MOD[mod][0]

        node = Node(nid, kind, x, y, w, h, text, role, fill, stroke, dashed, link,
                    body_lines, role_lines, 11 if kind in ("note", "connector") else 12,
                    bold_lines)
        self.nodes.append(node)
        return node

    def edge(self, src, dst, label="", points=None, exit=(0.5, 1.0),
             entry=(0.5, 0.0), dashed=False, color=ARROW, link=None, width=1.4,
             label_dx=0.0, label_dy=0.0):
        src = src.id if isinstance(src, Node) else src
        dst = dst.id if isinstance(dst, Node) else dst
        self.edges.append(Edge(src, dst, label, list(points or []), exit, entry,
                               dashed, color, link, width, label_dx, label_dy))

    def down(self, a, b, label="", **kw):
        if abs(a.cx - b.cx) > 0.5:
            midy = a.bottom + max(18.0, (b.y - a.bottom) / 2)
            self.edge(a, b, label, exit=(0.5, 1.0), entry=(0.5, 0.0),
                      points=[(a.cx, midy), (b.cx, midy)], **kw)
        else:
            self.edge(a, b, label, exit=(0.5, 1.0), entry=(0.5, 0.0), **kw)

    def side(self, a, b, label="", **kw):
        if b.cx > a.cx:
            gx = a.right + 26
            self.edge(a, b, label, exit=(1.0, 0.5), entry=(0.0, 0.5),
                      points=[(gx, a.cy), (gx, b.cy)], **kw)
        else:
            gx = a.x - 26
            self.edge(a, b, label, exit=(0.0, 0.5), entry=(1.0, 0.5),
                      points=[(gx, a.cy), (gx, b.cy)], **kw)

    def header(self, kicker, title, subtitle, chips=True):
        self.text(90, 30, 1100, 18, kicker, 10, True, "#6B7280")
        self.text(90, 48, 1150, 34, title, 22, True, INK)
        self.text(90, 86, 1150, 30, subtitle, 11, False, MUTED)
        y = 118
        if chips:
            x = 90
            for key in ("requisition", "inventory", "purchasing", "delivery"):
                stroke, fill = MOD[key]
                self.add("process", f"chip-{key}-{self.pid}", x, y, "", w=16, h=14,
                         fill=fill, stroke=stroke)
                self.text(x + 22, y - 2, 116, 18, MOD_LABEL[key], 10, False, MUTED)
                x += 152
        self.text(90, y + 24, 1150, 18,
                  "rounded = step      diamond = decision      document = form      "
                  "pentagon = continues on another page      dashed = exception or note",
                  9.5, False, "#6B7280")


# --------------------------------------------------------------------------
# page 1 : end-to-end cycle
# --------------------------------------------------------------------------


def page_e2e():
    p = Page("1 · End-to-end cycle", "e2e", 1300, 2280)
    p.header("3T TIRE SUPPLY  ·  SIA SYSTEM FLOWCHART",
             "1 · End-to-end cycle",
             "One replenishment cycle through the four modules. Most cycles go straight "
             "from the request to the transfer; purchasing runs only when the warehouse is short.")

    X = 420
    s1 = p.add("start", "s1", X, 200, "Shop stock reaches its reorder point", w=250)
    n2 = p.add("process", "n2", X, 300, "Raises a low-stock alert for the shop (available qty, ROP, suggested qty)",
               role="System · Inventory", mod="inventory")
    n3 = p.add("process", "n3", X, 410, "Creates the RF from the alert and submits it",
               role="Shop manager · Requisition", mod="requisition")
    rf = p.add("document", "rf", X, 520, "RF — Requisition Form|status Open", role="Document",
               mod="requisition")
    n4 = p.add("process", "n4", X, 620, "Checks available stock and reserves what it can",
               role="Warehouse manager · Inventory", mod="inventory")
    d1 = p.add("decision", "d1", X, 730, "Stock covers the whole RF?")
    n5 = p.add("process", "n5", X, 1240, "Prepares the TS from the reserved lines; assigns driver and vehicle",
               role="Warehouse manager · Delivery", mod="delivery")
    n6 = p.add("process", "n6", X, 1350, "Loads and checks the goods; manager signs and releases the TS",
               role="Warehouse staff · Delivery", mod="delivery")
    n7 = p.add("process", "n7", X, 1460, "Warehouse stock − (transfer out); TS status In transit",
               role="System · Inventory", mod="inventory")
    n8 = p.add("process", "n8", X, 1570, "Delivers the goods to the shop",
               role="Driver · Delivery", mod="external")
    n9 = p.add("process", "n9", X, 1680, "Checks the goods against the TS",
               role="Shop manager · Delivery", mod="delivery")
    d2 = p.add("decision", "d2", X, 1790, "All items match the TS?")
    n10 = p.add("process", "n10", X, 2000, "Signs the AR; shop stock + the quantity received",
                role="Shop manager · Delivery", mod="delivery")
    n11 = p.add("process", "n11", X, 2110, "RF Partially delivered, or Closed when every line is delivered",
                role="System · Requisition", mod="requisition")
    e1 = p.add("end", "e1", X, 2220, "Cycle complete — the shop sells from stock", w=280)

    p.down(s1, n2)
    p.down(n2, n3)
    p.down(n3, rf)
    p.down(rf, n4)
    p.down(n4, d1)
    p.down(d1, n5, "YES · stock available")
    p.down(n5, n6)
    p.down(n6, n7)
    p.down(n7, n8)
    p.down(n8, n9)
    p.down(n9, d2)
    p.down(d2, n10, "YES")
    p.down(n10, n11)
    p.down(n11, e1)

    p.column(870, 700, 390, 690, "PURCHASING & RECEIVING — only when the warehouse is short")
    b1 = p.add("process", "b1", 900, 740, "Restock alert for the units the warehouse is short",
               role="System · Inventory", mod="inventory", w=320)
    b2 = p.add("document", "b2", 900, 850, "REF — Replenishment Form|status Draft",
               role="Warehouse manager · Purchasing", mod="purchasing", w=320)
    b3 = p.add("process", "b3", 900, 960, "Approves the REF (cost and quantity)",
               role="Owner · Purchasing", mod="purchasing", w=320)
    b4 = p.add("process", "b4", 900, 1070, "RFQ, quotations, supplier choice, PO sent",
               role="Warehouse manager · Purchasing", mod="purchasing", w=320)
    b5 = p.add("process", "b5", 900, 1180, "Delivers the goods; RM signed, DR if short",
               role="Supplier · Delivery", mod="external", w=320)
    b6 = p.add("process", "b6", 900, 1240, "Accepted stock added and reserved for the waiting RF",
               role="System · Inventory", mod="inventory", w=320)

    p.side(d1, b1, "NO · short")
    p.down(b1, b2)
    p.down(b2, b3)
    p.down(b3, b4)
    p.down(b4, b5)
    p.down(b5, b6)
    p.edge(b6, n5, exit=(0.0, 0.5), entry=(1.0, 0.5),
           points=[(860, b6.cy), (860, n5.cy)])

    v1 = p.add("process", "v1", 60, 1845,
               "Records the variance with a reason; units return to the warehouse stock and the RF line reopens",
               role="Shop manager · Delivery", mod="delivery", w=300)
    p.edge(d2, v1, "NO", exit=(0.0, 0.5), entry=(1.0, 0.5),
           points=[(390, d2.cy), (390, v1.cy)])
    p.edge(v1, n10, exit=(0.5, 1.0), entry=(0.0, 0.5),
           points=[(v1.cx, 1962), (390, 1962), (390, n10.cy)])

    p.add("note", "note1", 60, 900,
          "Purchasing runs only when the warehouse cannot cover the RF. The reserved part can go "
          "on a TS while the balance is on order; the rest is reserved when the RM is signed.",
          w=300)
    p.add("note", "note2", 60, 2160,
          "Data: PostgreSQL — items, stock balances, stock ledger, reservations, RF / REF / RFQ / "
          "PO / TS / AR / RM / DR, audit log.", w=300)
    return p


# --------------------------------------------------------------------------
# page 2 : requisition
# --------------------------------------------------------------------------


def page_requisition():
    p = Page("2 · Requisition", "req", 1150, 1480)
    p.header("3T TIRE SUPPLY  ·  SIA SYSTEM FLOWCHART",
             "2 · Requisition — the shop turns low stock into a request",
             "Module 1. The shop manager turns a low-stock alert into a requisition form (RF) for the "
             "warehouse. The shop never sees warehouse stock or prices.")

    X = 400
    c0 = p.add("connector", "c0", X + 20, 200, "Available shop stock at or below ROP",
               role="From Inventory · page 3", link="inv", w=260)
    n1 = p.add("process", "n1", X, 310,
               "Raises a low-stock alert: one active alert per shop, with a snapshot of qty, ROP and suggested qty",
               role="System · Inventory", mod="system")
    n2 = p.add("process", "n2", X, 430, "Opens the alert and reviews each item",
               role="Shop manager", mod="requisition")
    d1 = p.add("decision", "d1", X, 540, "Dismiss the alert?")
    n3 = p.add("process", "n3", X, 730,
               "Creates the RF: pre-filled from the alert, can add items, quantities editable",
               role="Shop manager", mod="requisition")
    rf = p.add("document", "rf", X, 850, "RF — Requisition Form|status Draft · RF-2026-0001",
               role="Shop manager", mod="requisition")
    d2 = p.add("decision", "d2", X, 970, "Submit to the warehouse?")
    n4 = p.add("process", "n4", X, 1160,
               "Submits: status Open, submitted_at set; the RF joins the warehouse RF queue",
               role="Shop manager", mod="requisition")
    c1 = p.add("connector", "c1", X + 30, 1270, "RF queue: reserve stock",
               role="To Inventory · page 3", link="inv", w=240)

    p.down(c0, n1)
    p.down(n1, n2)
    p.down(n2, d1)
    p.down(d1, n3, "NO")
    p.down(n3, rf)
    p.down(rf, d2)
    p.down(d2, n4, "YES")
    p.down(n4, c1)

    dis = p.add("process", "dis", 40, 545, "Writes the reason; the alert is dismissed",
                role="Shop manager", mod="requisition", w=290)
    dend = p.add("end", "dend", 40, 665, "No RF created; stock stays low", w=250)
    p.side(d1, dis, "YES")
    p.down(dis, dend)

    can = p.add("process", "can", 40, 850,
                "Cancels the RF with a reason (Draft or Open only)", role="Shop manager",
                mod="requisition", w=290)
    cend = p.add("end", "cend", 40, 970, "RF cancelled; reservations released", w=250)
    p.edge(rf, can, "cancel", exit=(0.0, 0.5), entry=(1.0, 0.5), dashed=True,
           points=[(370, rf.cy), (370, can.cy)])
    p.down(can, cend)

    p.add("note", "note1", 760, 300,
          "One active alert per shop. A dismissed alert is not reopened; the next movement of a "
          "still-low item raises a new one.", w=330)
    draft = p.add("note", "note2", 760, 950,
                  "Saved as draft: private to the shop and not in the warehouse queue. The shop "
                  "submits it later from the RF page.", w=330)
    p.edge(d2, draft, "NO", exit=(1.0, 0.5), entry=(0.0, 0.5), dashed=True,
           points=[(730, d2.cy), (730, draft.cy)])
    p.add("note", "note3", 760, 1120,
          "Submitting the RF does not close the alert: it clears when stock recovers (Inventory) "
          "or when the shop dismisses it. RF status: Draft → Open → Partially delivered → Closed, "
          "or Cancelled while Draft or Open.", w=330)
    return p


# --------------------------------------------------------------------------
# page 3 : inventory
# --------------------------------------------------------------------------


def page_inventory():
    p = Page("3 · Inventory", "inv", 1220, 1800)
    p.header("3T TIRE SUPPLY  ·  SIA SYSTEM FLOWCHART",
             "3 · Inventory — the stock core",
             "Module 2. Every stock number is owned here: sales and issues, adjustments, the RF queue, "
             "and the movements Delivery triggers.")

    LX = 90
    RX = 660

    p.text(LX, 170, 300, 22, "A · Reorder point (ROP) setup", 13, True, INK)
    a1 = p.add("process", "a1", LX, 205,
               "Sets ROP, reorder qty (max level) and supplier lead time",
               role="Owner", mod="inventory")
    a2 = p.add("process", "a2", LX, 315, "Saved per item and location (shop, warehouse)",
               role="System", mod="system")
    p.down(a1, a2)
    adb = p.add("db", "adb", LX + 70, 425, "rop", w=160, h=80)
    p.edge(a2, adb, exit=(0.5, 1.0), entry=(0.5, 0.0), width=1.1)

    p.text(LX, 545, 300, 22, "B · Sale or issue at the shop", 13, True, INK)
    b1 = p.add("process", "b1", LX, 580, "Records the sale / issue (items, quantities, document no.)",
               role="Shop staff", mod="inventory")
    b2 = p.add("process", "b2", LX, 690,
               "Checks available = on hand − reserved; stock cannot go below zero",
               role="System", mod="system")
    b3 = p.add("process", "b3", LX, 800,
               "Deducts shop stock; writes the stock ledger and the issue document",
               role="System", mod="system")
    d1 = p.add("decision", "d1", LX, 910, "Available ≤ ROP?")
    b4 = p.add("process", "b4", LX, 1070, "Low-stock alert for the shop", mod="requisition", w=150)
    bend = p.add("end", "bend", LX + 160, 1070, "No alert", w=140)
    p.down(b1, b2)
    p.down(b2, b3)
    p.down(b3, d1)
    p.down(d1, b4, "YES")
    p.side(d1, bend, "NO")
    c_req = p.add("connector", "creq", 65, 1185, "To Requisition · page 2",
                  role="Low-stock alert", link="req", w=200)
    p.down(b4, c_req)

    p.text(LX, 1295, 300, 22, "C · Stock adjustment", 13, True, INK)
    c1 = p.add("process", "c1", LX, 1330, "Staff or manager records an adjustment (qty and reason)",
               role="Shop or warehouse staff", mod="inventory")
    c2 = p.add("process", "c2", LX, 1440, "Manager of the same location reviews it",
               role="Manager", mod="inventory")
    d2 = p.add("decision", "d2", LX, 1550, "Approved?")
    c3 = p.add("process", "c3", LX, 1715, "Stock updated; alerts recalculated; owner notified",
               mod="inventory", w=150)
    c4 = p.add("process", "c4", LX + 160, 1715, "Returned with the reason; no change",
               mod="system", w=140)
    p.down(c1, c2)
    p.down(c2, d2)
    p.down(d2, c3, "YES")
    p.side(d2, c4, "NO")

    p.text(RX, 170, 320, 22, "D · RF queue and reservation", 13, True, INK)
    d0 = p.add("connector", "d0", RX + 25, 205, "RF status Open", role="From Requisition · page 2",
               link="req", w=250)
    d1b = p.add("process", "d1b", RX, 315,
                "Checks available warehouse stock (on hand − reserved)",
                role="Warehouse manager", mod="inventory")
    d2b = p.add("process", "d2b", RX, 425, "Reserves the quantity: full, or only what is available",
                role="Warehouse manager", mod="inventory")
    d3 = p.add("decision", "d3", RX, 535, "Shortage on the RF?")
    d4 = p.add("process", "d4", RX, 700, "RF stays open; restock alert lists the units owed",
               mod="purchasing", w=150)
    d5 = p.add("process", "d5", RX + 160, 700, "Stock reserved; ready for a TS",
               mod="inventory", w=140)
    p.down(d0, d1b)
    p.down(d1b, d2b)
    p.down(d2b, d3)
    p.down(d3, d4, "YES")
    p.side(d3, d5, "NO")
    c_pur = p.add("connector", "cpur", RX + 35, 820, "To Purchasing · page 4",
                  role="Restock alert", link="pur", w=220)
    p.down(d4, c_pur)

    p.text(RX, 935, 330, 22, "E · Stock out to the shop (Delivery events)", 13, True, INK)
    e1 = p.add("process", "e1", RX, 970, "TS released: reservation consumed; warehouse stock − (transfer out)",
               role="System", mod="system")
    e2 = p.add("process", "e2", RX, 1090,
               "AR signed: shop stock + accepted qty; RF qty_delivered raised",
               role="System", mod="system")
    e3 = p.add("decision", "e3", RX, 1200, "Variance on the AR?")
    e4 = p.add("process", "e4", RX, 1365,
               "Rejected or short units return to warehouse stock; the RF line reopens",
               mod="delivery", w=150)
    e5 = p.add("process", "e5", RX + 160, 1365, "RF Partially delivered / Closed",
               mod="requisition", w=140)
    p.down(e1, e2)
    p.down(e2, e3)
    p.down(e3, e4, "YES")
    p.side(e3, e5, "NO")

    p.add("note", "note1", RX, 1510,
          "Supplier receipt (page 5): the accepted quantity is added to the warehouse stock and "
          "reserved for a waiting RF; the restock alert is recalculated.", w=340)
    p.text(LX, 1845, 1060, 20,
           "Rules: stock never goes below zero · reserved stock cannot be sold or adjusted away · "
           "available = on hand − reserved.", 10, False, "#6B7280")
    p.text(LX, 1868, 1060, 20,
           "Every movement writes a stock ledger row and an audit row, and recalculates the "
           "low-stock / restock alerts.", 10, False, "#6B7280")
    return p


# --------------------------------------------------------------------------
# page 4 : purchasing
# --------------------------------------------------------------------------


def page_purchasing():
    p = Page("4 · Purchasing", "pur", 1300, 2380)
    p.header("3T TIRE SUPPLY  ·  SIA SYSTEM FLOWCHART",
             "4 · Purchasing — from a restock alert to a sent purchase order",
             "Module 3. The warehouse manager raises a replenishment form (REF); the owner approves it, "
             "the market decides the price, and the warehouse manager sends the purchase order (PO).")

    X = 470
    c0 = p.add("connector", "c0", X + 20, 200, "Restock alert for the warehouse",
               role="From Inventory · page 3", link="inv", w=260)
    n1 = p.add("process", "n1", X, 310, "Opens the restock alert (one per warehouse; can list many items)",
               role="Warehouse manager", mod="purchasing")
    n2 = p.add("process", "n2", X, 420, "Creates the REF from the alert (pre-filled; can add items)",
               role="Warehouse manager", mod="purchasing")
    rf = p.add("document", "rf", X, 530, "REF — Replenishment Form|status Draft",
               role="Warehouse manager", mod="purchasing")
    d1 = p.add("decision", "d1", X, 640, "Submit the REF?")
    n3 = p.add("process", "n3", X, 830,
               "Submits → Waiting for approval; owner notified; items leave the restock alert",
               role="Warehouse manager", mod="purchasing")
    d2 = p.add("decision", "d2", X, 940, "Owner approves the REF?")
    n4 = p.add("process", "n4", X, 1130, "Ready for RFQ; the owner's approval is recorded",
               role="System", mod="system")
    d3 = p.add("decision", "d3", X, 1240, "Valid agreed price from a regular supplier?")
    n5 = p.add("process", "n5", X, 1400,
               "Creates and signs the RFQ; a copy is addressed to each supplier",
               role="Warehouse manager", mod="purchasing")
    rfq = p.add("document", "rfq", X, 1510, "RFQ — one copy per supplier",
                role="Warehouse manager", mod="purchasing")
    n6 = p.add("process", "n6", X, 1620,
               "Suppliers reply; records each quotation (or a decline / not offered)",
               role="Warehouse manager", mod="purchasing")
    n7 = p.add("process", "n7", X, 1730,
               "Compares offers: supplier names masked A, B, C; lowest only when every item is covered",
               role="Owner", mod="purchasing")
    n8 = p.add("process", "n8", X, 1840,
               "Chooses the supplier per item; the system derives the order quantity",
               role="Owner", mod="purchasing")
    n9 = p.add("process", "n9", X, 1950, "Creates a draft PO per supplier",
               role="System", mod="system")
    po = p.add("document", "po", X, 2060, "PO — status Draft", role="System", mod="purchasing")
    n10 = p.add("process", "n10", X, 2170, "Checks terms, signs and sends the PO",
                role="Warehouse manager", mod="purchasing")
    c1 = p.add("connector", "c1", X + 30, 2280, "Goods arrive against the PO",
               role="To Delivery · page 5", link="del", w=240)

    p.down(c0, n1)
    p.down(n1, n2)
    p.down(n2, rf)
    p.down(rf, d1)
    p.down(d1, n3, "YES")
    p.down(n3, d2)
    p.down(d2, n4, "YES")
    p.down(n4, d3)
    p.down(d3, n5, "NO")
    p.down(n5, rfq)
    p.down(rfq, n6)
    p.down(n6, n7)
    p.down(n7, n8)
    p.down(n8, n9)
    p.down(n9, po)
    p.down(po, n10)
    p.down(n10, c1)

    p.edge(d3, n8, "YES", exit=(1.0, 0.5), entry=(1.0, 0.5),
           points=[(d3.right + 40, d3.cy), (d3.right + 40, n8.cy)])

    rej = p.add("process", "rej", 40, 930, "Rejects the REF (remarks optional)",
                role="Owner", mod="purchasing", w=280)
    rend = p.add("end", "rend", 40, 1040, "REF cancelled; nothing is ordered", w=250)
    p.side(d2, rej, "NO")
    p.down(rej, rend)

    draft = p.add("note", "note1", 40, 640,
                  "NO: saved as draft. Nothing is ordered and the alert keeps the items until the "
                  "REF is submitted.", w=300)
    p.edge(d1, draft, "NO", exit=(0.0, 0.5), entry=(1.0, 0.5), dashed=True,
           points=[(d1.x - 34, d1.cy), (d1.x - 34, draft.cy)])
    p.add("note", "note2", 40, 1300,
          "A regular supplier's valid agreed price counts as an offer. The owner still chooses; "
          "the RFQ is skipped.", w=300)
    p.add("note", "note3", 40, 1600,
          "The owner decides twice: first the REF itself (cost and quantity), later the supplier "
          "and price. Until the REF is approved there is no RFQ and no quotation.", w=300)
    p.add("note", "note4", 40, 2000,
          "Cancel: the REF while Draft, Waiting for approval, Ready for RFQ or RFQ sent (a reason is "
          "required, and no PO may exist yet). The owner can cancel a PO while Draft or Sent. "
          "Receiving (page 5) marks the PO Partially received / Received and closes the REF.", w=300)
    return p


# --------------------------------------------------------------------------
# page 5 : delivery
# --------------------------------------------------------------------------


def page_delivery():
    p = Page("5 · Delivery", "del", 1320, 1620)
    p.header("3T TIRE SUPPLY  ·  SIA SYSTEM FLOWCHART",
             "5 · Delivery — receiving from a supplier, and the transfer to the shop",
             "Module 4. Two flows meet here: goods in from a supplier (RM / DR) and reserved stock out "
             "to the shop (TS / AR). Stock changes are made by Inventory.")

    LX = 90
    c0 = p.add("connector", "c0", LX + 30, 200, "PO status Sent", role="From Purchasing · page 4",
               link="pur", w=240)
    l1 = p.add("process", "l1", LX, 310, "Supplier delivers the goods with a delivery receipt",
               role="Supplier", mod="external")
    l2 = p.add("process", "l2", LX, 420,
               "Warehouse staff check items, quantities and condition against the PO",
               role="Warehouse staff", mod="delivery")
    l3 = p.add("process", "l3", LX, 530,
               "Records delivered / accepted / rejected (rejected needs a reason)",
               role="Warehouse staff", mod="delivery")
    d1 = p.add("decision", "d1", LX, 640, "Short or rejected?")
    l4 = p.add("process", "l4", 440, 640, "DR — Discrepancy Report", role="Warehouse manager",
               mod="delivery", w=220)
    l5 = p.add("process", "l5", 440, 750, "Supplier follows up; a later RM replaces the units",
               role="Warehouse manager", mod="delivery", w=220)
    l6 = p.add("process", "l6", LX, 880, "Accepted qty added to warehouse stock (supplier receipt)",
               role="System", mod="system")
    rm = p.add("document", "rm", LX, 990, "RM — Receiving Memo, signed by the warehouse manager",
               role="Warehouse manager", mod="delivery")
    l7 = p.add("process", "l7", LX, 1100, "PO: partially received / received; REF: receiving / closed",
               role="System", mod="system")
    l8 = p.add("end", "l8", LX, 1210, "Goods in the warehouse; DR resolves when replaced", w=290)

    p.down(c0, l1)
    p.down(l1, l2)
    p.down(l2, l3)
    p.down(l3, d1)
    p.down(d1, l6, "NO")
    p.side(d1, l4, "YES", label_dy=-16)
    p.down(l4, l5)
    p.edge(l5, l6, exit=(0.5, 1.0), entry=(1.0, 0.5),
           points=[(l4.cx, l6.cy)])
    p.down(l6, rm)
    p.down(rm, l7)
    p.down(l7, l8)

    RX = 700
    c1 = p.add("connector", "c1", RX + 30, 200, "RF stock reserved", role="From Inventory · page 3",
               link="inv", w=240)
    r1 = p.add("process", "r1", RX, 310, "Prepares the TS from the reserved RF lines",
               role="Warehouse manager", mod="delivery")
    r2 = p.add("process", "r2", RX, 420, "Assigns the driver and vehicle",
               role="Warehouse manager", mod="delivery")
    r3 = p.add("process", "r3", RX, 530, "Staff load and check the goods (TS loaded)",
               role="Warehouse staff", mod="delivery")
    r4 = p.add("process", "r4", RX, 640,
               "Signs and releases: reservation consumed, warehouse stock −",
               role="Warehouse manager", mod="delivery")
    r5 = p.add("process", "r5", RX, 750, "Driver delivers (TS in transit)",
               role="Driver", mod="external")
    r6 = p.add("process", "r6", RX, 860, "Shop manager checks the goods against the TS",
               role="Shop manager", mod="delivery")
    d2 = p.add("decision", "d2", RX, 970, "All items match?")
    r7 = p.add("process", "r7", RX, 1140, "Signs the AR (received qty)",
               role="Shop manager", mod="delivery")
    r8 = p.add("process", "r8", 1060, 1140,
               "Variance with a reason; units return to warehouse stock; RF line reopens",
               role="Shop manager", mod="delivery", w=230)
    r9 = p.add("process", "r9", RX, 1250,
               "Shop stock + received; RF Partially delivered / Closed",
               role="System", mod="system")
    r10 = p.add("end", "r10", RX, 1360, "Goods at the shop", w=250)

    p.down(c1, r1)
    p.down(r1, r2)
    p.down(r2, r3)
    p.down(r3, r4)
    p.down(r4, r5)
    p.down(r5, r6)
    p.down(r6, d2)
    p.down(d2, r7, "YES")
    p.edge(d2, r8, "NO", exit=(1.0, 0.5), entry=(0.0, 0.5),
           points=[(d2.right + 38, d2.cy), (d2.right + 38, r8.cy)])
    p.edge(r8, r7, exit=(0.0, 0.5), entry=(1.0, 0.5),
           points=[(1030, r8.cy), (1030, r7.cy)])
    p.down(r7, r9)
    p.down(r9, r10)

    p.add("note", "note1", LX, 1350,
          "DR status: Open → Follow up → Resolved. Accepted + rejected = delivered. Only accepted "
          "stock is added to the warehouse.", w=300)
    p.add("note", "note2", RX, 1470,
          "TS status: Draft → Assigned → Loaded → In transit → Delivered. A TS can be cancelled "
          "while Draft, Assigned or Loaded; the reservation stays for the RF.", w=300)
    p.text(90, 1575, 1200, 30,
           "A shop variance is settled only by a later transfer that fills the RF line, or by an "
           "approved stock adjustment linked to the AR.", 10, False, "#6B7280")
    return p


# --------------------------------------------------------------------------
# validation
# --------------------------------------------------------------------------


def validate(pages):
    problems = []
    for p in pages:
        by_id = {n.id: n for n in p.nodes}
        if len(by_id) != len(p.nodes):
            problems.append(f"{p.pid}: duplicate node ids")
        for e in p.edges:
            for end in (e.src, e.dst):
                if end not in by_id:
                    problems.append(f"{p.pid}: edge {e.src}->{e.dst} unknown {end}")
        solids = [n for n in p.nodes if n.kind not in ("note", "db")]
        for n in p.nodes:
            if n.x < 20 or n.y < 20 or n.right > p.width - 20 or n.bottom > p.height - 15:
                problems.append(
                    f"{p.pid}: {n.id} outside page ({n.x:.0f},{n.y:.0f},{n.right:.0f},{n.bottom:.0f})")
        for i, a in enumerate(solids):
            for b in solids[i + 1:]:
                ox = min(a.right, b.right) - max(a.x, b.x)
                oy = min(a.bottom, b.bottom) - max(a.y, b.y)
                if ox > 3 and oy > 3:
                    problems.append(f"{p.pid}: overlap {a.id} / {b.id} ({ox:.0f}x{oy:.0f})")
        for e in p.edges:
            src, dst = by_id[e.src], by_id[e.dst]
            pts = [(src.x + e.exit[0] * src.w, src.y + e.exit[1] * src.h)]
            pts += e.points
            pts.append((dst.x + e.entry[0] * dst.w, dst.y + e.entry[1] * dst.h))
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                for n in solids:
                    if n is src or n is dst:
                        continue
                    steps = max(2, int(max(abs(x1 - x0), abs(y1 - y0)) / 6))
                    hits = 0
                    for s in range(steps + 1):
                        t = s / steps
                        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                        if n.x + 2 < x < n.right - 2 and n.y + 2 < y < n.bottom - 2:
                            hits += 1
                    if hits > 1:
                        problems.append(f"{p.pid}: edge {e.src}->{e.dst} crosses {n.id}")
                        break
    return problems


# --------------------------------------------------------------------------
# drawio writer
# --------------------------------------------------------------------------


def node_style(n):
    common = (f"whiteSpace=wrap;html=1;fillColor={n.fill};strokeColor={n.stroke};"
              f"strokeWidth=1.4;fontColor={INK};fontSize={n.font};")
    if n.dashed:
        common += "dashed=1;"
    if n.kind == "process":
        return "rounded=1;arcSize=8;absoluteArcSize=0;" + common
    if n.kind == "document":
        return "shape=document;boundedLbl=1;size=0.14;" + common
    if n.kind == "decision":
        return "rhombus;fontSize=12;" + common
    if n.kind == "start":
        return "rounded=1;arcSize=50;fontStyle=1;" + common
    if n.kind == "end":
        return "rounded=1;arcSize=50;" + common
    if n.kind == "connector":
        return "shape=offPageConnector;size=0.16;" + common
    if n.kind == "onpage":
        return "ellipse;aspect=fixed;fontStyle=1;" + common
    if n.kind == "note":
        return ("shape=note;size=13;align=left;verticalAlign=middle;spacing=10;dashed=1;"
                + common)
    if n.kind == "db":
        return "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=8;fontSize=11;" + common
    return common


def label_html(n):
    parts = []
    if n.role_lines:
        for line in n.role_lines:
            parts.append(
                f'<div style="font-size:10px;color:#6B7280;line-height:13px">{esc(line)}</div>')
    for i, line in enumerate(n.body_lines):
        bold = i < n.bold_lines or n.kind in ("start", "end") or (n.kind == "db" and i == 0)
        weight = "font-weight:600;" if bold else ""
        parts.append(
            f'<div style="font-size:{n.font}px;line-height:16px;{weight}">{esc(line)}</div>')
    return "".join(parts)


def emit(pages):
    out = ['<mxfile host="app.diagrams.net" type="device">']
    for p in pages:
        out.append(f'  <diagram name="{esc(p.name)}" id="{p.pid}">')
        out.append(
            f'    <mxGraphModel dx="2400" dy="1600" grid="1" gridSize="10" guides="1" '
            f'tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
            f'pageWidth="{p.width}" pageHeight="{p.height}" math="0" shadow="0" background="#FFFFFF">')
        out.append("      <root>")
        out.append('        <mxCell id="0"/>')
        out.append('        <mxCell id="1" parent="0"/>')

        for (x, y, w, h, label) in p.columns:
            style = ("rounded=1;arcSize=2;fillColor=#F8FAFC;strokeColor=#CBD5E1;dashed=1;"
                     "html=1;verticalAlign=top;align=left;spacing=10;fontSize=10;fontStyle=1;"
                     "fontColor=#64748B;")
            out.append(
                f'        <mxCell id="{p.pid}-col-{int(x)}-{int(y)}" value="{esc(label)}" '
                f'style="{style}" vertex="1" parent="1">'
                f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

        for n in p.nodes:
            link = f' link="data:page/id,{n.link}"' if n.link else ""
            out.append(
                f'        <mxCell id="{p.pid}-{n.id}" value="{esc(label_html(n))}" '
                f'style="{node_style(n)}" vertex="1" parent="1"{link}>'
                f'<mxGeometry x="{n.x}" y="{n.y}" width="{n.w}" height="{n.h}" as="geometry"/></mxCell>')

        for i, e in enumerate(p.edges):
            style = ("edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;"
                     f"endSize=11;strokeWidth={e.width};strokeColor={e.color};fontSize=10;"
                     "fontColor=#374151;labelBackgroundColor=#FFFFFF;"
                     f"exitX={e.exit[0]};exitY={e.exit[1]};exitDx=0;exitDy=0;"
                     f"entryX={e.entry[0]};entryY={e.entry[1]};entryDx=0;entryDy=0;")
            if e.dashed:
                style += "dashed=1;"
            link = f' link="data:page/id,{e.link}"' if e.link else ""
            points = ""
            if e.points:
                pts = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in e.points)
                points = f'<Array as="points">{pts}</Array>'
            if e.label_dx or e.label_dy:
                points += f'<mxPoint as="offset" x="{e.label_dx}" y="{e.label_dy}"/>'
            out.append(
                f'        <mxCell id="{p.pid}-eg{i}" value="{esc(e.label)}" style="{style}" '
                f'edge="1" parent="1" source="{p.pid}-{e.src}" target="{p.pid}-{e.dst}"{link}>'
                f'<mxGeometry relative="1" as="geometry">{points}</mxGeometry></mxCell>')

        for (x, y, w, h, value, align, size, bold, color) in p.texts:
            style = (f"text;html=1;align={align};verticalAlign=middle;fontSize={size};"
                     f"fontColor={color};" + ("fontStyle=1;" if bold else ""))
            out.append(
                f'        <mxCell id="{p.pid}-t{len(out)}" value="{esc(value)}" style="{style}" '
                f'vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" '
                f'as="geometry"/></mxCell>')
        out.append("      </root>")
        out.append("    </mxGraphModel>")
        out.append("  </diagram>")
    out.append("</mxfile>")
    return "\n".join(out)


# --------------------------------------------------------------------------
# PNG preview (same geometry as the .drawio)
# --------------------------------------------------------------------------


def dash_line(draw, pts, color, width=1, dash=7, gap=5):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        length = math.hypot(x1 - x0, y1 - y0)
        if not length:
            continue
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        pos = 0.0
        while pos < length:
            end = min(pos + dash, length)
            draw.line([(x0 + ux * pos, y0 + uy * pos), (x0 + ux * end, y0 + uy * end)],
                      fill=color, width=width)
            pos = end + gap


def arrow_head(draw, p0, p1, color, size=9):
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    left = (p1[0] - size * math.cos(ang - 0.42), p1[1] - size * math.sin(ang - 0.42))
    right = (p1[0] - size * math.cos(ang + 0.42), p1[1] - size * math.sin(ang + 0.42))
    draw.polygon([p1, left, right], fill=color)


def render_page(p, path, scale=1.6):
    W, H = int(p.width * scale), int(p.height * scale)
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    def S(v):
        return v * scale

    for (x, y, w, h, label) in p.columns:
        d.rounded_rectangle([S(x), S(y), S(x + w), S(y + h)], radius=S(8),
                            fill="#F8FAFC", outline="#CBD5E1", width=1)
        d.text((S(x + 12), S(y + 10)), label, font=F10B, fill="#64748B")

    by_id = {n.id: n for n in p.nodes}

    def anchor(n, frac):
        return (n.x + frac[0] * n.w, n.y + frac[1] * n.h)

    for e in p.edges:
        src, dst = by_id[e.src], by_id[e.dst]
        pts = [anchor(src, e.exit)] + e.points + [anchor(dst, e.entry)]
        pts = [(S(x), S(y)) for x, y in pts]
        if e.dashed:
            dash_line(d, pts, e.color, 2)
        else:
            d.line(pts, fill=e.color, width=max(1, int(1.4 * scale)), joint="curve")
        arrow_head(d, pts[-2], pts[-1], e.color, 11 * scale)

        if e.label:
            total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
            acc, mid = 0, pts[0]
            for a, b in zip(pts, pts[1:]):
                seg = math.dist(a, b)
                if acc + seg >= total / 2:
                    t = (total / 2 - acc) / seg if seg else 0
                    mid = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                    break
                acc += seg
            mid = (mid[0] + e.label_dx * scale, mid[1] + e.label_dy * scale)
            tw = measure(e.label, F10)
            bx0, by0 = mid[0] - tw / 2 - 4, mid[1] - 10 * scale
            d.rectangle([bx0, by0, bx0 + tw + 8, by0 + 16 * scale], fill="white")
            d.text((bx0 + 4, by0 + 2), e.label, font=F10, fill="#374151")

    for n in p.nodes:
        box = [S(n.x), S(n.y), S(n.right), S(n.bottom)]
        if n.kind == "process":
            d.rounded_rectangle(box, radius=S(8), fill=n.fill, outline=n.stroke,
                                width=max(1, int(1.4 * scale)))
        elif n.kind in ("start", "end"):
            d.rounded_rectangle(box, radius=S(n.h / 2), fill=n.fill, outline=n.stroke,
                                width=max(1, int(1.4 * scale)))
        elif n.kind == "decision":
            cx, cy = S(n.cx), S(n.cy)
            d.polygon([(cx, S(n.y)), (S(n.right), cy), (cx, S(n.bottom)), (S(n.x), cy)],
                      fill=n.fill, outline=n.stroke, width=max(1, int(1.6 * scale)))
        elif n.kind == "document":
            x0, y0, x1, y1 = box
            wave = S(7)
            pts = [(x0, y0), (x1, y0)]
            steps = 24
            for i in range(steps + 1):
                xx = x1 - (x1 - x0) * i / steps
                yy = y1 - (wave * 0.5 + wave * 0.5 * math.sin(i / steps * math.pi * 2))
                pts.append((xx, yy))
            d.polygon(pts, fill=n.fill, outline=n.stroke, width=max(1, int(1.4 * scale)))
        elif n.kind == "connector":
            x0, y0, x1, y1 = box
            d.polygon([(x0, y0), (x1, y0), (x1, y1 - S(n.h * 0.16)),
                       ((x0 + x1) / 2, y1), (x0, y1 - S(n.h * 0.16))],
                      fill=n.fill, outline=n.stroke, width=max(1, int(1.4 * scale)))
        elif n.kind == "onpage":
            d.ellipse(box, fill=n.fill, outline=n.stroke, width=max(1, int(1.6 * scale)))
        elif n.kind == "note":
            x0, y0, x1, y1 = box
            fold = S(13)
            d.polygon([(x0, y0), (x1 - fold, y0), (x1, y0 + fold), (x1, y1), (x0, y1)],
                      fill=n.fill, outline=n.stroke, width=max(1, int(1.1 * scale)))
            d.line([(x1 - fold, y0), (x1 - fold, y0 + fold), (x1, y0 + fold)],
                   fill=n.stroke, width=max(1, int(1.1 * scale)))
        elif n.kind == "db":
            x0, y0, x1, y1 = box
            ry = S(9)
            d.rectangle([x0, y0 + ry, x1, y1 - ry], fill=n.fill, outline=n.stroke,
                        width=max(1, int(1.4 * scale)))
            d.ellipse([x0, y0, x1, y0 + 2 * ry], fill=n.fill, outline=n.stroke,
                      width=max(1, int(1.4 * scale)))
            d.arc([x0, y1 - 2 * ry, x1, y1], 0, 180, fill=n.stroke,
                  width=max(1, int(1.4 * scale)))
            d.line([(x0, y0 + ry), (x0, y1 - ry)], fill=n.stroke, width=max(1, int(1.4 * scale)))
            d.line([(x1, y0 + ry), (x1, y1 - ry)], fill=n.stroke, width=max(1, int(1.4 * scale)))

        lines = [(l, F10, "#6B7280", False) for l in n.role_lines] + \
                [(l, (F12B if (i < n.bold_lines or n.kind in ("start", "end")
                               or (n.kind == "db" and i == 0)) else F12),
                  INK, (i < n.bold_lines or n.kind in ("start", "end")
                        or (n.kind == "db" and i == 0)))
                 for i, l in enumerate(n.body_lines)]
        heights = [15 if fnt is F10 else 16 for (_l, fnt, _c, _b) in lines]
        total = sum(heights) * scale
        top = S(n.cy) - total / 2
        for (line, fnt, color, _bold), hgt in zip(lines, heights):
            fnt2 = _font(10 if fnt is F10 else 12, fnt is F12B)
            tw = fnt2.getlength(line)
            if n.kind == "note":
                d.text((S(n.x + 10), top + hgt * scale / 2), line, font=fnt2,
                       fill=color, anchor="lm")
            else:
                d.text((S(n.cx) - tw / 2, top + hgt * scale / 2), line, font=fnt2,
                       fill=color, anchor="lm")
            top += hgt * scale

    for (x, y, w, h, value, align, size, bold, color) in p.texts:
        fnt = _font(int(round(size * scale)), bold)
        d.text((S(x), S(y)), value, font=fnt, fill=color)

    img.save(path, "PNG")
    return path


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def main():
    pages = [page_e2e(), page_requisition(), page_inventory(), page_purchasing(), page_delivery()]
    for p in pages:
        bottoms = [n.bottom for n in p.nodes]
        bottoms += [y + h for (_x, y, _w, h, *_rest) in p.texts]
        bottoms += [y + h for (_x, y, _w, h, _l) in p.columns]
        p.height = int(max(600, max(bottoms, default=0) + 50))

    problems = validate(pages)
    os.makedirs(os.path.dirname(OUT_DRAWIO), exist_ok=True)
    os.makedirs(OUT_PREVIEW, exist_ok=True)

    xml = emit(pages)
    with open(OUT_DRAWIO, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(xml)

    slugs = {1: "end-to-end", 2: "requisition", 3: "inventory", 4: "purchasing", 5: "delivery"}
    for i, p in enumerate(pages, start=1):
        path = os.path.join(OUT_PREVIEW, f"page-{i}-{slugs[i]}.png")
        render_page(p, path)
        print(f"page {i}: {p.name}  {p.width}x{p.height}  -> {path}")

    for prob in problems:
        print("CHECK:", prob)
    if not problems:
        print("CHECK: no overlaps, out-of-page shapes or edge/node crossings")
    print("wrote", OUT_DRAWIO, f"({len(xml) // 1024} KB)")


if __name__ == "__main__":
    main()
