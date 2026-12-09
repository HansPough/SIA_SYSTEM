-- FORMS DEMO: master data and stock only, deliberately NO low-stock or restock alerts.
--
-- Use this when you want to walk the Requisition -> Purchasing -> Delivery flow yourself
-- without alert cards and seeded documents in the way.
--
-- Load after schema.sql, seed_items.sql and seed_users.sql:
--
--   createdb -U postgres inventory_forms
--   psql -U postgres -d inventory_forms -v ON_ERROR_STOP=1 -f database/schema.sql
--   psql -U postgres -d inventory_forms -v ON_ERROR_STOP=1 -f database/seed_items.sql
--   psql -U postgres -d inventory_forms -v ON_ERROR_STOP=1 -f database/seed_users.sql
--   psql -U postgres -d inventory_forms -v ON_ERROR_STOP=1 -f database/seed_forms_demo.sql
--
-- Every item has stock ABOVE its reorder point at both locations, so no alert is raised.
-- It is idempotent. Demo passwords: changeme.

BEGIN;

-- 1. Warehouse stock, above the ROP for every item --------------------------
INSERT INTO stock_balances (item_id, location_id, on_hand, reserved)
SELECT i.id, l.id, 40 + ((i.id * 7) % 60), 0
FROM items i CROSS JOIN locations l
WHERE l.loc_type = 'warehouse' AND i.is_active
ON CONFLICT (item_id, location_id) DO UPDATE
SET on_hand = EXCLUDED.on_hand, reserved = 0, updated_at = now();

-- 2. Shop stock, above the ROP for every item -------------------------------
INSERT INTO stock_balances (item_id, location_id, on_hand, reserved)
SELECT i.id, l.id, 12 + ((i.id * 3) % 18), 0
FROM items i CROSS JOIN locations l
WHERE l.loc_type = 'shop' AND i.is_active
ON CONFLICT (item_id, location_id) DO UPDATE
SET on_hand = EXCLUDED.on_hand, reserved = 0, updated_at = now();

-- 3. Warehouse settings -----------------------------------------------------
INSERT INTO item_location_settings
       (item_id, location_id, rop, max_level, lead_time_days, rack)
SELECT i.id, l.id,
       4 + ((i.id * 3) % 6)                                 AS rop,
       4 + ((i.id * 3) % 6) + 20 + ((i.id * 7) % 20)        AS max_level,
       2 + ((i.id * 3) % 10)                                AS lead_time_days,
       'Rack ' || chr(65 + (i.id % 8)) || ' - Row ' || (1 + (i.id % 5)) AS rack
FROM items i CROSS JOIN locations l
WHERE l.loc_type = 'warehouse' AND i.is_active
ON CONFLICT (item_id, location_id) DO UPDATE
SET rop = EXCLUDED.rop, max_level = EXCLUDED.max_level,
    lead_time_days = EXCLUDED.lead_time_days, rack = EXCLUDED.rack,
    updated_at = now();

-- 4. Shop settings ----------------------------------------------------------
INSERT INTO item_location_settings
       (item_id, location_id, rop, max_level, lead_time_days, rack)
SELECT i.id, l.id,
       2 + ((i.id * 3) % 4)                                 AS rop,
       2 + ((i.id * 3) % 4) + 10 + ((i.id * 5) % 12)        AS max_level,
       2 + ((i.id * 3) % 10)                                AS lead_time_days,
       'Shelf ' || (1 + (i.id % 6)) || ' - ' || chr(65 + (i.id % 4)) AS rack
FROM items i CROSS JOIN locations l
WHERE l.loc_type = 'shop' AND i.is_active
ON CONFLICT (item_id, location_id) DO UPDATE
SET rop = EXCLUDED.rop, max_level = EXCLUDED.max_level,
    lead_time_days = EXCLUDED.lead_time_days, rack = EXCLUDED.rack,
    updated_at = now();

-- 5. Opening ledger ---------------------------------------------------------
INSERT INTO stock_ledger
       (item_id, location_id, movement_type, qty_change, balance_after, remarks)
SELECT b.item_id, b.location_id, 'opening', b.on_hand, b.on_hand, 'Forms demo opening'
FROM stock_balances b
JOIN locations l ON l.id = b.location_id
WHERE l.loc_type IN ('warehouse', 'shop')
  AND b.on_hand > 0
  AND NOT EXISTS (
      SELECT 1 FROM stock_ledger sl
      WHERE sl.item_id = b.item_id AND sl.location_id = b.location_id
        AND sl.remarks = 'Forms demo opening');

-- 6. Suppliers --------------------------------------------------------------
INSERT INTO suppliers
       (supplier_name, contact_person, email, phone, address, is_regular, is_active)
VALUES
 ('Ram-Line Resources, Inc.', 'Jomar Delos Santos', NULL, NULL,
  'R. Castillo St., Brgy. Lapu-lapu, Agdao, Davao City 8000', TRUE, TRUE),
 ('CLSABC Enterprises, Inc.', 'Liza Tan', NULL, NULL,
  'Osmeña St., Brgy. 31, Cagayan de Oro City, Misamis Oriental 9000', TRUE, TRUE),
 ('Power Point Enterprises', 'Rico Villanueva', NULL, NULL,
  'Cagayan de Oro City', FALSE, TRUE)
ON CONFLICT (supplier_name) DO UPDATE
SET contact_person = EXCLUDED.contact_person, address = EXCLUDED.address,
    is_regular = EXCLUDED.is_regular, is_active = TRUE;

-- 7. Agreed prices for every active item (the two regular suppliers) --------
INSERT INTO supplier_items (supplier_id, item_id, agreed_price, valid_from)
SELECT s.id, i.id, 900 + ((i.id * 173) % 6000), DATE '2026-01-01'
FROM suppliers s CROSS JOIN items i
WHERE s.supplier_name = 'Ram-Line Resources, Inc.' AND i.is_active
ON CONFLICT (supplier_id, item_id, valid_from) DO UPDATE
SET agreed_price = EXCLUDED.agreed_price, valid_to = NULL;

INSERT INTO supplier_items (supplier_id, item_id, agreed_price, valid_from)
SELECT s.id, i.id, (900 + ((i.id * 173) % 6000)) * 1.07, DATE '2026-01-01'
FROM suppliers s CROSS JOIN items i
WHERE s.supplier_name = 'CLSABC Enterprises, Inc.' AND i.is_active
ON CONFLICT (supplier_id, item_id, valid_from) DO UPDATE
SET agreed_price = EXCLUDED.agreed_price, valid_to = NULL;

-- 8. Drivers and vehicles ---------------------------------------------------
INSERT INTO drivers (full_name, contact_no, license_no, is_active)
SELECT v.n, v.p, v.l, TRUE
FROM (VALUES ('Rodel M. Sanchez', '0917-204-3388', 'N01-24-118842'),
             ('Efren T. Dizon', '0918-337-2244', 'N02-24-773190'),
             ('Joel A. Abella', '0920-556-9012', 'N03-24-905517')) AS v(n, p, l)
WHERE NOT EXISTS (SELECT 1 FROM drivers d WHERE d.license_no = v.l);

INSERT INTO vehicles (plate_no, vehicle_type, is_active)
VALUES ('KAB 4521', 'Isuzu Elf 6-wheeler', TRUE),
       ('KAC 7788', 'Mitsubishi Canter 4-wheeler', TRUE),
       ('KAD 0912', 'Toyota Hilux', TRUE)
ON CONFLICT (plate_no) DO NOTHING;

COMMIT;

-- Nothing here creates notifications, requisitions, REFs, POs or transfers.
-- Check that no alert exists:
--   SELECT count(*) FROM notifications;
