-- A REF line can be raised outside the two automatic reasons (below ROP or a waiting RF shortage).
-- "manual" covers an item the warehouse manager decides to replenish even though it is not low.
ALTER TABLE replenishment_items
    DROP CONSTRAINT IF EXISTS replenishment_items_reason_check;

ALTER TABLE replenishment_items
    ADD CONSTRAINT replenishment_items_reason_check
    CHECK (reason IN ('shortage', 'below_rop', 'manual'));
