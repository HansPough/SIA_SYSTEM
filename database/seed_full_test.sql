-- FULL TEST DATA: every item at both locations, with complete inventory settings,
-- suppliers and agreed prices.
--
-- Load into an EMPTY test database after schema.sql, seed_items.sql and seed_users.sql:
--
--   createdb -U postgres inventory_test
--   psql -U postgres -d inventory_test -v ON_ERROR_STOP=1 -f database/schema.sql
--   psql -U postgres -d inventory_test -v ON_ERROR_STOP=1 -f database/seed_items.sql
--   psql -U postgres -d inventory_test -v ON_ERROR_STOP=1 -f database/seed_users.sql
--   psql -U postgres -d inventory_test -v ON_ERROR_STOP=1 -f database/seed_full_test.sql
--   (set DATABASE_URL in .env to inventory_test, then)
--   python scripts/seed_alerts.py
--
-- What it creates:
--   * warehouse and shop stock for EVERY active item (416 items x 2 locations);
--   * ROP, max level, lead time and rack for every item at every location;
--   * opening stock-ledger rows, so every stock card has a history;
--   * three suppliers, with agreed prices for all items from the two regular ones.
--
-- Some items are deliberately low so the alert screens have something to show:
--   * ~1 in 23 warehouse items sits at 3 units (below its ROP);
--   * ~1 in 17 shop items is at 0, ~1 in 6 is at 1-3 (below its ROP).
--
-- Run it on a TEST database only: it overwrites stock, reservations and settings.
-- Safe to run again on that test database: every insert upserts. Demo passwords: changeme.

BEGIN;

-- 1. Warehouse stock: every active item, a few deliberately below ROP ---------
INSERT INTO stock_balances (item_id, location_id, on_hand, reserved)
SELECT i.id, l.id,
       CASE WHEN i.id % 23 = 0 THEN 3 ELSE 10 + ((i.id * 7) % 31) END,
       0
FROM items i CROSS JOIN locations l
WHERE l.loc_type = 'warehouse' AND i.is_active
ON CONFLICT (item_id, location_id) DO UPDATE
SET on_hand = EXCLUDED.on_hand, reserved = 0, updated_at = now();

-- 2. Shop stock: every active item, some below ROP ----------------------------
INSERT INTO stock_balances (item_id, location_id, on_hand, reserved)
SELECT i.id, l.id,
       CASE WHEN i.id % 17 = 0 THEN 0
            WHEN i.id % 6 = 0 THEN 1 + (i.id % 3)
            ELSE 7 + ((i.id * 3) % 9) END,
       0
FROM items i CROSS JOIN locations l
WHERE l.loc_type = 'shop' AND i.is_active
ON CONFLICT (item_id, location_id) DO UPDATE
SET on_hand = EXCLUDED.on_hand, reserved = 0, updated_at = now();

-- 3. Warehouse settings: ROP, max level, lead time and rack ------------------
INSERT INTO item_location_settings
       (item_id, location_id, rop, max_level, lead_time_days, rack)
SELECT i.id, l.id,
       3 + ((i.id * 5) % 7)                                 AS rop,
       3 + ((i.id * 5) % 7) + 10 + ((i.id * 13) % 21)       AS max_level,
       2 + ((i.id * 3) % 10)                                AS lead_time_days,
       'Rack ' || chr(65 + (i.id % 8)) || ' - Row ' || (1 + (i.id % 5)) AS rack
FROM items i CROSS JOIN locations l
WHERE l.loc_type = 'warehouse' AND i.is_active
ON CONFLICT (item_id, location_id) DO UPDATE
SET rop = EXCLUDED.rop, max_level = EXCLUDED.max_level,
    lead_time_days = EXCLUDED.lead_time_days, rack = EXCLUDED.rack,
    updated_at = now();

-- 4. Shop settings: a lower ROP and a shelf, same lead time ------------------
INSERT INTO item_location_settings
       (item_id, location_id, rop, max_level, lead_time_days, rack)
SELECT i.id, l.id,
       2 + ((i.id * 3) % 5)                                 AS rop,
       2 + ((i.id * 3) % 5) + 5 + ((i.id * 3) % 11)         AS max_level,
       2 + ((i.id * 3) % 10)                                AS lead_time_days,
       'Shelf ' || (1 + (i.id % 6)) || ' - ' || chr(65 + (i.id % 4)) AS rack
FROM items i CROSS JOIN locations l
WHERE l.loc_type = 'shop' AND i.is_active
ON CONFLICT (item_id, location_id) DO UPDATE
SET rop = EXCLUDED.rop, max_level = EXCLUDED.max_level,
    lead_time_days = EXCLUDED.lead_time_days, rack = EXCLUDED.rack,
    updated_at = now();

-- 5. Opening ledger rows (zero balances have no movement to record) ----------
INSERT INTO stock_ledger
       (item_id, location_id, movement_type, qty_change, balance_after, remarks)
SELECT b.item_id, b.location_id, 'opening', b.on_hand, b.on_hand, 'Full test seed opening'
FROM stock_balances b
JOIN locations l ON l.id = b.location_id
WHERE l.loc_type IN ('warehouse', 'shop')
  AND b.on_hand > 0
  AND NOT EXISTS (
      SELECT 1 FROM stock_ledger sl
      WHERE sl.item_id = b.item_id AND sl.location_id = b.location_id
        AND sl.remarks = 'Full test seed opening');

-- 6. Suppliers ---------------------------------------------------------------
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
SET contact_person = EXCLUDED.contact_person, email = EXCLUDED.email,
    phone = EXCLUDED.phone, address = EXCLUDED.address,
    is_regular = EXCLUDED.is_regular, is_active = TRUE;

-- 7. Agreed prices for every active item, from the two regular suppliers -----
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

COMMIT;

-- Check the totals after loading:
--   SELECT (SELECT count(*) FROM stock_balances)        AS balances,
--          (SELECT count(*) FROM item_location_settings) AS settings,
--          (SELECT count(*) FROM stock_ledger)          AS ledger,
--          (SELECT count(*) FROM suppliers)             AS suppliers,
--          (SELECT count(*) FROM supplier_items)        AS agreed_prices;
