-- Consent audit log and per-account retention settings.
CREATE TABLE consent_records (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    consent_type TEXT NOT NULL CHECK (consent_type IN (
        'terms', 'profile_storage', 'llm_profile_data', 'llm_drafting',
        'email_delivery', 'webhook_delivery'
    )),
    version TEXT NOT NULL,
    granted INTEGER NOT NULL CHECK (granted IN (0, 1)),
    event_at TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    recorded_at TEXT NOT NULL
);
CREATE INDEX idx_consent_records_account ON consent_records(account_id, consent_type, event_at);

CREATE TABLE retention_settings (
    account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    job_cache_days INTEGER NOT NULL DEFAULT 30 CHECK (job_cache_days BETWEEN 1 AND 365),
    llm_cache_days INTEGER NOT NULL DEFAULT 7 CHECK (llm_cache_days BETWEEN 0 AND 365),
    digest_days INTEGER NOT NULL DEFAULT 30 CHECK (digest_days BETWEEN 1 AND 365),
    delivery_outbox_days INTEGER NOT NULL DEFAULT 30 CHECK (delivery_outbox_days BETWEEN 1 AND 365),
    llm_usage_days INTEGER NOT NULL DEFAULT 90 CHECK (llm_usage_days BETWEEN 1 AND 365),
    security_log_days INTEGER NOT NULL DEFAULT 90 CHECK (security_log_days BETWEEN 1 AND 365),
    updated_at TEXT NOT NULL
);
