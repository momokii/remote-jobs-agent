-- Sources, scans, jobs, and per-profile matches.
CREATE TABLE scan_runs (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    trigger TEXT NOT NULL CHECK (trigger IN ('manual', 'schedule')),
    requested_profile_ids_json TEXT NOT NULL,
    as_of TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'partial', 'failed')),
    started_at TEXT NOT NULL,
    finished_at TEXT NULL,
    warnings_json TEXT NOT NULL DEFAULT '[]',
    error_code TEXT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_scan_runs_account ON scan_runs(account_id, created_at);

CREATE TABLE scan_run_profiles (
    run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    query_source TEXT NOT NULL CHECK (query_source IN ('deterministic', 'llm')),
    stats_json TEXT NOT NULL DEFAULT '{}',
    warnings_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL,
    PRIMARY KEY (run_id, profile_id)
);
CREATE INDEX idx_scan_run_profiles_account ON scan_run_profiles(account_id, profile_id);

CREATE TABLE scan_fetches (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    source TEXT NOT NULL CHECK (source IN ('freehire', 'zeroghostjobs')),
    query_hash TEXT NOT NULL,
    query_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('succeeded', 'failed', 'rate_limited', 'skipped_cache')),
    http_status INTEGER NULL,
    source_meta_json TEXT NOT NULL DEFAULT '{}',
    warnings_json TEXT NOT NULL DEFAULT '[]',
    rate_limit_json TEXT NOT NULL DEFAULT '{}',
    error_code TEXT NULL,
    fetched_at TEXT NOT NULL,
    duration_ms INTEGER NULL,
    UNIQUE (run_id, source, query_hash)
);
CREATE INDEX idx_scan_fetches_account ON scan_fetches(account_id, source, fetched_at);

CREATE TABLE jobs (
    job_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT NULL,
    remote_flag INTEGER NULL,
    posted_at TEXT NULL,
    age_days INTEGER NULL,
    url TEXT NULL,
    apply_url TEXT NULL,
    link_kind TEXT NOT NULL,
    source_type TEXT NOT NULL,
    skills_json TEXT NOT NULL DEFAULT '[]',
    seniority TEXT NULL,
    salary_json TEXT NULL,
    remote_confidence TEXT NOT NULL DEFAULT 'unknown',
    caveats_json TEXT NOT NULL DEFAULT '[]',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    UNIQUE (source, source_id)
);
CREATE INDEX idx_jobs_updated ON jobs(updated_at);

CREATE TABLE profile_matches (
    run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    rank INTEGER NOT NULL,
    flags_json TEXT NOT NULL DEFAULT '[]',
    matched_skills_json TEXT NOT NULL DEFAULT '[]',
    matched_titles_json TEXT NOT NULL DEFAULT '[]',
    llm_fit TEXT NULL CHECK (llm_fit IN ('strong', 'possible', 'weak') OR llm_fit IS NULL),
    llm_relevance INTEGER NULL CHECK (
        llm_relevance IS NULL OR (llm_relevance BETWEEN 0 AND 100)
    ),
    llm_summary TEXT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (run_id, profile_id, job_id)
);
CREATE INDEX idx_profile_matches_account ON profile_matches(account_id, profile_id, run_id);
CREATE INDEX idx_profile_matches_job ON profile_matches(profile_id, job_id);

CREATE TABLE source_query_cache (
    cache_key TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    query_json TEXT NOT NULL,
    response_body TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX idx_source_query_cache_expires ON source_query_cache(expires_at);
