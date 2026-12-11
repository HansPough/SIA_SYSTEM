# Proposed Flow — Demo Test Data

A clean starting point for walking the **7-sheet proposed system flowchart** end to end.
It uses one existing item so the shortage, purchasing, receiving variance and transfer branches
all fit in one demo.

---

## 1. Create the clean demo database

Use a **new database** so your current data is not touched. From the repo root:

```powershell
cd C:\Users\hpo9e\OneDrive\Documents\SIA\SIA_SYSTEM

createdb -U postgres inventory_flow
psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database\schema.sql
psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database\seed_items.sql
psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database\seed_users.sql
psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database\seed_forms_demo.sql
psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database\seed_flow_demo.sql
```

Then point `.env` at it:

```text
DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/inventory_flow
```

Start the app:

```powershell
python run.py
```

### Starting data

| Item | Shop | Warehouse |
|---|---|---|
| **TIR-0016** — ANSU 1000R20 18PR AL505 MIX | **6 on hand**, ROP **12**, max 40 | **12 on hand**, ROP 20, max 60 |

- **One active low-stock alert** at the shop: current 6, ROP 12, suggested 24.
- **No** RF, REF, RFQ, PO, RM, DR, TS or AR yet.
- Suppliers from the clean seed: **Ram-Line** (regular), **CLSABC** (regular), **Power Point** (non-regular).
- Drivers: Rodel Sanchez, Efren Dizon, Joel Abella. Vehicles: KAB 4521, KAC 7788, KAD 0912.
- All passwords: `changeme`.
  - `hans@gmail.com` — Owner
  - `mark@gmail.com` — Warehouse Manager
  - `louie@gmail.com` — Warehouse Staff
  - `shann@gmail.com` — Shop Manager
  - `francis@gmail.com` — Shop Staff

Save each person’s **My signature** first if you want images on the documents; otherwise signatures
are name-only.

---

## 2. Walkthrough

| # | Who | Screen | Do this | Expected |
|---|---|---|---|---|
| 1 | **Shann** (shop manager) | Inventory → Low-stock alerts | Open the active alert for **TIR-0016** → **Create RF** | RF form with the item |
| 2 | Shann | New RF | Quantity **18**; submit / **Sign & send** | RF **RF-2026-0001** is open; shop alert stays active |
| 3 | **Mark** (warehouse manager) | Inventory → RF queue | Open RF-2026-0001 → Review → reserve **12**; sign/submit | 12 reserved; shortage **6** on the warehouse restock alert |
| 4 | Mark | Purchasing → Restock alerts | Open the TIR-0016 shortage alert → **Create REF** | REF with **6** units (the alert suggests 60 = refill-to-max; override to 6) |
| 5 | Mark | New REF | Submit / **Sign & submit** | REF is **Waiting for approval** |
| 6 | **Hans** (owner) | To do → Approvals | Open the REF → **Approve & sign** | REF is **Ready for RFQ** |
| 7 | Mark | Purchasing → Replenishments → REF | **Create RFQ**; select **all three suppliers**; deadline in the future; sign & send | RFQ sent |
| 8 | Mark | RFQ detail | Record a reply for each supplier: qty **6** | Three quotations |
| 9 | Mark | RFQ detail | **Close replies** | RFQ status **Closed**; owner gets **To do → Choose suppliers** and the bell item **REFs ready for supplier choice** |

Use these quotation values:

| Supplier | Qty | Unit price | Lead time | Valid until |
|---|---:|---:|---:|---|
| Ram-Line Resources, Inc. | 6 | 1,250.00 | 7 days | 2026-12-31 |
| CLSABC Enterprises, Inc. | 6 | 1,320.00 | 5 days | 2026-12-31 |
| Power Point Enterprises | 6 | **1,180.00** | 10 days | 2026-12-31 |

The due date cannot be earlier than **today + the longest lead time** (10 days here).
If a **regular** supplier's agreed price is already pre-filled in the unit-price box, overwrite it with
the quote above — otherwise the demo total will not be ₱7,080.00.

| # | Who | Screen | Do this | Expected |
|---|---|---|---|---|
| 10 | Hans | To do → Choose suppliers | Open the REF → choose the **lowest quote (₱1,180)**; expected date **2026-12-20** (today + 10-day lead); **Create PO** | PO **PO-2026-0001**, total **₱7,080.00**; supplier is **Power Point** |
| 11 | Mark | Purchasing → Purchase orders | Open PO-2026-0001 → **Sign & send PO** | PO status **Sent** |
| 12 | **Louie** (warehouse staff) | Delivery → Supplier receiving | Open the PO → Receive goods | Receiving form |
| 13 | Louie | Receive goods | Supplier DR **DEMO-DR-001**; received date **today**; delivered **6**; accepted **5**; rejected **1**; reason **damaged**; save | RM created; **DR** created for 1; warehouse stock +5 |
| 14 | Mark | To do → Documents to sign | Sign **RM Checked by** and **DR Prepared by** | Signatures recorded |
| 15 | Hans | To do → Documents to sign | Sign **DR Noted by** | DR prepared and noted |
| 16 | Louie | Delivery → Supplier receiving | Receive the replacement: received date **today**; delivered **1**, accepted **1**; supplier DR **DEMO-DR-002** | RM 2; PO **Received**; DR resolved; warehouse stock 12 + 5 + 1 = **18** |
| 17 | Mark | To do → Documents to sign | Sign the replacement **RM Checked by** | All RM lines checked |
| 17b | Mark | Inventory → RF queue | Open RF-2026-0001 → reserve the remaining **6** | RF fully reserved (12 + 6 = 18) |
| 18 | Mark | Requisition → RF detail | Open RF-2026-0001 → **Create transfer** for the 18 reserved; driver **Rodel M. Sanchez**, vehicle **KAB 4521** | TS-2026-0001 assigned |
| 19 | Louie | Delivery → Transfers | Open TS → **Load check**; tick the line; confirm | TS **Loaded**; staff loading signature |
| 20 | Louie | TS | **Capture the driver’s signature** (hand device to driver) | Driver signature recorded |
| 21 | Mark | TS | **Sign & release** | TS **In transit**; warehouse stock 18 − 18 = **0** |
| 22 | Shann | Delivery → Incoming deliveries | Open the TS → receive **18 accepted**; sign AR | AR created; shop stock 6 + 18 = **24**; RF **Closed** |

---

## 3. End state to verify

```sql
-- RF / REF / PO / TS / AR
SELECT rf_no, status FROM requisitions;                  -- RF-2026-0001 closed
SELECT ref_no, status FROM replenishments;               -- REF closed
SELECT po_no, status, total_amount FROM purchase_orders; -- PO received, 7080.00
SELECT ts_no, status FROM transfer_slips;                -- TS received
SELECT ar_no FROM acknowledgment_receipts;               -- one AR

-- stock
SELECT i.item_code, l.code, b.on_hand, b.reserved
FROM stock_balances b
JOIN items i ON i.id = b.item_id
JOIN locations l ON l.id = b.location_id
WHERE i.item_code = 'TIR-0016';
-- SHOP 24 / 0 ; WH 0 / 0

-- alerts
SELECT n.notif_type, l.code, n.status
FROM notifications n JOIN locations l ON l.id = n.location_id
WHERE n.status = 'active';
-- The shop low-stock alert should be completed.
-- A new WH restock alert may be active because the WH is now 0, below its ROP of 20.
```

The **WH restock alert after the demo is expected** — the warehouse is genuinely below ROP again
after transferring 18. It is not a failed step.

---

## 4. What this demonstrates per flowchart sheet

| Sheet | Demo evidence |
|---|---|
| 1 Requisition | Shop alert → RF-2026-0001 → WhatsApp/paper signed request → warehouse queue |
| 2 Inventory 1/2 | Starting stock below ROP → low-stock alert |
| 3 Inventory 2/2 | Reserve 18; shortage 6 → restock alert → REF |
| 4 Purchasing 1/2 | REF approval → RFQ to three suppliers → replies closed |
| 5 Purchasing 2/2 | Owner chooses ₱1,180 → PO-2026-0001 → signed and sent |
| 6 Delivery 1/2 | Receive 6 (5 accepted / 1 rejected) → RM + DR → replacement → resolved |
| 7 Delivery 2/2 | Transfer 18 → load check → driver sign → release → shop AR → RF closed |

---

## 5. Reset

The seed is guarded: it refuses to run once any requisition exists. To repeat the demo:

```powershell
dropdb -U postgres inventory_flow
createdb -U postgres inventory_flow
# run the five files from section 1 again
```

Do not run `seed_flow_demo.sql` into a database that already has documents — it is a starting-point
seed, not a reset script.
