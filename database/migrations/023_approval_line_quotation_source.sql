-- Keep the source quotation and delivery estimate with each selected approval line.
ALTER TABLE purchase_approval_items
    ADD COLUMN IF NOT EXISTS quotation_id INTEGER REFERENCES quotations(id);

ALTER TABLE purchase_approval_items
    ADD COLUMN IF NOT EXISTS lead_time_days INTEGER CHECK (lead_time_days IS NULL OR lead_time_days >= 0);
