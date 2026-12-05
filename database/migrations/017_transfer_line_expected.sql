-- 017: one TS line is measured against what it was meant to deliver.
--
-- The Diff and the Variance on a TS/AR compare received against the RF total, so the
-- second delivery of a backorder (1 unit against a request of 5) used to read -4 and
-- "Yes (-4 pcs)" even though the line was complete. Each TS line now snapshots the
-- quantity the RF line still needed when the TS was prepared; totals for earlier
-- deliveries are not deducted twice.
--
-- Run once on an existing database:
--   psql -U postgres -d inventory_db -v ON_ERROR_STOP=1 -f database/migrations/017_transfer_line_expected.sql

BEGIN;

ALTER TABLE transfer_slip_items
    ADD COLUMN IF NOT EXISTS qty_needed INTEGER;

-- Existing lines: requested total minus what earlier deliveries brought in (the
-- units accepted on this TS's own AR are part of qty_delivered, so add them back).
UPDATE transfer_slip_items ti
SET qty_needed = GREATEST(
        COALESCE(x.qty_requested, ti.qty_released)
        - COALESCE((SELECT SUM(ari.qty_received)
                    FROM acknowledgment_receipt_items ari
                    JOIN transfer_slip_items previous_ti ON previous_ti.id = ari.ts_item_id
                    JOIN transfer_slips previous_ts ON previous_ts.id = previous_ti.ts_id
                    JOIN transfer_slips current_ts ON current_ts.id = ti.ts_id
                    WHERE previous_ti.rf_item_id = ti.rf_item_id
                      AND (COALESCE(previous_ts.released_at, previous_ts.created_at)
                           < COALESCE(current_ts.released_at, current_ts.created_at)
                           OR (COALESCE(previous_ts.released_at, previous_ts.created_at)
                               = COALESCE(current_ts.released_at, current_ts.created_at)
                               AND previous_ts.id < current_ts.id))), 0),
        ti.qty_released)
FROM requisition_items x
WHERE x.id = ti.rf_item_id AND ti.qty_needed IS NULL;

-- A historical shortage was resolved automatically when a later delivery completed
-- its RF line. Apply the same rule to old AR variance records.
UPDATE acknowledgment_receipt_items ari
SET variance_resolved_at = CURRENT_TIMESTAMP
FROM transfer_slip_items ti
JOIN requisition_items ri ON ri.id = ti.rf_item_id
WHERE ti.id = ari.ts_item_id
  AND ari.qty_received < COALESCE(ti.qty_needed, ari.qty_expected)
  AND ari.variance_resolved_at IS NULL
  AND ri.qty_delivered >= ri.qty_requested;

COMMIT;
