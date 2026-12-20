-- Optional fallback warning code stored with deterministic draft packets.
ALTER TABLE draft_packets ADD COLUMN warning_code TEXT NULL;
