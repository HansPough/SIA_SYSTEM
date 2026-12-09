"""Build docs/erd/sia_erd.drawio from database/schema.sql.

One page per module, Letter landscape at 100 px/in (1100 x 850), content kept
inside a 0.5 inch margin so printing needs no extra scaling. Re-run after
schema changes:  python scripts/make_erd.py
"""
import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "database" / "schema.sql"
OUT = ROOT / "docs" / "erd" / "sia_erd.drawio"

PAGE_W, PAGE_H = 1100, 850          # Letter landscape, 100 px per inch
MARGIN = 50
TITLE_Y = 28
CONTENT_Y = 52
CONTENT_BOTTOM = 767
NOTE_Y = 774
GAP = 16

STOP = {"NOT", "NULL", "DEFAULT", "PRIMARY", "UNIQUE", "REFERENCES", "CHECK",
        "COLLATE", "GENERATED", "CONSTRAINT"}

TYPE_LABEL = {
    "INTEGER": "int", "BIGINT": "bigint", "SMALLINT": "smallint",
    "VARCHAR": "varchar", "TEXT": "text", "BOOLEAN": "bool",
    "TIMESTAMPTZ": "timestamptz", "DATE": "date", "NUMERIC": "numeric",
    "JSONB": "jsonb", "BYTEA": "bytea",
}

PAGES = [
    ("1", "People & Admin", "dae8fc", "6c8ebf", [
        ["roles", "users", "audit_log"],
        ["locations", "item_location_settings"],
        ["items", "supplier_items", "suppliers"],
        ["drivers", "vehicles", "document_sequences", "document_signatures"],
    ]),
    ("2", "Requisition", "fff2cc", "d6b656", [
        ["notifications", "notification_items"],
        ["requisitions", "requisition_items"],
        ["reservations"],
    ]),
    ("3", "Inventory", "d5e8d4", "82b366", [
        ["stock_balances", "stock_ledger"],
        ["stock_issues", "stock_issue_items"],
        ["stock_adjustments", "stock_adjustment_items"],
    ]),
    ("4", "Purchasing", "e1d5e7", "9673a6", [
        ["replenishments", "replenishment_items"],
        ["rfqs", "rfq_suppliers", "rfq_items"],
        ["quotations", "quotation_items", "purchase_approvals"],
        ["purchase_approval_items", "purchase_orders", "purchase_order_items"],
    ]),
    ("5", "Delivery", "ffe6cc", "d79b00", [
        ["goods_receipts", "goods_receipt_items", "discrepancy_reports", "discrepancy_items"],
        ["transfer_slips", "transfer_slip_items"],
        ["acknowledgment_receipts", "acknowledgment_receipt_items"],
        ["supplier_returns", "supplier_return_items"],
    ]),
]


def strip_comment(line):
    return line.split("--", 1)[0].rstrip()


def parse_schema(text):
    tables = {}
    fk_alters = re.findall(
        r"ALTER TABLE\s+(\w+)\s+ADD CONSTRAINT\s+\w+\s+FOREIGN KEY\s*\((\w+)\)\s*REFERENCES\s+(\w+)",
        text)
    for name, body in re.findall(r"CREATE TABLE\s+(\w+)\s*\((.*?)\n\);", text, re.S):
        cols, pk, fks = [], set(), []
        for raw in body.splitlines():
            line = strip_comment(raw).strip().rstrip(",").strip()
            if not line:
                continue
            m = re.match(r"PRIMARY KEY\s*\((.*?)\)", line, re.I)
            if m:
                pk.update(c.strip() for c in m.group(1).split(","))
                continue
            if re.match(r"(UNIQUE|CHECK|CONSTRAINT|FOREIGN KEY)\b", line, re.I):
                m = re.match(r"FOREIGN KEY\s*\((\w+)\)\s*REFERENCES\s+(\w+)", line, re.I)
                if m:
                    fks.append((m.group(1), m.group(2)))
                continue
            tokens = line.split()
            col = tokens[0]
            words = []
            for tok in tokens[1:]:
                if tok.upper() in STOP:
                    break
                words.append(tok)
            typ = TYPE_LABEL.get(words[0].upper(), words[0].lower()) if words else ""
            if len(words) > 1:
                typ += words[1].lower().replace(" ", "")
            if re.search(r"\bPRIMARY KEY\b", line, re.I):
                pk.add(col)
            m = re.search(r"REFERENCES\s+(\w+)", line, re.I)
            if m:
                fks.append((col, m.group(1)))
            cols.append({"name": col, "type": typ})
        tables[name] = {"name": name, "cols": cols, "pk": pk, "fks": fks}
    for table, col, parent in fk_alters:
        if table in tables and all(c != col for c, _p in tables[table]["fks"]):
            tables[table]["fks"].append((col, parent))
    return tables


def col_index(table, col):
    for i, c in enumerate(table["cols"]):
        if c["name"] == col:
            return i
    return 0


def esc(value):
    return html.escape(str(value), quote=True)


PAGE_OF = {t: p[0] for p in PAGES for col in p[4] for t in col}


def build_page(num, title, fill, stroke, columns, tables):
    ncols = len(columns)
    card_w = (PAGE_W - 2 * MARGIN - GAP * (ncols - 1)) // ncols
    head_h, row_h = 22, 16
    x0 = MARGIN

    cells, place = [], {}
    for ci, names in enumerate(columns):
        x = x0 + ci * (card_w + GAP)
        y = CONTENT_Y
        for name in names:
            t = tables[name]
            h = head_h + row_h * len(t["cols"])
            place[name] = (x, y, card_w, h)
            y += h + GAP

    # title + legend
    cells.append(
        '<mxCell id="title" value="%s" style="text;html=1;align=left;verticalAlign=middle;'
        'fontSize=15;fontStyle=1;fontColor=#1a1a1a;" vertex="1" parent="1">'
        '<mxGeometry x="%d" y="%d" width="700" height="22" as="geometry"/></mxCell>'
        % (esc("3T Tire Supply \u00b7 SIA ERD \u2014 Page %s of %d \u00b7 %s"
               % (num, len(PAGES), title)),
           MARGIN, TITLE_Y))
    cells.append(
        '<mxCell id="legend" value="%s" style="text;html=1;align=right;verticalAlign=middle;'
        'fontSize=10;fontColor=#666666;" vertex="1" parent="1">'
        '<mxGeometry x="770" y="%d" width="280" height="22" as="geometry"/></mxCell>'
        % (esc("PK primary key \u00b7 FK foreign key \u00b7 crow's foot = many \u00b7 FK\u2192p.N = table on page N"), TITLE_Y))

    # tables
    for name in [n for col in columns for n in col]:
        t = tables[name]
        x, y, w, h = place[name]
        tid = "t_" + name
        cells.append(
            '<mxCell id="%s" value="%s" style="shape=table;startSize=%d;container=1;collapsible=0;'
            'childLayout=tableLayout;fixedRows=1;rowLines=0;fontStyle=1;align=center;verticalAlign=middle;'
            'fontSize=11;fontColor=#1a1a1a;fillColor=#%s;strokeColor=#%s;swimlaneFillColor=#ffffff;" '
            'vertex="1" parent="1"><mxGeometry x="%d" y="%d" width="%d" height="%d" as="geometry"/></mxCell>'
            % (tid, esc(name), head_h, fill, stroke, x, y, w, h))
        for i, c in enumerate(t["cols"]):
            rid = "r_%s_%d" % (name, i)
            ry = head_h + row_h * i
            cells.append(
                '<mxCell id="%s" value="" style="shape=tableRow;horizontal=0;startSize=0;swimlaneHead=0;'
                'swimlaneBody=0;fillColor=none;collapsible=0;dropTarget=0;points=[[0,0.5],[1,0.5]];'
                'portConstraint=eastwest;top=0;left=0;right=0;bottom=0;" vertex="1" parent="%s">'
                '<mxGeometry y="%d" width="%d" height="%d" as="geometry"/></mxCell>'
                % (rid, tid, ry, w, row_h))
            is_pk = c["name"] in t["pk"]
            fk_parent = next((p for fc, p in t["fks"] if fc == c["name"]), None)
            is_fk = fk_parent is not None
            badge = ""
            if is_pk and is_fk:
                badge = "PK, FK"
            elif is_pk:
                badge = "PK"
            elif is_fk:
                badge = "FK" if fk_parent in place else "FK\u2192p.%s" % PAGE_OF.get(fk_parent, "?")
            label = esc("<b>%s</b>" % c["name"]) if is_pk else esc(c["name"])
            left_w = int(w * 0.60)
            cells.append(
                '<mxCell id="c_%s_%d_n" value="%s" style="rounded=0;whiteSpace=wrap;html=1;align=left;'
                'verticalAlign=middle;spacingLeft=5;fontSize=10;strokeColor=none;fillColor=none;" '
                'vertex="1" parent="%s"><mxGeometry width="%d" height="%d" as="geometry"/></mxCell>'
                % (name, i, label, rid, left_w, row_h))
            right = c["type"] + ((" \u00b7 " + badge) if badge else "")
            right = right.replace("PK, FK", "<b>PK, FK</b>").replace("\u00b7 PK", "\u00b7 <b>PK</b>")
            right = right.replace("\u00b7 FK", "\u00b7 <b>FK</b>")
            right = esc(right)
            cells.append(
                '<mxCell id="c_%s_%d_t" value="%s" style="rounded=0;whiteSpace=wrap;html=1;align=right;'
                'verticalAlign=middle;spacingRight=5;fontSize=9;fontColor=#666666;strokeColor=none;'
                'fillColor=none;" vertex="1" parent="%s"><mxGeometry x="%d" width="%d" height="%d" '
                'as="geometry"/></mxCell>'
                % (name, i, right, rid, left_w, w - left_w, row_h))

    # edges within this page
    edges = 0
    for name in [n for col in columns for n in col]:
        child = tables[name]
        cx, cy, cw, ch = place[name]
        for col, parent in child["fks"]:
            if parent not in place or parent == name:
                continue
            px, py, pw, ph = place[parent]
            pi = col_index(child, col)
            pki = col_index(tables[parent], next(iter(tables[parent]["pk"]))) if tables[parent]["pk"] else 0
            ey = (head_h + row_h * pi + row_h / 2) / ch
            py2 = (head_h + row_h * pki + row_h / 2) / ph
            if px < cx:
                sx, ex_ = 1, 0
            elif px > cx:
                sx, ex_ = 0, 1
            else:
                sx = ex_ = 1 if py < cy else 0
            edges += 1
            cells.append(
                '<mxCell id="e_%s_%d" style="edgeStyle=entityRelationEdgeStyle;rounded=1;html=1;'
                'jumpStyle=arc;jumpSize=8;strokeWidth=1.4;'
                'startArrow=ERmandOne;startFill=1;startSize=7;endArrow=ERmany;endFill=0;endSize=7;'
                'strokeColor=#4b5563;exitX=%s;exitY=%.4f;entryX=%s;entryY=%.4f;" edge="1" parent="1" '
                'source="t_%s" target="t_%s"><mxGeometry relative="1" as="geometry"/></mxCell>'
                % (name, pi, sx, py2, ex_, ey, parent, name))

    # footer: cross-page foreign keys
    page_num = {t: p[0] for p in PAGES for col in p[4] for t in col}
    externals = {}
    for name in [n for col in columns for n in col]:
        for _col, parent in tables[name]["fks"]:
            if parent in tables and parent not in place:
                externals.setdefault(parent, page_num.get(parent, "?"))
    if externals:
        note = "Foreign keys to other pages: " + ", ".join(
            "%s (p.%s)" % (p, n) for p, n in sorted(externals.items()))
    else:
        note = "All foreign keys on this page are drawn."
    cells.append(
        '<mxCell id="note" value="%s" style="text;html=1;align=left;verticalAlign=middle;'
        'fontSize=9;fontColor=#666666;" vertex="1" parent="1">'
        '<mxGeometry x="%d" y="%d" width="%d" height="18" as="geometry"/></mxCell>'
        % (esc(note), MARGIN, NOTE_Y, PAGE_W - 2 * MARGIN))

    # overflow check
    for name, (x, y, w, h) in place.items():
        if y + h > CONTENT_BOTTOM:
            print("WARN page %s: %s ends at %d (limit %d)" % (num, name, y + h, CONTENT_BOTTOM))

    model = (
        '<mxGraphModel dx="1100" dy="850" grid="0" gridSize="10" guides="1" tooltips="1" connect="1" '
        'arrows="1" fold="1" page="1" pageScale="1" pageWidth="%d" pageHeight="%d" math="0" shadow="0">'
        "<root><mxCell id=\"0\"/><mxCell id=\"1\" parent=\"0\"/>%s</root></mxGraphModel>"
        % (PAGE_W, PAGE_H, "".join(cells)))
    return ('<diagram id="erdp%s" name="%s">%s</diagram>'
            % (num, esc("%s %s" % (num, title)), model)), edges


def main():
    tables = parse_schema(SCHEMA.read_text(encoding="utf-8"))
    tables.pop("schema_migrations", None)
    assigned = [n for p in PAGES for col in p[4] for n in col]
    missing = sorted(set(tables) - set(assigned))
    unknown = sorted(set(assigned) - set(tables))
    if missing or unknown:
        raise SystemExit("page map mismatch; missing=%s unknown=%s" % (missing, unknown))
    diagrams, total_edges = [], 0
    for num, title, fill, stroke, columns in PAGES:
        diagram, edges = build_page(num, title, fill, stroke, columns, tables)
        diagrams.append(diagram)
        total_edges += edges
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<mxfile host="app.diagrams.net" '
        'agent="scripts/make_erd.py" version="24.7.17" type="device">%s</mxfile>\n'
        % "".join(diagrams), encoding="utf-8")
    print("wrote %s: %d tables, %d pages, %d same-page edges"
          % (OUT.relative_to(ROOT), len(tables), len(PAGES), total_edges))
    downloads = Path.home() / "Downloads" / "3t tire supply erd (1) - current.drawio"
    if downloads.parent.exists():
        downloads.write_text(OUT.read_text(encoding="utf-8"), encoding="utf-8")
        print("copied to %s" % downloads)


if __name__ == "__main__":
    main()
