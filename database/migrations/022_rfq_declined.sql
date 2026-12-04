-- 022: a supplier can answer an RFQ by saying they will not quote.
-- Until now a supplier with nothing to offer stayed "waiting" forever, because a reply needed at least one priced line.
--
--   psql -U postgres -d inventory_db -v ON_ERROR_STOP=1 -f database/migrations/022_rfq_declined.sql

ALTER TABLE rfq_suppliers ADD COLUMN IF NOT EXISTS declined_at TIMESTAMPTZ;
