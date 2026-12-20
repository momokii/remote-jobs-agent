-- Schedule state, delivery channels, digests, and outbox.
CREATE TABLE schedule_state (
    profile_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    next_run_at TEXT NULL,
    last_scheduled_at TEXT NULL,
    last_run_id TEXT NULL REFERENCES scan_runs(id) ON DELETE SET NULL,
    last_status TEXT NULL CHECK (
        last_status IN ('succeeded', 'partial', 'failed') OR last_status IS NULL
    ),
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_schedule_state_next_run ON schedule_state(next_run_at);

CREATE TABLE scheduler_locks (
    lock_name TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    acquired_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE delivery_channels (
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('email', 'webhook')),
    enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
    config_ciphertext TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (account_id, kind)
);

CREATE TABLE digests (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE,
    trigger TEXT NOT NULL CHECK (trigger IN ('manual', 'schedule')),
    content_text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (profile_id, run_id)
);
CREATE INDEX idx_digests_account ON digests(account_id, profile_id, created_at);

CREATE TABLE delivery_outbox (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE,
    digest_id TEXT NOT NULL REFERENCES digests(id) ON DELETE CASCADE,
    channel_kind TEXT NOT NULL CHECK (channel_kind IN ('email', 'webhook')),
    payload_ciphertext TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'sent', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TEXT NULL,
    last_error_code TEXT NULL,
    created_at TEXT NOT NULL,
    sent_at TEXT NULL,
    UNIQUE (profile_id, run_id, channel_kind)
);
CREATE INDEX idx_delivery_outbox_due ON delivery_outbox(status, next_attempt_at);
