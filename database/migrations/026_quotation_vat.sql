-- The supplier states the VAT treatment on its quotation; the buyer only asks for a price basis.
-- Existing quotations were recorded under a single RFQ-wide mode, so they start at standard.
ALTER TABLE quotations
    ADD COLUMN IF NOT EXISTS vat_mode VARCHAR(20) NOT NULL DEFAULT 'standard'
        CHECK (vat_mode IN ('standard', 'zero_rated', 'exempt', 'export'));
