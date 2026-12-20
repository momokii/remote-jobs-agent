"""SQLite access, transactions, and ordered SQL migrations."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


class DatabaseError(RuntimeError):
    pass


def _split_sql(script: str) -> list[str]:
    statements: list[str] = []
    for chunk in script.split(";"):
        cleaned_lines = [line for line in chunk.splitlines() if not line.strip().startswith("--")]
        statement = "\n".join(cleaned_lines).strip()
        if statement:
            statements.append(statement)
    return statements


class Database:
    def __init__(self, path: str | Path, *, migrations_dir: Path | None = None) -> None:
        self.path = Path(path)
        self.migrations_dir = migrations_dir or MIGRATIONS_DIR
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with suppress(OSError):
            self.path.parent.chmod(0o700)

    def _configure(self, conn: sqlite3.Connection) -> None:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        self._configure(conn)
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        self._configure(conn)
        try:
            conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield conn
        except Exception:
            conn.execute("ROLLBACK")
            raise
        else:
            conn.execute("COMMIT")
        finally:
            conn.close()

    def migrate(self) -> list[str]:
        applied: list[str] = []
        with self.transaction(immediate=True) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                )
                """
            )
            existing = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for path in sorted(self.migrations_dir.glob("*.sql")):
                version = path.stem
                if version in existing:
                    continue
                statements = _split_sql(path.read_text(encoding="utf-8"))
                for statement in statements:
                    try:
                        conn.execute(statement)
                    except sqlite3.Error as exc:
                        raise DatabaseError(f"migration {version} failed: {exc}") from exc
                conn.execute(
                    "INSERT INTO schema_migrations(version, name, applied_at) "
                    "VALUES (?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
                    (version, path.name),
                )
                applied.append(version)
        with suppress(OSError):
            self.path.chmod(0o600)
        return applied

    def table_names(self) -> list[str]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        return [row["name"] for row in rows]

    @staticmethod
    def file_mode(path: str | Path) -> int:
        return os.stat(path).st_mode & 0o777
