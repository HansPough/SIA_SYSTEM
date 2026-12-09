"""Build docs/flows/sia_flowcharts.drawio from the module docs.

One page per module (Requisition, Inventory, Purchasing, Delivery), Letter
landscape at 100 px/in, content inside a 0.5 inch margin. Re-run after a
workflow change:  python scripts/make_flowcharts.py
"""
import html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "flows" / "sia_flowcharts.drawio"

PAGE_W, PAGE_H = 1100, 850
MARGIN = 50
TITLE_Y = 50
NOTE_Y = 770

# ---------------------------------------------------------------- pages ----
# node: (type, x, y, w, h, role, title, status)
# edge: (from, to, label)   -- ports are chosen from the relative positions

PAGES = [
    {
        "num": "1", "title": "Requisition", "fill": "fff2cc", "stroke": "d6b656",
        "legend": "Step \u00b7 Decision \u00b7 Start / end \u00b7 grey text = who does it",
        "note": "RF queue and reservations are Inventory (page 2); the transfer is Delivery (page 4). A cancel releases reservations. "
                "The alert stays until stock recovers or it is dismissed \u2014 creating the RF does not close it.",
        "nodes": [
            ("step", 90, 84, 210, 64, "Inventory (automatic)", "Low-stock alert", "active"),
            ("step", 90, 188, 210, 64, "Shop manager", "Create RF from alert", "draft"),
            ("step", 90, 292, 210, 64, "Shop manager", "Sign & submit RF", "open"),
            ("decision", 90, 396, 210, 86, "Warehouse manager (RF queue)", "Enough stock?", ""),
            ("step", 360, 408, 230, 64, "Warehouse manager", "Reserve stock", "reservation"),
            ("step", 360, 512, 230, 64, "Warehouse manager", "Prepare transfer slip", "see page 4"),
            ("pill", 360, 608, 230, 52, "", "RF: partially delivered \u2192 closed", "as deliveries arrive"),
            ("step", 90, 520, 210, 72, "Warehouse manager", "Reserve what is available", "shortage"),
            ("step", 90, 632, 210, 64, "Purchasing (page 3)", "Restock alert", "active"),
            ("step", 690, 84, 240, 64, "Shop manager", "Dismiss alert (reason)", "dismissed"),
            ("step", 690, 292, 240, 64, "Shop manager", "Cancel RF (reason)", "cancelled"),
        ],
        "edges": [
            ("n0", "n1", ""), ("n1", "n2", ""), ("n2", "n3", ""),
            ("n3", "n4", "Yes"), ("n3", "n7", "No"),
            ("n4", "n5", ""), ("n5", "n6", ""), ("n7", "n8", ""),
            ("n0", "n9", "dismiss"), ("n2", "n10", "cancel"),
        ],
    },
    {
        "num": "2", "title": "Inventory", "fill": "d5e8d4", "stroke": "82b366",
        "legend": "Rows: adjustments \u00b7 sales / voids \u00b7 ROP alerts \u00b7 RF queue",
        "note": "Every movement writes a ledger row. A manager's own adjustment is approved at once; a staff one needs review. "
                "Alerts clear automatically when stock recovers; dismissal needs a reason. The shop alert is not closed by creating the RF; "
                "restock items drop off when the REF is submitted.",
        "nodes": [
            ("step", 60, 88, 175, 58, "Staff / manager", "Stock count or adjustment", "new"),
            ("step", 250, 88, 175, 58, "Staff", "Adjustment raised", "pending"),
            ("decision", 440, 78, 180, 82, "Manager / owner", "Approve?", ""),
            ("step", 650, 88, 180, 58, "Manager / owner", "Approved: stock updated", "approved"),
            ("step", 650, 180, 180, 58, "", "Rejected", "rejected"),

            ("step", 60, 276, 175, 58, "Shop staff / manager", "Sale (issue)", "posted"),
            ("step", 250, 276, 175, 58, "", "Void requested", "void_requested"),
            ("decision", 440, 266, 180, 82, "Shop manager / owner", "Approve void?", ""),
            ("step", 650, 276, 180, 58, "Manager / owner", "Voided: stock restored", "voided"),
            ("step", 650, 368, 180, 58, "", "Stays posted", "posted"),

            ("step", 60, 464, 175, 58, "Owner", "ROP / max levels set", ""),
            ("step", 250, 464, 175, 58, "Inventory (automatic)", "Available \u2264 ROP", "below_rop"),
            ("step", 440, 464, 175, 58, "", "Alert raised", "low stock / restock"),
            ("decision", 650, 454, 180, 82, "Automatic", "Recovered?", ""),
            ("step", 840, 464, 170, 58, "", "Completed", "completed"),
            ("step", 840, 556, 170, 58, "Shop mgr / wh mgr", "Dismissed (reason)", "reason required"),

            ("step", 60, 652, 175, 58, "Shop manager", "Open RF (page 1)", "open"),
            ("step", 250, 652, 175, 58, "Warehouse manager", "Reserve stock", "reservation"),
            ("step", 440, 652, 175, 58, "Warehouse manager", "Prepare TS (page 4)", "draft"),
            ("step", 650, 652, 175, 58, "Warehouse staff", "Load, driver signs", "loaded"),
            ("step", 840, 652, 170, 58, "Warehouse manager", "Release: stock out", "in_transit"),
        ],
        "edges": [
            ("n0", "n1", ""), ("n1", "n2", ""), ("n2", "n3", "Yes"), ("n2", "n4", "No"),
            ("n5", "n6", ""), ("n6", "n7", ""), ("n7", "n8", "Yes"), ("n7", "n9", "No"),
            ("n10", "n11", ""), ("n11", "n12", ""), ("n12", "n13", ""),
            ("n13", "n14", "Yes"), ("n13", "n15", "No"),
            ("n16", "n17", ""), ("n17", "n18", ""), ("n18", "n19", ""), ("n19", "n20", ""),
        ],
    },
    {
        "num": "3", "title": "Purchasing", "fill": "e1d5e7", "stroke": "9673a6",
        "legend": "A regular supplier's agreed price can skip the RFQ",
        "note": "The owner sees suppliers as A, B, C. Restock items drop off the alert when the REF is submitted. "
                "A decline counts as a reply; a later quotation replaces it. Sends are recorded in the system; email happens outside it.",
        "nodes": [
            ("step", 120, 78, 320, 54, "Warehouse (automatic)", "Restock alert", "shortage / below ROP"),
            ("step", 120, 154, 320, 54, "Warehouse manager", "Create REF", "draft"),
            ("step", 120, 230, 320, 54, "Warehouse manager", "Sign & submit REF", "pending_owner"),
            ("decision", 120, 306, 320, 84, "Owner", "Approve the REF?", ""),
            ("step", 120, 412, 320, 54, "Warehouse manager", "Create & send RFQ", "submitted / rfq_sent"),
            ("step", 120, 488, 320, 54, "Warehouse manager", "Record replies", "quotation / declined"),
            ("step", 120, 564, 320, 54, "Owner (names masked)", "Choose supplier", "one draft PO per supplier"),
            ("step", 120, 640, 320, 54, "Warehouse manager", "Sign & send PO", "sent"),
            ("pill", 120, 720, 320, 48, "Delivery (page 4)", "Receive goods \u2192 PO received / REF closed", ""),
            ("step", 520, 316, 240, 64, "Owner", "REF cancelled", "cancelled"),
            ("note", 520, 488, 260, 64, "", "Regular supplier: an agreed price can skip the RFQ", ""),
            ("note", 520, 574, 260, 64, "", "Decline counts as a reply; a later quotation replaces it", ""),
        ],
        "edges": [
            ("n0", "n1", ""), ("n1", "n2", ""), ("n2", "n3", ""),
            ("n3", "n4", "Yes"), ("n3", "n9", "No"),
            ("n4", "n5", ""), ("n5", "n6", ""), ("n6", "n7", ""), ("n7", "n8", ""),
        ],
    },
    {
        "num": "4", "title": "Delivery", "fill": "ffe6cc", "stroke": "d79b00",
        "legend": "Top: warehouse \u2192 shop (TS, AR) \u00b7 Bottom: supplier \u2192 warehouse (RM, DR)",
        "note": "The warehouse manager signs the RM 'checked by'; rejects open a DR automatically. Rejected units return to warehouse stock and the RF line reopens. "
                "Release needs the driver's signature (or a written paper reason). Cancel TS: draft, assigned or loaded.",
        "nodes": [
            ("step", 60, 110, 145, 64, "Warehouse manager", "Prepare TS", "draft"),
            ("step", 223, 110, 145, 64, "Warehouse manager", "Assign driver / vehicle", "assigned"),
            ("step", 386, 110, 145, 64, "Warehouse staff", "Loading check", "loaded"),
            ("step", 549, 110, 145, 64, "Driver (staff screen)", "Driver signs", ""),
            ("step", 712, 110, 145, 64, "Warehouse manager", "Release: stock out", "in_transit"),
            ("step", 875, 110, 175, 64, "Shop manager / staff", "Sign AR: stock in", "partially delivered / closed"),
            ("step", 875, 236, 175, 72, "Shop manager / staff", "Short / rejected", "back to warehouse; RF line reopens"),
            ("step", 660, 236, 190, 64, "", "Later TS fills balance", "resolved"),
            ("step", 386, 236, 145, 64, "Warehouse manager", "Cancel TS (reason)", "cancelled"),

            ("step", 60, 432, 160, 58, "Purchasing (page 3)", "PO sent", "sent"),
            ("step", 240, 432, 160, 58, "Warehouse staff / manager", "Receiving check (RM)", ""),
            ("step", 420, 432, 160, 58, "Warehouse", "Accepted stock in", "supplier_receipt"),
            ("decision", 600, 420, 180, 82, "Warehouse", "Short / rejected?", ""),
            ("step", 800, 432, 190, 58, "System (automatic)", "Discrepancy report (DR)", "open"),
            ("step", 800, 524, 190, 58, "", "Later RM fills balance", "resolved"),
            ("pill", 600, 524, 180, 44, "", "No discrepancy", ""),
            ("label", 60, 80, 340, 20, "", "Warehouse \u2192 shop (transfer slip, then AR)", ""),
            ("label", 60, 396, 340, 20, "", "Supplier \u2192 warehouse (receiving)", ""),
        ],
        "edges": [
            ("n0", "n1", ""), ("n1", "n2", ""), ("n2", "n3", ""), ("n3", "n4", ""), ("n4", "n5", ""),
            ("n5", "n6", "variance"), ("n6", "n7", ""), ("n2", "n8", "cancel"),
            ("n9", "n10", ""), ("n10", "n11", ""), ("n11", "n12", ""),
            ("n12", "n13", "Yes"), ("n12", "n15", "No"), ("n13", "n14", ""),
        ],
    },
]


def esc(value):
    return html.escape(str(value), quote=True)


def node_value(role, title, status):
    # raw HTML; the caller escapes the whole label once for the XML attribute
    parts = []
    if role:
        parts.append('<div style="font-size:9px;color:#666666">%s</div>' % role)
    parts.append('<div style="font-size:11px;font-weight:bold;line-height:1.15">%s</div>' % title)
    if status:
        parts.append('<div style="font-size:9px;color:#555555;font-style:italic">%s</div>' % status)
    return "".join(parts)


def centre(node):
    _t, x, y, w, h, _r, _ti, _s = node
    return x + w / 2, y + h / 2


def build_page(page):
    fill, stroke = page["fill"], page["stroke"]
    cells = []
    ids = {}
    for i, node in enumerate(page["nodes"]):
        nid = "n%d" % i
        ids[nid] = node
        typ, x, y, w, h, role, title, status = node
        if typ == "decision":
            style = ("rhombus;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#%s;"
                     "fontSize=10;align=center;verticalAlign=middle;" % stroke)
        elif typ == "pill":
            style = ("rounded=1;arcSize=50;whiteSpace=wrap;html=1;fillColor=#%s;strokeColor=#%s;"
                     "align=center;verticalAlign=middle;" % (fill, stroke))
        elif typ == "note":
            style = ("rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#%s;"
                     "dashed=1;align=left;verticalAlign=middle;spacingLeft=6;spacingRight=6;" % stroke)
        elif typ == "label":
            style = ("text;html=1;align=left;verticalAlign=middle;"
                     "fontSize=11;fontStyle=1;fontColor=#444444;")
        else:
            style = ("rounded=1;whiteSpace=wrap;html=1;fillColor=#%s;strokeColor=#%s;"
                     "align=center;verticalAlign=middle;spacingLeft=4;spacingRight=4;" % (fill, stroke))
        if typ in ("note", "label"):
            value = esc(title)
        else:
            value = esc(node_value(role, title, status))
        cells.append(
            '<mxCell id="%s" value="%s" style="%s" vertex="1" parent="1">'
            '<mxGeometry x="%d" y="%d" width="%d" height="%d" as="geometry"/></mxCell>'
            % (nid, value, style, x, y, w, h))

    for j, (a, b, label) in enumerate(page["edges"]):
        na, nb = ids[a], ids[b]
        ax, ay = centre(na)
        bx, by = centre(nb)
        port = ""
        if abs(bx - ax) >= abs(by - ay):
            if bx >= ax:
                port = "exitX=1;exitY=0.5;entryX=0;entryY=0.5;"
            else:
                port = "exitX=0;exitY=0.5;entryX=1;entryY=0.5;"
        else:
            if by >= ay:
                port = "exitX=0.5;exitY=1;entryX=0.5;entryY=0;"
            else:
                port = "exitX=0.5;exitY=0;entryX=0.5;entryY=1;"
        style = ("edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;html=1;"
                 "endArrow=block;endFill=1;strokeColor=#555555;fontSize=9;labelBackgroundColor=#ffffff;" + port)
        cells.append(
            '<mxCell id="e%d" value="%s" style="%s" edge="1" parent="1" source="%s" target="%s">'
            '<mxGeometry relative="1" as="geometry"/></mxCell>'
            % (j, esc(label), style, a, b))

    cells.insert(0,
        '<mxCell id="title" value="%s" style="text;html=1;align=left;verticalAlign=middle;'
        'fontSize=15;fontStyle=1;fontColor=#1a1a1a;" vertex="1" parent="1">'
        '<mxGeometry x="%d" y="%d" width="640" height="22" as="geometry"/></mxCell>'
        % (esc("3T Tire Supply \u00b7 SIA Flowchart \u2014 Page %s of %d \u00b7 %s"
               % (page["num"], len(PAGES), page["title"])), MARGIN, TITLE_Y))
    cells.insert(1,
        '<mxCell id="legend" value="%s" style="text;html=1;align=right;verticalAlign=middle;'
        'fontSize=10;fontColor=#666666;" vertex="1" parent="1">'
        '<mxGeometry x="700" y="%d" width="350" height="22" as="geometry"/></mxCell>'
        % (esc(page["legend"]), TITLE_Y))
    cells.append(
        '<mxCell id="note" value="%s" style="text;html=1;align=left;verticalAlign=top;'
        'fontSize=9;fontColor=#666666;whiteSpace=wrap;" vertex="1" parent="1">'
        '<mxGeometry x="%d" y="%d" width="%d" height="30" as="geometry"/></mxCell>'
        % (esc(page["note"]), MARGIN, NOTE_Y, PAGE_W - 2 * MARGIN))

    model = (
        '<mxGraphModel dx="1100" dy="850" grid="0" gridSize="10" guides="1" tooltips="1" connect="1" '
        'arrows="1" fold="1" page="1" pageScale="1" pageWidth="%d" pageHeight="%d" math="0" shadow="0">'
        '<root><mxCell id="0"/><mxCell id="1" parent="0"/>%s</root></mxGraphModel>'
        % (PAGE_W, PAGE_H, "".join(cells)))
    return '<diagram id="flowp%s" name="%s">%s</diagram>' % (
        page["num"], esc("%s %s" % (page["num"], page["title"])), model)


def main():
    parts = []
    for page in PAGES:
        for i, node in enumerate(page["nodes"]):
            _t, x, y, w, h = node[:5]
            if (x < MARGIN - 0.1 or x + w > PAGE_W - MARGIN + 0.1
                    or y < TITLE_Y + 2 or y + h > PAGE_H - MARGIN + 0.1):
                raise SystemExit("page %s node %d out of bounds" % (page["num"], i))
        parts.append(build_page(page))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<mxfile host="app.diagrams.net" '
        'agent="scripts/make_flowcharts.py" version="24.7.17" type="device">%s</mxfile>\n'
        % "".join(parts), encoding="utf-8")
    print("wrote %s: %d pages" % (OUT.relative_to(ROOT), len(PAGES)))


if __name__ == "__main__":
    main()
