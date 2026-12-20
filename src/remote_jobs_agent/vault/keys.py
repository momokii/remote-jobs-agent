"""Master key handling and wrapped per-account data keys."""

from __future__ import annotations

import os
import secrets
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from remote_jobs_agent.errors import AppError
from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault.crypto import (
    decrypt_field_token,
    decrypt_raw,
    encode_key_b64,
    encrypt_field_token,
    encrypt_raw,
    parse_key_b64,
    validate_key_bytes,
)
from remote_jobs_agent.vault.errors import VaultConfigError, VaultDecryptError

KEY_CHECK_KEY = "key_check"
KEY_CHECK_PLAINTEXT = b"rja-vault-check-v1"
KEY_CHECK_AAD = b"vault:key_check:v1"
ENV_KEY_NAME = "RJA_DATA_KEY"


@dataclass(frozen=True)
class MasterKeyInfo:
    key: bytes
    source: str


def _key_file(data_dir: Path) -> Path:
    return data_dir / ".master.key"


def resolve_master_key(data_dir: str | Path) -> MasterKeyInfo:
    data_path = Path(data_dir)
    env_value = os.environ.get(ENV_KEY_NAME)
    if env_value:
        return MasterKeyInfo(key=parse_key_b64(env_value), source="env")

    path = _key_file(data_path)
    if path.exists():
        mode = path.stat().st_mode & 0o777
        if mode & 0o077:
            raise VaultConfigError(
                f"vault key file permissions are too open ({oct(mode)}); run chmod 600"
            )
        try:
            return MasterKeyInfo(key=parse_key_b64(path.read_text(encoding="utf-8")), source="file")
        except OSError as exc:
            raise VaultConfigError("cannot read vault key file") from exc

    data_path.mkdir(parents=True, exist_ok=True)
    with suppress(OSError):
        data_path.chmod(0o700)
    key = secrets.token_bytes(32)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return resolve_master_key(data_path)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(encode_key_b64(key) + "\n")
    with suppress(OSError):
        path.chmod(0o600)
    return MasterKeyInfo(key=key, source="file")


def wrap_account_key(master_key: bytes, account_id: str, account_key: bytes) -> str:
    import base64

    aad = f"vault:account_key:v1:{account_id}".encode()
    raw = encrypt_raw(validate_key_bytes(master_key), validate_key_bytes(account_key), aad)
    return base64.b64encode(raw).decode("ascii")


def unwrap_account_key(master_key: bytes, account_id: str, wrapped: str) -> bytes:
    import base64

    aad = f"vault:account_key:v1:{account_id}".encode()
    try:
        blob = base64.b64decode(wrapped, validate=True)
    except Exception as exc:
        raise VaultDecryptError("vault data cannot be decrypted") from exc
    key = decrypt_raw(validate_key_bytes(master_key), blob, aad)
    if len(key) != 32:
        raise VaultDecryptError("vault data cannot be decrypted")
    return key


def init_or_verify_key_check(db: Database, master_key: bytes) -> None:
    key = validate_key_bytes(master_key)
    with db.transaction(immediate=True) as conn:
        row = conn.execute(
            "SELECT value FROM vault_meta WHERE key = ?", (KEY_CHECK_KEY,)
        ).fetchone()
        if row is None:
            token = encrypt_field_token(key, KEY_CHECK_PLAINTEXT, KEY_CHECK_AAD)
            conn.execute(
                "INSERT INTO vault_meta(key, value) VALUES (?, ?)",
                (KEY_CHECK_KEY, token),
            )
            return
        try:
            plaintext = decrypt_field_token(key, row["value"], KEY_CHECK_AAD)
        except VaultDecryptError as exc:
            raise VaultConfigError("vault master key does not match existing data") from exc
        if plaintext != KEY_CHECK_PLAINTEXT:
            raise VaultConfigError("vault master key does not match existing data")


def _ensure_tables(db: Database) -> None:
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1 FROM vault_meta LIMIT 1").fetchone()
    except Exception as exc:
        raise AppError("vault tables are not migrated") from exc
