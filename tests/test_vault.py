"""Vault encryption at rest and secret store tests."""

from __future__ import annotations

import secrets
from pathlib import Path

import pytest

from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault import (
    VaultConfigError,
    VaultDecryptError,
    VaultSecretError,
    VaultService,
)


def _db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "app.sqlite3")
    db.migrate()
    return db


def test_field_and_file_roundtrip_and_context_binding(tmp_path: Path) -> None:
    db = _db(tmp_path)
    vault = VaultService(db, tmp_path, master_key=secrets.token_bytes(32))
    token = vault.encrypt_field("acct-a", "profile.sensitive", "profile-1", "hello-ünicode")
    assert token.startswith("v1:")
    assert "hello" not in token
    assert vault.decrypt_field("acct-a", "profile.sensitive", "profile-1", token) == "hello-ünicode"

    with pytest.raises(VaultDecryptError):
        vault.decrypt_field("acct-b", "profile.sensitive", "profile-1", token)
    with pytest.raises(VaultDecryptError):
        vault.decrypt_field("acct-a", "profile.sensitive", "profile-2", token)
    with pytest.raises(VaultDecryptError):
        vault.decrypt_field("acct-a", "other.purpose", "profile-1", token)
    tampered = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    with pytest.raises(VaultDecryptError):
        vault.decrypt_field("acct-a", "profile.sensitive", "profile-1", tampered)

    sealed = vault.seal_bytes("acct-a", "profile.resume", "resume-1", b"%PDF-1.4 data")
    assert sealed.startswith(b"RJA1")
    assert vault.open_bytes("acct-a", "profile.resume", "resume-1", sealed) == b"%PDF-1.4 data"
    with pytest.raises(VaultDecryptError):
        vault.open_bytes("acct-b", "profile.resume", "resume-1", sealed)


def test_nonce_differs_and_invalid_purpose_rejected(tmp_path: Path) -> None:
    db = _db(tmp_path)
    vault = VaultService(db, tmp_path, master_key=secrets.token_bytes(32))
    first = vault.encrypt_field("acct-a", "profile.sensitive", "p1", "same")
    second = vault.encrypt_field("acct-a", "profile.sensitive", "p1", "same")
    assert first != second
    with pytest.raises(VaultConfigError):
        vault.encrypt_field("acct-a", "Bad Purpose", "p1", "x")
    with pytest.raises(VaultConfigError):
        vault.encrypt_field("acct-a", "profile.sensitive", "", "x")


def test_file_size_limit(tmp_path: Path) -> None:
    db = _db(tmp_path)
    vault = VaultService(db, tmp_path, master_key=secrets.token_bytes(32))
    assert (
        vault.open_bytes(
            "acct-a",
            "profile.resume",
            "r",
            vault.seal_bytes("acct-a", "profile.resume", "r", b""),
        )
        == b""
    )
    with pytest.raises(VaultConfigError):
        vault.seal_bytes("acct-a", "profile.resume", "r", b"x" * (10 * 1024 * 1024 + 1))


def test_secret_store_env_fallback_and_no_plaintext(tmp_path: Path, monkeypatch) -> None:
    db = _db(tmp_path)
    vault = VaultService(db, tmp_path, master_key=secrets.token_bytes(32))
    vault.set_secret("acct-a", "llm.api_key", "super-secret-value")
    assert vault.get_secret("acct-a", "llm.api_key") == "super-secret-value"
    assert vault.has_secret("acct-a", "llm.api_key")
    assert vault.list_secret_names("acct-a") == ["llm.api_key"]
    assert vault.get_secret("acct-a", "missing", env_var="TEST_LLM_KEY") is None
    monkeypatch.setenv("TEST_LLM_KEY", "env-secret")
    assert vault.get_secret("acct-a", "missing", env_var="TEST_LLM_KEY") == "env-secret"
    with db.connect() as conn:
        row = conn.execute("SELECT value_ciphertext FROM account_secrets").fetchone()
        assert "super-secret-value" not in row["value_ciphertext"]
    assert vault.get_secret("acct-b", "llm.api_key") is None
    vault.delete_secret("acct-a", "llm.api_key")
    assert not vault.has_secret("acct-a", "llm.api_key")
    with pytest.raises(VaultSecretError):
        vault.get_secret("acct-a", "INVALID NAME")


def test_delete_account_data_and_rotation(tmp_path: Path) -> None:
    db = _db(tmp_path)
    old_key = secrets.token_bytes(32)
    vault = VaultService(db, tmp_path, master_key=old_key)
    vault.set_secret("acct-a", "llm.api_key", "secret-a")
    vault.set_secret("acct-b", "llm.api_key", "secret-b")
    token_a = vault.encrypt_field("acct-a", "profile.sensitive", "p1", "data-a")
    new_key = secrets.token_bytes(32)
    assert vault.rotate_master_key(new_key) == 2
    assert vault.decrypt_field("acct-a", "profile.sensitive", "p1", token_a) == "data-a"
    assert vault.get_secret("acct-b", "llm.api_key") == "secret-b"

    old_vault = vault if False else None
    assert old_vault is None
    with pytest.raises(VaultConfigError):
        VaultService(db, tmp_path, master_key=old_key)

    vault.delete_account_data("acct-a")
    assert vault.get_secret("acct-a", "llm.api_key") is None
    assert vault.get_secret("acct-b", "llm.api_key") == "secret-b"


def test_master_key_resolution_and_key_file_permissions(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("RJA_DATA_KEY", raising=False)
    db = _db(tmp_path)
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    vault = VaultService(db, data_dir)
    key_file = data_dir / ".master.key"
    assert key_file.stat().st_mode & 0o777 == 0o600
    assert vault.get_secret("acct-a", "missing") is None
    key_file.chmod(0o644)
    with pytest.raises(VaultConfigError):
        VaultService(db, data_dir)

    env_key = key_file.read_text(encoding="utf-8").strip()
    monkeypatch.setenv("RJA_DATA_KEY", env_key)
    vault2 = VaultService(db, data_dir)
    assert vault2.key_source == "env"
    # Wrong explicit key must fail key check.
    with pytest.raises(VaultConfigError):
        VaultService(db, data_dir, master_key=secrets.token_bytes(32))


def test_cli_rotate_master_key_persists_file_key_and_restart_decrypts(
    tmp_path, monkeypatch
) -> None:
    import base64

    from remote_jobs_agent.cli import main
    from remote_jobs_agent.vault.keys import encode_key_b64

    monkeypatch.delenv("RJA_DATA_KEY", raising=False)
    db = _db(tmp_path)
    vault = VaultService(db, tmp_path)
    vault.set_secret("acct-a", "llm.api_key", "rotated-secret")
    token = vault.encrypt_field("acct-a", "profile.sensitive", "p1", "rotated-data")
    new_key = secrets.token_bytes(32)
    key_file = tmp_path / "new.key"
    key_file.write_text(encode_key_b64(new_key), encoding="utf-8")
    key_file.chmod(0o600)
    exit_code = main(
        ["rotate-master-key", "--data-dir", str(tmp_path), "--new-key-file", str(key_file)]
    )
    assert exit_code == 0
    reloaded = VaultService(Database(tmp_path / "app.sqlite3"), tmp_path)
    assert reloaded.master_key == new_key
    assert reloaded.get_secret("acct-a", "llm.api_key") == "rotated-secret"
    assert reloaded.decrypt_field("acct-a", "profile.sensitive", "p1", token) == "rotated-data"
    assert base64.b64decode(key_file.read_text().strip())


def test_vault_recovers_pending_key_after_interrupted_rotation(tmp_path, monkeypatch) -> None:
    import os

    from remote_jobs_agent.vault.keys import encode_key_b64

    monkeypatch.delenv("RJA_DATA_KEY", raising=False)
    db = _db(tmp_path)
    vault = VaultService(db, tmp_path)
    vault.set_secret("acct-a", "llm.api_key", "pending-secret")
    new_key = secrets.token_bytes(32)
    pending = tmp_path / ".master.key.new"
    pending.write_text(encode_key_b64(new_key), encoding="utf-8")
    pending.chmod(0o600)
    # Simulate DB already re-wrapped to new_key but .master.key still old.
    key_helpers_rotate = vault.rotate_master_key
    real_replace = os.replace

    def fail_final_replace(src, dst):
        if str(dst).endswith("/.master.key") and str(src).endswith("/.master.key.new"):
            raise OSError("simulated crash before key rename")
        return real_replace(src, dst)
    # monkeypatch global os.replace used in vault service and key helpers
    monkeypatch.setattr(os, "replace", fail_final_replace)
    with pytest.raises(OSError):
        key_helpers_rotate(new_key)
    assert pending.exists()
    monkeypatch.setattr(os, "replace", real_replace)
    recovered = VaultService(Database(tmp_path / "app.sqlite3"), tmp_path)
    assert recovered.master_key == new_key
    assert recovered.get_secret("acct-a", "llm.api_key") == "pending-secret"
