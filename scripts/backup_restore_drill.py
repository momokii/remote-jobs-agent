"""Backup/restore drill: SQLite online backup, fresh-dir restore, decrypt and tamper checks.

Usage:
    uv run python scripts/backup_restore_drill.py --data-dir <data-dir>

Uses file-based master key (.master.key); never prints secret material, exits
non-zero on any mismatch, and removes its temporary work directory in finally.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any

from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault import VaultConfigError, VaultService


def _decrypt_one(db: Database, vault: VaultService) -> int:
    with db.connect() as conn:
        resume = conn.execute(
            "SELECT account_id, id, storage_path FROM profile_resumes ORDER BY created_at LIMIT 1"
        ).fetchone()
        if resume is not None:
            path = Path(resume["storage_path"])
            candidate = path if path.is_absolute() else vault.data_dir / path
            if not candidate.is_file():
                raise RuntimeError("backup resume file is missing during restore drill")
            vault.open_bytes(
                resume["account_id"],
                "profile.resume",
                resume["id"],
                candidate.read_bytes(),
            )
            return 1
        profile = conn.execute(
            "SELECT account_id, id, profile_data_ciphertext FROM profiles "
            "WHERE profile_data_ciphertext IS NOT NULL ORDER BY created_at LIMIT 1"
        ).fetchone()
        if profile is not None:
            vault.decrypt_field(
                profile["account_id"],
                "profile.sensitive",
                profile["id"],
                profile["profile_data_ciphertext"],
            )
            return 1
        draft = conn.execute(
            "SELECT account_id, id, content_ciphertext FROM draft_packets "
            "WHERE content_ciphertext IS NOT NULL ORDER BY created_at LIMIT 1"
        ).fetchone()
        if draft is not None:
            vault.decrypt_field(
                draft["account_id"], "draft.content", draft["id"], draft["content_ciphertext"]
            )
            return 1
    return 0


def _remove_work_root(work_root: Path) -> None:
    """Strictly remove the temporary drill directory; fail loudly if it remains."""
    if not work_root.exists():
        return
    try:
        shutil.rmtree(work_root)
    except OSError:
        for path in sorted(work_root.rglob("*"), reverse=True):
            with contextlib.suppress(OSError):
                os.chmod(path, 0o700 if path.is_dir() else 0o600)
        shutil.rmtree(work_root)
    if work_root.exists():
        raise RuntimeError(f"failed to clean drill temp directory: {work_root}")


def run_drill(data_dir: str | Path) -> dict[str, Any]:
    source = Path(data_dir)
    db_source = source / "app.sqlite3"
    key_source = source / ".master.key"
    if not db_source.is_file():
        raise FileNotFoundError(f"missing database: {db_source}")
    if not key_source.is_file():
        raise RuntimeError("drill requires file-based .master.key (RJA_DATA_KEY is separate)")
    work_root = Path(tempfile.mkdtemp(prefix="rja-drill-"))
    try:
        backup = work_root / "backup"
        restore = work_root / "restore"
        tampered = work_root / "tampered"
        backup.mkdir(mode=0o700)
        # Online SQLite backup API captures WAL-consistent pages without sqlite3 CLI.
        src = sqlite3.connect(db_source)
        try:
            dest = sqlite3.connect(backup / "app.sqlite3")
            try:
                src.backup(dest)
            finally:
                dest.close()
        finally:
            src.close()
        shutil.copy2(key_source, backup / ".master.key")
        os.chmod(backup / ".master.key", 0o600)
        if (source / "accounts").is_dir():
            shutil.copytree(source / "accounts", backup / "accounts")
        shutil.copytree(backup, restore)
        os.chmod(restore / ".master.key", 0o600)
        restored_db = Database(restore / "app.sqlite3")
        applied = restored_db.migrate()
        restored_vault = VaultService(restored_db, restore)
        if not restored_vault.check_master_key():
            raise RuntimeError("restored vault key check failed")
        decrypted = _decrypt_one(restored_db, restored_vault)
        if decrypted < 1:
            raise RuntimeError(
                "no encrypted resume/profile/draft found to verify restore decryption"
            )

        shutil.copytree(backup, tampered)
        tampered_key = bytearray(base64.b64decode((tampered / ".master.key").read_text().strip()))
        tampered_key[0] ^= 0xFF
        (tampered / ".master.key").write_text(base64.b64encode(bytes(tampered_key)).decode() + "\n")
        os.chmod(tampered / ".master.key", 0o600)
        tamper_detected = False
        try:
            tampered_vault = VaultService(Database(tampered / "app.sqlite3"), tampered)
            if not tampered_vault.check_master_key():
                tamper_detected = True
        except VaultConfigError:
            tamper_detected = True
        if not tamper_detected:
            raise RuntimeError("tampered key was not detected")
        return {
            "status": "ok",
            "db_backup_bytes": (backup / "app.sqlite3").stat().st_size,
            "migrations_applied": applied,
            "decrypted_records": decrypted,
            "tamper_detected": True,
        }
    finally:
        _remove_work_root(work_root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default="data", help="Existing data directory to drill.")
    args = parser.parse_args(argv)
    try:
        report = run_drill(args.data_dir)
    except Exception as exc:
        print(f"backup_restore_drill: FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    print("backup_restore_drill: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
