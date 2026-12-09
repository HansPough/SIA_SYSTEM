"""Build docs/flows/proposed_system_v5.drawio: the two core flows with proper
start/end terminators and on-/off-page connectors.

Page 1 Requisition: low-stock alert (from Inventory) -> create RF -> submit.
Page 2 Inventory: stock changes -> low-stock / restock alerts -> RF / REF.

Letter landscape at 100 px/in, content inside a 0.5 inch margin. Pure logic:
no "reason" inputs.  Run:  python scripts/make_flowchart_v5.py
"""
import html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "flows" / "proposed_system_v5.drawio"

PAGE_W, PAGE_H = 1100, 850
MARGIN = 50
TITLE_Y = 50
NOTE_Y = 770

# node: (type, x, y, w, h, role, title, status)
# type: step | decision | start | end | off | on | label
# edge: (from, to, label)
PAGES = [
    {
        "num": "1", "title": "Requisition",
        "legend": "start = green \u00b7 end = red \u00b7 pentagon / C = links",
        "note": "Cancel is allowed while the RF is open, and releases its reservations. "
                "A draft stays private to the shop until it is submitted. The RF queue is Inventory (page 2).",
        "nodes": [
            ("start", 90, 84, 150, 36, "", "Start", ""),
            ("off", 90, 148, 180, 44, "", "A \u00b7 low stock (p.2)", ""),
            ("step", 90, 216, 210, 64, "Shop manager", "Create RF", "draft"),
            ("decision", 90, 312, 210, 86, "Shop manager", "Submit now?", ""),
            ("step", 90, 430, 210, 64, "Shop manager", "Sign & submit", "open"),
            ("end", 90, 526, 150, 36, "", "End", "RF open"),
            ("step", 360, 324, 170, 64, "Shop manager", "Save draft", "draft"),
            ("on", 560, 338, 34, 34, "", "C", ""),
            ("on", 50, 338, 34, 34, "", "C", ""),
            ("step", 360, 216, 170, 64, "Shop manager", "Cancel RF", "cancelled"),
            ("end", 560, 230, 130, 36, "", "End", "cancelled"),
        ],
        "edges": [
            ("n0", "n1", ""), ("n1", "n2", ""), ("n2", "n3", ""),
            ("n3", "n4", "Yes"), ("n3", "n6", "No"), ("n6", "n7", ""),
            ("n8", "n3", ""), ("n4", "n9", "", [(330, 462), (330, 248)]),
            ("n9", "n10", ""), ("n4", "n5", ""),
        ],
    },
    {
        "num": "2", "title": "Inventory \u2014 stock alerts",
        "legend": "start = green \u00b7 end = red \u00b7 pentagon / C = links",
        "note": "One active shop alert and one restock list per warehouse. Alerts clear when stock recovers; "
                "restock items drop off when the REF is submitted (Purchasing). A dismissed alert is not reopened.",
        "nodes": [
            ("start", 60, 84, 140, 36, "", "Start", ""),
            ("step", 60, 148, 220, 64, "Inventory (automatic)", "Shop stock changes", "receipt / return"),
            ("decision", 60, 244, 220, 86, "Inventory (automatic)", "Shop stock \u2264 ROP?", ""),
            ("end", 330, 269, 130, 36, "", "End", "no alert"),
            ("step", 60, 362, 220, 64, "Shop manager", "Low-stock alert", "active"),
            ("off", 60, 460, 180, 44, "", "A \u00b7 RF (page 1)", ""),

            ("start", 560, 84, 140, 36, "", "Start", ""),
            ("step", 560, 148, 240, 64, "Inventory (automatic)", "Warehouse stock changes",
             "receiving / release / reserve"),
            ("decision", 560, 244, 240, 86, "Inventory (automatic)", "Below ROP or short for an open RF?", ""),
            ("end", 850, 269, 130, 36, "", "End", "no alert"),
            ("step", 560, 362, 240, 64, "Warehouse manager", "Restock alert", "active"),
            ("end", 560, 460, 240, 44, "", "End", "REF (Purchasing)"),
        ],
        "edges": [
            ("n0", "n1", ""), ("n1", "n2", ""), ("n2", "n3", "No"), ("n2", "n4", "Yes"), ("n4", "n5", ""),
            ("n6", "n7", ""), ("n7", "n8", ""), ("n8", "n9", "No"), ("n8", "n10", "Yes"), ("n10", "n11", ""),
        ],
    },
]


def esc(value):
    return html.escape(str(value), quote=True)


def node_value(role, title, status):
    parts = []
    if role:
        parts.append('<div style="font-size:9px;color:#666666">%s</div>' % role)
    parts.append('<div style="font-size:11px;font-weight:bold;line-height:1.15">%s</div>' % title)
    if status:
        parts.append('<div style="font-size:9px;color:#555555;font-style:italic">%s</div>' % status)
    return "".join(parts)


def node_style(typ):
    if typ == "decision":
        return "rhombus;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#555555;fontSize=10;align=center;verticalAlign=middle;"
    if typ == "start":
        return "rounded=1;arcSize=50;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;align=center;verticalAlign=middle;"
    if typ == "end":
        return "rounded=1;arcSize=50;whiteSpace=wrap;html=1;fillColor=#f8cecc;strokeColor=#b85450;align=center;verticalAlign=middle;"
    if typ == "off":
        return ("shape=offPageConnector;size=0.25;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;"
                "align=center;verticalAlign=middle;fontSize=10;")
    if typ == "on":
        return ("ellipse;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;"
                "align=center;verticalAlign=middle;fontSize=10;fontStyle=1;")
    if typ == "label":
        return "text;html=1;align=left;verticalAlign=middle;fontSize=11;fontStyle=1;fontColor=#444444;"
    return ("rounded=1;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#555555;"
            "align=center;verticalAlign=middle;spacingLeft=4;spacingRight=4;")


def centre(node):
    _t, x, y, w, h = node[:5]
    return x + w / 2, y + h / 2


def build_page(page):
    cells = []
    ids = {}
    for i, node in enumerate(page["nodes"]):
        nid = "n%d" % i
        ids[nid] = node
        typ, x, y, w, h, role, title, status = node
        if typ == "label":
            value = esc(title)
        else:
            value = esc(node_value(role, title, status))
        cells.append(
            '<mxCell id="%s" value="%s" style="%s" vertex="1" parent="1">'
            '<mxGeometry x="%d" y="%d" width="%d" height="%d" as="geometry"/></mxCell>'
            % (nid, value, node_style(typ), x, y, w, h))

    for j, edge in enumerate(page["edges"]):
        a, b, label = edge[:3]
        points = edge[3] if len(edge) > 3 else []
        na, nb = ids[a], ids[b]
        ax, ay = centre(na)
        bx, by = centre(nb)
        if abs(bx - ax) >= abs(by - ay):
            port = ("exitX=1;exitY=0.5;entryX=0;entryY=0.5;" if bx >= ax
                    else "exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
        else:
            port = ("exitX=0.5;exitY=1;entryX=0.5;entryY=0;" if by >= ay
                    else "exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
        style = ("edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;html=1;"
                 "endArrow=block;endFill=1;strokeColor=#555555;fontSize=9;labelBackgroundColor=#ffffff;" + port)
        geom = '<mxGeometry relative="1" as="geometry"/>'
        if points:
            geom = ('<mxGeometry relative="1" as="geometry"><Array as="points">%s</Array></mxGeometry>'
                    % "".join('<mxPoint x="%d" y="%d"/>' % (x, y) for x, y in points))
        cells.append(
            '<mxCell id="e%d" value="%s" style="%s" edge="1" parent="1" source="%s" target="%s">%s</mxCell>'
            % (j, esc(label), style, a, b, geom))

    cells.insert(0,
        '<mxCell id="title" value="%s" style="text;html=1;align=left;verticalAlign=middle;'
        'fontSize=15;fontStyle=1;fontColor=#1a1a1a;" vertex="1" parent="1">'
        '<mxGeometry x="%d" y="%d" width="620" height="22" as="geometry"/></mxCell>'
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
    return '<diagram id="v5p%s" name="%s">%s</diagram>' % (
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
        'agent="scripts/make_flowchart_v5.py" version="24.7.17" type="device">%s</mxfile>\n'
        % "".join(parts), encoding="utf-8")
    print("wrote %s: %d pages" % (OUT.relative_to(ROOT), len(PAGES)))


if __name__ == "__main__":
    main()
