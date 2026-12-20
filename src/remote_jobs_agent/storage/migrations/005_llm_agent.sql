-- LLM usage metadata and encrypted cache.
CREATE TABLE llm_usage (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    run_id TEXT NULL,
    purpose TEXT NOT NULL CHECK (purpose IN ('plan', 'explain', 'draft')),
    model TEXT NOT NULL CHECK (model = 'deepseek-v4.1-flash'),
    prompt_tokens INTEGER NULL,
    completion_tokens INTEGER NULL,
    cached INTEGER NOT NULL DEFAULT 0 CHECK (cached IN (0, 1)),
    success INTEGER NOT NULL CHECK (success IN (0, 1)),
    error_code TEXT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_llm_usage_account ON llm_usage(account_id, created_at);
CREATE INDEX idx_llm_usage_run ON llm_usage(run_id);

CREATE TABLE llm_cache (
    cache_key TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK (purpose IN ('explain', 'plan')),
    response_ciphertext TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX idx_llm_cache_account_expires ON llm_cache(account_id, expires_at);
