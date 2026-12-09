# System flowcharts (short bond, 8.5 × 11 in)

Two sets, same page size and margins, so they can be shown side by side.

| File | What it is |
|---|---|
| `proposed_system_v6.drawio` | **Proposed (electronic) system** — 6 sheets |
| `existing_system.drawio` | **Existing (manual) system** — 5 sheets |

Each sheet is 850 × 1100 px (100 px per inch) with a **½-inch margin** on every side, so it
prints at **100%** on Letter / short bond. `*_preview.pdf` are ready-to-print copies of each set.

## Proposed set

| Sheet | Content |
|---|---|
| 1 · Requisition | Low-stock alert → dismiss or RF (electronic form) → submit → warehouse queue |
| 2 · Inventory 1/2 | Sale / issue → deduct stock → low-stock alert (the owner's ROP is a note) |
| 3 · Inventory 2/2 | Reserve stock → shortage? → restock alert, or release TS / sign AR → RF status |
| 4 · Purchasing | Restock alert → REF (electronic form) → owner approval → RFQ (electronic form) → PO (electronic form) and send |
| 5 · Delivery 1/2 | Supplier delivery → inspect → RM (electronic form) / DR (electronic form) → accepted stock in |
| 6 · Delivery 2/2 | TS (electronic form) → assign, load, release → deliver → shop checks → AR (electronic form) → shop stock |

## Existing set

The manual counterpart, on 5 sheets: Requisition, Inventory, Purchasing, Delivery (receiving) and
Delivery (transfer). Same title style, margins and Start/End convention, but paper and manual
steps: request forms, a warehouse logbook and stock cards, prices gathered by phone, a PO typed
in Word or Excel, a handwritten transfer slip and paper delivery receipts. The cylinder is
**MANUAL RECORDS**, not the central database.

## Conventions

* Rounded box = step; diamond = decision; document shape = a generated form; pill = Start / End.
* Each module has a Start on its first sheet and an End where it finishes; continuation sheets
  use only the **To sheet N** / **From sheet N** marker.
* The cylinder lists the tables that store the sheet's forms and stock rows; a dashed line joins
  the form step to it.
* Fill colour = module (blue Requisition, green Inventory, amber Purchasing, indigo Delivery);
  the existing set is beige.

## Corrections against the first draft (`Proposed_System_v4.drawio`)

1. The alert does not close when the RF is submitted; it clears when stock recovers or the shop dismisses it.
2. The owner approves the REF **before** the RFQ, not after the quotations.
3. An agreed price skips the RFQ; the owner still chooses the supplier (names masked A/B/C).
4. The PO is created when the owner chooses a supplier and is sent by the warehouse manager.
5. The transfer slip is prepared from reserved RF lines, then assigned, loaded and released.
6. A shortage reserves what is available now; the balance is reserved when the RM is signed.

## Regenerating

The `.drawio` files are the editable sources. The scripts rebuild them (and their PDFs):

```powershell
venv\Scripts\python.exe docs\flows\tools\build_overview_flowchart.py   # proposed set
venv\Scripts\python.exe docs\flows\tools\build_existing_flowchart.py    # existing set
```

Both import `tools/build_flowchart.py`, which holds the shared drawing, page and preview code.
Each builder validates the layout: no overlapping shapes, no edge crossing a box, nothing off-page.
