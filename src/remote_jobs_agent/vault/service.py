"""VaultService facade: encryption at rest and local secret store."""

from __future__ import annotations

import os
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path

from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault import keys as key_helpers
from remote_jobs_agent.vault import secrets as secret_helpers
from remote_jobs_agent.vault.crypto import (
    MAX_FILE_BYTES,
    decrypt_field_token,
    encrypt_field_token,
    open_file_bytes,
    seal_file_bytes,
    validate_key_bytes,
)
from remote_jobs_agent.vault.errors import VaultConfigError

_PURPOSE_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
_SECRET_PURPOSE = "secret"


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class VaultService:
    def __init__(
        self,
        db: Database,
        data_dir: str | Path,
        *,
        master_key: bytes | None = None,
    ) -> None:
        self.db = db
        self.data_dir = Path(data_dir)
        if master_key is not None:
            self.master_key = validate_key_bytes(master_key)
            self.key_source = "explicit"
            key_helpers._ensure_tables(self.db)
            key_helpers.init_or_verify_key_check(self.db, self.master_key)
        else:
            info = key_helpers.resolve_master_key(self.data_dir)
            self.master_key = info.key
            self.key_source = info.source
            key_helpers._ensure_tables(self.db)
            try:
                key_helpers.init_or_verify_key_check(self.db, self.master_key)
            except VaultConfigError:
                pending = key_helpers._key_file(self.data_dir).with_name(".master.key.new")
                recovered = False
                if self.key_source == "file" and pending.exists():
                    try:
                        pending_key = key_helpers.parse_key_b64(pending.read_text(encoding="utf-8"))
                        key_helpers.init_or_verify_key_check(self.db, pending_key)
                        os.chmod(pending, 0o600)
                        os.replace(pending, key_helpers._key_file(self.data_dir))
                        self.master_key = pending_key
                        recovered = True
                    except Exception:
                        recovered = False
                if not recovered:
                    raise
            else:
                # Clean up an unused pending key left by an interrupted rotation before DB commit.
                if self.key_source == "file":
                    pending = key_helpers._key_file(self.data_dir).with_name(".master.key.new")
                    if pending.exists():
                        pending.unlink(missing_ok=True)

    @staticmethod
    def _validate_purpose(purpose: str) -> str:
        if not isinstance(purpose, str) or not _PURPOSE_RE.fullmatch(purpose):
            raise VaultConfigError("invalid vault purpose")
        return purpose

    def _ensure_account_key(self, account_id: str) -> bytes:
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT wrapped_key FROM account_keys WHERE account_id = ?", (account_id,)
            ).fetchone()
            if row is not None:
                return key_helpers.unwrap_account_key(
                    self.master_key, account_id, row["wrapped_key"]
                )
            account_key = secrets.token_bytes(32)
            wrapped = key_helpers.wrap_account_key(self.master_key, account_id, account_key)
            now = _now()
            conn.execute(
                "INSERT INTO account_keys(account_id, wrapped_key, created_at, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (account_id, wrapped, now, now),
            )
            return account_key

    def _account_key(self, account_id: str) -> bytes:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT wrapped_key FROM account_keys WHERE account_id = ?", (account_id,)
            ).fetchone()
        if row is None:
            return self._ensure_account_key(account_id)
        return key_helpers.unwrap_account_key(self.master_key, account_id, row["wrapped_key"])

    def ensure_account_key(self, account_id: str) -> None:
        self._ensure_account_key(account_id)

    @staticmethod
    def _field_aad(account_id: str, purpose: str, record_id: str) -> bytes:
        return f"v1|{account_id}|{purpose}|{record_id}".encode()

    @staticmethod
    def _file_aad(account_id: str, purpose: str, record_id: str) -> bytes:
        return f"v1|file|{account_id}|{purpose}|{record_id}".encode()

    def encrypt_field(self, account_id: str, purpose: str, record_id: str, plaintext: str) -> str:
        self._validate_purpose(purpose)
        if not isinstance(record_id, str) or not record_id:
            raise VaultConfigError("invalid vault record id")
        account_key = self._account_key(account_id)
        aad = self._field_aad(account_id, purpose, record_id)
        return encrypt_field_token(account_key, plaintext.encode("utf-8"), aad)

    def decrypt_field(self, account_id: str, purpose: str, record_id: str, token: str) -> str:
        self._validate_purpose(purpose)
        account_key = self._account_key(account_id)
        aad = self._field_aad(account_id, purpose, record_id)
        return decrypt_field_token(account_key, token, aad).decode("utf-8")

    def seal_bytes(self, account_id: str, purpose: str, record_id: str, data: bytes) -> bytes:
        self._validate_purpose(purpose)
        if len(data) > MAX_FILE_BYTES:
            raise VaultConfigError("file exceeds vault size limit")
        account_key = self._account_key(account_id)
        aad = self._file_aad(account_id, purpose, record_id)
        return seal_file_bytes(account_key, data, aad)

    def open_bytes(self, account_id: str, purpose: str, record_id: str, data: bytes) -> bytes:
        self._validate_purpose(purpose)
        account_key = self._account_key(account_id)
        aad = self._file_aad(account_id, purpose, record_id)
        return open_file_bytes(account_key, data, aad)

    def set_secret(self, account_id: str, name: str, value: str) -> None:
        secret_helpers.validate_secret_name(name)
        ciphertext = self.encrypt_field(account_id, _SECRET_PURPOSE, name, value)
        with self.db.transaction(immediate=True) as conn:
            secret_helpers.upsert_secret(conn, account_id, name, ciphertext, _now())

    def get_secret(self, account_id: str, name: str, *, env_var: str | None = None) -> str | None:
        secret_helpers.validate_secret_name(name)
        with self.db.connect() as conn:
            ciphertext = secret_helpers.fetch_secret_ciphertext(conn, account_id, name)
        if ciphertext is not None:
            return self.decrypt_field(account_id, _SECRET_PURPOSE, name, ciphertext)
        if env_var:
            env_value = os.environ.get(env_var)
            if env_value:
                return env_value
        return None

    def has_secret(self, account_id: str, name: str) -> bool:
        secret_helpers.validate_secret_name(name)
        with self.db.connect() as conn:
            return secret_helpers.fetch_secret_ciphertext(conn, account_id, name) is not None

    def list_secret_names(self, account_id: str) -> list[str]:
        with self.db.connect() as conn:
            return secret_helpers.list_secret_names(conn, account_id)

    def delete_secret(self, account_id: str, name: str) -> None:
        with self.db.transaction(immediate=True) as conn:
            secret_helpers.delete_secret(conn, account_id, name)

    def delete_account_data(self, account_id: str) -> None:
        with self.db.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM account_secrets WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM account_keys WHERE account_id = ?", (account_id,))

    def check_master_key(self) -> bool:
        """Verify the runtime master key can decrypt the stored key check."""
        try:
            with self.db.connect() as conn:
                row = conn.execute(
                    "SELECT value FROM vault_meta WHERE key = ?",
                    (key_helpers.KEY_CHECK_KEY,),
                ).fetchone()
            if row is None:
                return False
            plaintext = decrypt_field_token(
                self.master_key, row["value"], key_helpers.KEY_CHECK_AAD
            )
            return plaintext == key_helpers.KEY_CHECK_PLAINTEXT
        except Exception:
            return False

    def rotate_master_key(self, new_master_key: bytes) -> int:
        new_key = validate_key_bytes(new_master_key)
        pending_path = key_helpers._key_file(self.data_dir).with_name(".master.key.new")
        if self.key_source == "file":
            pending_path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(pending_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(key_helpers.encode_key_b64(new_key) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(pending_path, 0o600)
            except Exception:
                pending_path.unlink(missing_ok=True)
                raise
        try:
            with self.db.transaction(immediate=True) as conn:
                rows = conn.execute(
                    "SELECT account_id, wrapped_key FROM account_keys ORDER BY account_id"
                ).fetchall()
                rewrapped: list[tuple[str, str, str]] = []
                for row in rows:
                    account_key = key_helpers.unwrap_account_key(
                        self.master_key, row["account_id"], row["wrapped_key"]
                    )
                    rewrapped.append(
                        (
                            key_helpers.wrap_account_key(
                                new_key, row["account_id"], account_key
                            ),
                            row["account_id"],
                            _now(),
                        )
                    )
                for wrapped, account_id, now in rewrapped:
                    conn.execute(
                        "UPDATE account_keys SET wrapped_key = ?, updated_at = ? "
                        "WHERE account_id = ?",
                        (wrapped, now, account_id),
                    )
                key_check = encrypt_field_token(
                    new_key, key_helpers.KEY_CHECK_PLAINTEXT, key_helpers.KEY_CHECK_AAD
                )
                conn.execute(
                    "INSERT INTO vault_meta(key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key_helpers.KEY_CHECK_KEY, key_check),
                )
        except Exception:
            if self.key_source == "file":
                pending_path.unlink(missing_ok=True)
            raise
        self.master_key = new_key
        if self.key_source == "file":
            # DB now uses new_key; pending file lets next startup recover if this
            # rename fails/crashes before replacing .master.key.
            os.replace(pending_path, key_helpers._key_file(self.data_dir))
            try:
                dir_fd = os.open(self.data_dir, os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError:
                pass
        return len(rewrapped)
