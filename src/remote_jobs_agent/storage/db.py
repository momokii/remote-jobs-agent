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
    """Split SQLite migration SQL on statement semicolons safely.

    Handles quoted strings/identifiers, line/block comments, and trigger
    BEGIN...END blocks (including nested CASE...END) without splitting.
    """
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    length = len(script)
    quote: str | None = None
    line_comment = False
    block_comment = False
    trigger_mode = False
    block_depth = 0
    statement_words: list[str] = []
    while i < length:
        char = script[i]
        nxt = script[i + 1] if i + 1 < length else ""
        if line_comment:
            if char == "\n":
                line_comment = False
                buf.append("\n")
            i += 1
            continue
        if block_comment:
            if char == "*" and nxt == "/":
                block_comment = False
                buf.append(" ")
                i += 2
            else:
                i += 1
            continue
        if quote is not None:
            buf.append(char)
            if quote == "]":
                if char == "]":
                    quote = None
            elif char == quote:
                if nxt == quote:
                    buf.append(nxt)
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if char == "-" and nxt == "-":
            line_comment = True
            i += 2
            continue
        if char == "/" and nxt == "*":
            block_comment = True
            i += 2
            continue
        if char in {"'", '"', "`"}:
            quote = char
            buf.append(char)
            i += 1
            continue
        if char == "[":
            quote = "]"
            buf.append(char)
            i += 1
            continue
        if char == ";" and block_depth == 0:
            statement = "".join(buf).strip()
            if statement:
                statements.append(statement)
            buf = []
            trigger_mode = False
            block_depth = 0
            statement_words = []
            i += 1
            continue
        if char.isalpha() or char == "_":
            j = i + 1
            while j < length and (script[j].isalnum() or script[j] == "_"):
                j += 1
            word = script[i:j]
            upper = word.upper()
            buf.append(word)
            statement_words.append(upper)
            if not trigger_mode:
                if (
                    statement_words[:2] == ["CREATE", "TRIGGER"]
                    or statement_words[:3]
                    in (["CREATE", "TEMP", "TRIGGER"], ["CREATE", "TEMPORARY", "TRIGGER"])
                ):
                    trigger_mode = True
            else:
                if upper in {"BEGIN", "CASE"}:
                    block_depth += 1
                elif upper == "END" and block_depth > 0:
                    lookahead = j
                    while lookahead < length and script[lookahead].isspace():
                        lookahead += 1
                    next_char = script[lookahead] if lookahead < length else ""
                    if next_char in {";", ",", ")", ""}:
                        block_depth -= 1
            i = j
            continue
        buf.append(char)
        i += 1
    statement = "".join(buf).strip()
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
            migration_paths = sorted(self.migrations_dir.glob("*.sql"))
            known = {path.stem for path in migration_paths}
            unknown = existing - known
            if unknown:
                raise DatabaseError(
                    "database schema is newer than this application: "
                    + ", ".join(sorted(unknown))
                )
            for path in migration_paths:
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
