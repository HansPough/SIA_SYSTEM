-- 018: a newer reply from the same supplier replaces their older line for that item.
--
-- When a second RFQ round asks a supplier about an item they already quoted, both
-- prices used to be offered on Choose suppliers, so a stale round-1 price could win
-- as "cheapest". A line re-quoted in a later round is now marked superseded and is no
-- longer offered. Lines for items the supplier did not re-quote stay valid.
--
-- Run once on an existing database:
--   psql -U postgres -d inventory_db -v ON_ERROR_STOP=1 -f database/migrations/018_quotation_supersede.sql

BEGIN;

ALTER TABLE quotation_items
    ADD COLUMN IF NOT EXISTS superseded_at TIMESTAMPTZ;

-- Normalize replies created before superseded_at existed: only the latest reply
-- for a supplier and REF line is eligible.
UPDATE quotation_items older
SET superseded_at = CURRENT_TIMESTAMP
FROM quotations old_q
JOIN rfqs old_rfq ON old_rfq.id = old_q.rfq_id
WHERE old_q.id = older.quotation_id
  AND older.superseded_at IS NULL
  AND EXISTS (
      SELECT 1
      FROM quotation_items newer
      JOIN quotations new_q ON new_q.id = newer.quotation_id
      JOIN rfqs new_rfq ON new_rfq.id = new_q.rfq_id
      WHERE newer.replenishment_item_id = older.replenishment_item_id
        AND newer.superseded_at IS NULL
        AND new_q.supplier_id = old_q.supplier_id
        AND new_rfq.ref_id = old_rfq.ref_id
        AND new_q.id > old_q.id
  );

-- Keep only affected quotation totals in sync with the lines that remain live.
UPDATE quotations q
SET total_amount = COALESCE(
    (SELECT SUM(qi.qty_offered * qi.unit_price)
     FROM quotation_items qi
     WHERE qi.quotation_id = q.id AND qi.superseded_at IS NULL), 0)
WHERE EXISTS (
    SELECT 1 FROM quotation_items qi
    WHERE qi.quotation_id = q.id AND qi.superseded_at IS NOT NULL
);

COMMIT;
