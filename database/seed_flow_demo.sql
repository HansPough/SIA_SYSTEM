-- FLOW DEMO: a clean starting point for walking the proposed 7-sheet flowchart.
--
-- Load AFTER schema.sql, seed_items.sql, seed_users.sql and seed_forms_demo.sql.
-- It uses one existing item (TIR-0016) and leaves exactly one active shop alert;
-- the warehouse shortage and all later documents are created by the demo itself.
--
--   createdb -U postgres inventory_flow
--   psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database/schema.sql
--   psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database/seed_items.sql
--   psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database/seed_users.sql
--   psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database/seed_forms_demo.sql
--   psql -U postgres -d inventory_flow -v ON_ERROR_STOP=1 -f database/seed_flow_demo.sql
--
-- Demo accounts (password changeme):
--   hans@gmail.com owner · mark@gmail.com warehouse manager · louie@gmail.com warehouse staff
--   shann@gmail.com shop manager · francis@gmail.com shop staff
--
-- This script is meant for a CLEAN demo database. It resets the stock ledger for
-- TIR-0016 and the active shop alert for that item so the walkthrough is reproducible.

BEGIN;

-- Guard: this is a starting-point seed, not a reset script. If any document already
-- exists, stop instead of mixing the demo with real/demo transactions.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM requisitions LIMIT 1) THEN
        RAISE EXCEPTION 'seed_flow_demo needs a clean database (no requisitions yet)';
    END IF;
END $$;

-- 1. The one demo item: shop 6 on hand / ROP 12 (low); warehouse 12 / ROP 20 (short by 6).
UPDATE item_location_settings s
SET rop = 12, max_level = 40, lead_time_days = 7, rack = 'Shelf 2 - A', updated_at = now()
FROM items i, locations l
WHERE s.item_id = i.id AND s.location_id = l.id
  AND i.item_code = 'TIR-0016' AND l.code = 'SHOP';

INSERT INTO item_location_settings (item_id, location_id, rop, max_level, lead_time_days, rack)
SELECT i.id, l.id, 12, 40, 7, 'Shelf 2 - A'
FROM items i, locations l
WHERE i.item_code = 'TIR-0016' AND l.code = 'SHOP'
ON CONFLICT (item_id, location_id) DO UPDATE
SET rop = EXCLUDED.rop, max_level = EXCLUDED.max_level,
    lead_time_days = EXCLUDED.lead_time_days, rack = EXCLUDED.rack, updated_at = now();

UPDATE item_location_settings s
SET rop = 20, max_level = 60, lead_time_days = 10, rack = 'Rack B - Row 3', updated_at = now()
FROM items i, locations l
WHERE s.item_id = i.id AND s.location_id = l.id
  AND i.item_code = 'TIR-0016' AND l.code = 'WH';

INSERT INTO item_location_settings (item_id, location_id, rop, max_level, lead_time_days, rack)
SELECT i.id, l.id, 20, 60, 10, 'Rack B - Row 3'
FROM items i, locations l
WHERE i.item_code = 'TIR-0016' AND l.code = 'WH'
ON CONFLICT (item_id, location_id) DO UPDATE
SET rop = EXCLUDED.rop, max_level = EXCLUDED.max_level,
    lead_time_days = EXCLUDED.lead_time_days, rack = EXCLUDED.rack, updated_at = now();

-- 2. Opening balances (stock must be reserved = 0 on a clean demo).
INSERT INTO stock_balances (item_id, location_id, on_hand, reserved)
SELECT i.id, l.id, 6, 0
FROM items i, locations l
WHERE i.item_code = 'TIR-0016' AND l.code = 'SHOP'
ON CONFLICT (item_id, location_id) DO UPDATE
SET on_hand = 6, reserved = 0, updated_at = now();

INSERT INTO stock_balances (item_id, location_id, on_hand, reserved)
SELECT i.id, l.id, 12, 0
FROM items i, locations l
WHERE i.item_code = 'TIR-0016' AND l.code = 'WH'
ON CONFLICT (item_id, location_id) DO UPDATE
SET on_hand = 12, reserved = 0, updated_at = now();

-- 3. Rebuild the opening ledger for this item so the stock card matches the demo.
DELETE FROM stock_ledger
WHERE item_id = (SELECT id FROM items WHERE item_code = 'TIR-0016');

INSERT INTO stock_ledger
       (item_id, location_id, movement_type, qty_change, balance_after, remarks)
SELECT b.item_id, b.location_id, 'opening', b.on_hand, b.on_hand, 'Flow demo opening'
FROM stock_balances b
JOIN items i ON i.id = b.item_id
JOIN locations l ON l.id = b.location_id
WHERE i.item_code = 'TIR-0016' AND l.code IN ('SHOP', 'WH') AND b.on_hand > 0;

-- 4. Exactly one active shop alert for TIR-0016.
DELETE FROM notification_items
WHERE item_id = (SELECT id FROM items WHERE item_code = 'TIR-0016')
  AND notification_id IN (
      SELECT n.id FROM notifications n
      JOIN locations l ON l.id = n.location_id
      WHERE n.notif_type = 'low_stock' AND n.status = 'active' AND l.code = 'SHOP');

DELETE FROM notifications n
WHERE n.notif_type = 'low_stock' AND n.status = 'active'
  AND n.location_id = (SELECT id FROM locations WHERE code = 'SHOP')
  AND NOT EXISTS (SELECT 1 FROM notification_items ni WHERE ni.notification_id = n.id);

INSERT INTO notifications (notif_type, location_id, status)
SELECT 'low_stock', l.id, 'active'
FROM locations l
WHERE l.code = 'SHOP'
  AND NOT EXISTS (
      SELECT 1 FROM notifications n
      WHERE n.notif_type = 'low_stock' AND n.location_id = l.id AND n.status = 'active');

INSERT INTO notification_items
       (notification_id, item_id, current_qty, rop, suggested_qty, reason)
SELECT n.id, i.id, 6, 12, 24, 'below_rop'
FROM notifications n
JOIN locations l ON l.id = n.location_id
JOIN items i ON i.item_code = 'TIR-0016'
WHERE n.notif_type = 'low_stock' AND n.status = 'active' AND l.code = 'SHOP'
  AND NOT EXISTS (
      SELECT 1 FROM notification_items ni
      WHERE ni.notification_id = n.id AND ni.item_id = i.id);

COMMIT;

-- Expected starting point:
--   TIR-0016  SHOP 6 / ROP 12   → one active low_stock alert, suggested 24
--   TIR-0016  WH  12 / ROP 20
--   No RF, REF, RFQ, PO, RM, DR, TS or AR should exist.
