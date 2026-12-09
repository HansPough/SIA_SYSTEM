# System flowcharts (short bond, 8.5 × 11 in)

Two sets, same page size and margins, so they can be shown side by side.

| File | What it is |
|---|---|
| `proposed_system_v6.drawio` | **Proposed (electronic) system** — 7 sheets |
| `existing_system.drawio` | **Existing (manual) system** — 5 sheets |

Each sheet is 850 × 1100 px (100 px per inch) with a **¼-inch margin** on every side (half the old
½-inch margin), so the drawing uses more of the sheet and still prints at **100%** on Letter / short bond. `*_preview.pdf` are ready-to-print copies of each set.

## Proposed set

| Sheet | Content |
|---|---|
| 1 · Requisition | From sheet 2 → low-stock alert (or a blank form) → RF (electronic form) → sign & submit → warehouse queue → To sheet 3 |
| 2 · Inventory 1/2 | Sale / issue → deduct stock → low-stock alert (the owner's ROP is set in `item_location_settings`) |
| 3 · Inventory 2/2 | Reserve stock → shortage? → ship what is available (To sheet 7) and order the balance (To sheet 4); no shortage → To sheet 7 |
| 4 · Purchasing 1/2 | Restock alert → REF (electronic form) → submit & sign → owner approves? NO → REF rejected; YES → agreed price? YES → owner approves at the agreed price → To sheet 5; NO → RFQ (electronic form) → To sheet 5 |
| 5 · Purchasing 2/2 | From sheet 4 (RFQ) → record quotations / close replies → owner chooses → PO(s) (electronic form) → sign & send. From sheet 4 (agreed price) → owner approves at the agreed price → PO(s) |
| 6 · Delivery 1/2 | Supplier delivery → inspect → RM (electronic form) → accepted stock → short/rejected? → DR (electronic form) → follow-up → replacement RM resolves the DR |
| 7 · Delivery 2/2 | TS (electronic form) → assign driver/vehicle → load (staff signs) → driver signs → release (warehouse manager signs) → deliver → shop checks → AR (electronic form) / variance → stock and RF updated |

## Existing set

The manual counterpart, on 5 sheets: Requisition, Inventory, Purchasing, Delivery (receiving) and
Delivery (transfer). Same title style, **¼-inch margins** and Start/End convention, but paper and
manual steps: request forms, a warehouse logbook and stock cards, prices gathered on WhatsApp, a PO
typed in Word or Excel, a handwritten transfer slip and paper delivery receipts. The cylinder is
**MANUAL RECORDS**, not the central database.

WhatsApp is the de facto channel: the shop photographs the signed request, the warehouse sends the
request photo to the owner, asks suppliers for prices, sends the typed PO, and the team sends photos
of signed delivery receipts and transfer slips. Those chats and photos are part of the manual
records; there is no central record and no formal discrepancy tracking.

The set is connected end to end:

* Inventory low stock → **To sheet 1**.
* Sheet 1 records the request, then → **To sheet 2** (inventory).
* Sheet 2 checks stock for the request: in stock → **To sheet 5** (transfer); none → **To sheet 3** (purchasing).
* Sheet 3 sends the typed PO → **To sheet 4** (supplier delivery).
* Sheet 4 receiving: correct or short → **To sheet 5** (transfer). A shortage is only written on
  the paper receipt; there is no formal discrepancy report — that is the weak point of the manual
  system.
* Sheet 5 transfer → End.

## Conventions

* Rounded box = step; diamond = decision; document shape = a generated form; pill = Start / End.
* **Circle (A, B) = on-page connector.** The flow stops at one circle and resumes at the matching
  circle, so a branch can rejoin without a long wire across the page.
* **Pentagon = off-page connector.** `To sheet N` / `From sheet N` continue the flow on another
  sheet. In the `.drawio` they are **clickable links** to that sheet (drawio `data:page/id,<id>`).
* Each module has a Start on its first sheet; it ends with an **End** when the work finishes, or with a
  **To sheet N** connector when the work continues on another sheet.
* Every **document shape** (RF, REF, RFQ, PO, RM, DR, TS, AR) has a plain dashed line to the cylinder
  that stores it. The two Inventory sheets link their stock/reserve step, so **every sheet has at
  least one database connection**. The data lines carry **no label and no colour**; the cylinder
  lists the tables. Steps that only read or update a table without generating a form (approve,
  choose, send, load, release, add stock) are covered by the table lists on the cylinder.
* Arrowheads are deliberately large (11 px in drawio) so the direction into an End or terminator is
  always visible.
* The wiring is orthogonal: the main path is one column, exceptions branch to the right, and the
  database sits in a free block so no wire runs through a shape.
* Fill colour = module (blue Requisition, green Inventory, amber Purchasing, indigo Delivery);
  the existing set is beige.

## Corrections against the first draft (`Proposed_System_v4.drawio`)

1. The alert does not close when the RF is submitted; it clears when stock recovers.
2. The owner approves the REF **before** the RFQ, not after the quotations.
3. An agreed price skips the RFQ; the owner still approves the supplier at the agreed price.
   The branch is drawn as a real decision, and Purchasing is split into 1/2 and 2/2 so both paths
   stay readable.
4. The PO is created when the owner chooses a supplier and is sent by the warehouse manager.
   One PO is made per supplier, so a REF can produce several POs.
5. The transfer slip is prepared from reserved RF lines, then assigned, loaded (staff signature),
   driver-signed and released (warehouse-manager signature).
6. A shortage ships what is available now and orders the balance; the balance is reserved when it arrives.
7. A partial supplier delivery still creates the RM and adds the accepted stock; the DR is
   additional, and a later replacement RM resolves it.
8. The database cylinders use the real table names: `item_location_settings` (not `rop`),
   `stock_ledger` (not `stock_movements`), `goods_receipts` / `goods_receipt_items` (not
   `deliveries` / `receiving_memos`), and `acknowledgment_receipts` (not `acknowledgements`).
   Line tables, `purchase_approvals` and `document_signatures` are shown where they belong.

## Regenerating

The `.drawio` files are the editable sources. The scripts rebuild them (and their previews):

```powershell
venv\Scripts\python.exe docs\flows\tools\build_overview_flowchart.py   # proposed set
venv\Scripts\python.exe docs\flows\tools\build_existing_flowchart.py    # existing set
```

Both import `tools/build_flowchart.py`, which holds the shared drawing, page and preview code.
Each builder validates the layout: no overlapping shapes, no edge crossing a box, nothing off-page.
The `preview/` folder is temporary; the PDF is built from it and the folder is removed afterwards.
