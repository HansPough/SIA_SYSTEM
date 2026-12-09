-- Suppliers are now asked to quote either with VAT already included in the price or without it.
-- The buyer's EWT withholding is no longer part of the RFQ terms.
ALTER TABLE rfqs
    ADD COLUMN IF NOT EXISTS price_basis VARCHAR(10) NOT NULL DEFAULT 'exclusive'
        CHECK (price_basis IN ('exclusive', 'inclusive'));

ALTER TABLE rfqs
    DROP COLUMN IF EXISTS ewt_rate;
