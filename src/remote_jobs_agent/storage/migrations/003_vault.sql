-- Vault: wrapped per-account keys, encrypted secrets, key check metadata.
CREATE TABLE account_keys (
    account_id TEXT PRIMARY KEY,
    wrapped_key TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE account_secrets (
    account_id TEXT NOT NULL,
    name TEXT NOT NULL,
    value_ciphertext TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (account_id, name)
);

CREATE TABLE vault_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
