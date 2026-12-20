-- Review state, encrypted drafts, append-only tracker events.
CREATE TABLE profile_job_state (
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN (
        'new', 'saved', 'skipped', 'needs_user_input', 'draft_preview',
        'ready_for_manual_action', 'user_reported_applied'
    )),
    unread INTEGER NOT NULL DEFAULT 1 CHECK (unread IN (0, 1)),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (profile_id, job_id)
);
CREATE INDEX idx_profile_job_state_account ON profile_job_state(account_id, profile_id);
CREATE INDEX idx_profile_job_state_status ON profile_job_state(account_id, status);

CREATE TABLE draft_packets (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    generated_by TEXT NOT NULL CHECK (generated_by IN ('deterministic', 'llm')),
    review_required INTEGER NOT NULL DEFAULT 1 CHECK (review_required IN (0, 1)),
    content_ciphertext TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_draft_packets_account ON draft_packets(account_id, profile_id, job_id, created_at);

CREATE TABLE tracker_events (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    job_id TEXT NULL REFERENCES jobs(job_id) ON DELETE SET NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('status_changed', 'draft_preview', 'status_note')),
    status_before TEXT NULL,
    status_after TEXT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX idx_tracker_events_account ON tracker_events(account_id, profile_id, created_at);
CREATE INDEX idx_tracker_events_job ON tracker_events(job_id);
