"""Secret row storage helpers (values are already encrypted)."""

from __future__ import annotations

import re
import sqlite3

from remote_jobs_agent.vault.errors import VaultSecretError

_SECRET_NAME_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")


def validate_secret_name(name: str) -> str:
    if not isinstance(name, str) or not _SECRET_NAME_RE.fullmatch(name):
        raise VaultSecretError("invalid secret name")
    return name


def upsert_secret(
    conn: sqlite3.Connection,
    account_id: str,
    name: str,
    ciphertext: str,
    now: str,
) -> None:
    validate_secret_name(name)
    conn.execute(
        """
        INSERT INTO account_secrets(account_id, name, value_ciphertext, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(account_id, name) DO UPDATE SET
            value_ciphertext = excluded.value_ciphertext,
            updated_at = excluded.updated_at
        """,
        (account_id, name, ciphertext, now),
    )


def fetch_secret_ciphertext(conn: sqlite3.Connection, account_id: str, name: str) -> str | None:
    validate_secret_name(name)
    row = conn.execute(
        "SELECT value_ciphertext FROM account_secrets WHERE account_id = ? AND name = ?",
        (account_id, name),
    ).fetchone()
    return None if row is None else row["value_ciphertext"]


def delete_secret(conn: sqlite3.Connection, account_id: str, name: str) -> None:
    validate_secret_name(name)
    conn.execute(
        "DELETE FROM account_secrets WHERE account_id = ? AND name = ?",
        (account_id, name),
    )


def list_secret_names(conn: sqlite3.Connection, account_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM account_secrets WHERE account_id = ? ORDER BY name",
        (account_id,),
    ).fetchall()
    return [row["name"] for row in rows]
