-- How the buyer wants RFQ prices quoted: the VAT treatment and the EWT the buyer withholds.
-- Prices are always quoted VAT-exclusive; the RFQ asks suppliers to hold that basis.
ALTER TABLE rfqs
    ADD COLUMN IF NOT EXISTS vat_mode VARCHAR(20) NOT NULL DEFAULT 'standard'
        CHECK (vat_mode IN ('standard', 'zero_rated', 'exempt', 'export'));

ALTER TABLE rfqs
    ADD COLUMN IF NOT EXISTS ewt_rate NUMERIC(5,2) NOT NULL DEFAULT 0
        CHECK (ewt_rate >= 0 AND ewt_rate <= 10);
