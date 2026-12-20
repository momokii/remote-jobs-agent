-- Profiles per account, encrypted profile data, resume metadata.
CREATE TABLE profiles (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    criteria_json TEXT NOT NULL,
    profile_data_ciphertext TEXT NULL,
    llm_settings_json TEXT NOT NULL DEFAULT '{"enabled":false,"allow_profile_data":false,"ranking_enabled":false}',
    schedule_json TEXT NOT NULL DEFAULT '{"mode":"manual"}',
    delivery_json TEXT NOT NULL DEFAULT '{"in_app":true,"email_enabled":false,"webhook_enabled":false}',
    consent_version TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    archived_at TEXT NULL,
    UNIQUE (account_id, slug)
);
CREATE INDEX idx_profiles_account ON profiles(account_id, archived_at);

CREATE TABLE profile_resumes (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    storage_path TEXT NOT NULL,
    content_type TEXT NOT NULL CHECK (content_type IN (
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'text/plain'
    )),
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_profile_resumes_profile ON profile_resumes(profile_id);
