"""Migration parser/upgrade guards and resume content validation tests."""

from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path

import pytest

from remote_jobs_agent.errors import ValidationError
from remote_jobs_agent.storage.db import Database, DatabaseError, _split_sql

MIGRATIONS = Path(__file__).resolve().parents[1] / "src/remote_jobs_agent/storage/migrations"


def test_split_sql_handles_quotes_comments_and_triggers() -> None:
    script = """
-- comment; with semicolon
CREATE TABLE t (v TEXT);
INSERT INTO t(v) VALUES ('a;b');
/* block; comment */
CREATE TRIGGER tr AFTER INSERT ON t BEGIN
  UPDATE t SET v = 'x;y' WHERE rowid = NEW.rowid;
  UPDATE t SET end='z' WHERE rowid = NEW.rowid;
  INSERT INTO audit(msg) VALUES ('done;');
END;
INSERT INTO t(v) VALUES ("q;q");
"""
    statements = _split_sql(script)
    assert len(statements) == 4
    assert statements[0].startswith("CREATE TABLE t")
    assert statements[1].endswith("'a;b')")
    assert statements[2].strip().startswith("CREATE TRIGGER")
    assert statements[2].strip().endswith("END")
    assert "INSERT INTO audit" in statements[2]
    assert "end='z'" in statements[2]
    assert statements[3].endswith('"q;q")')


def test_migrate_executes_trigger_and_quoted_semicolon_migration(tmp_path: Path) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "001_test.sql").write_text(
        """
-- comment; ignored
CREATE TABLE t (v TEXT);
CREATE TABLE audit (msg TEXT);
CREATE TRIGGER tr AFTER INSERT ON t BEGIN
  INSERT INTO audit(msg) VALUES ('seen;' || NEW.v);
END;
INSERT INTO t(v) VALUES ('a;b');
""",
        encoding="utf-8",
    )
    (migrations / "002_second.sql").write_text("CREATE TABLE other (id INTEGER);")
    db = Database(tmp_path / "app.sqlite3", migrations_dir=migrations)
    assert db.migrate() == ["001_test", "002_second"]
    with db.connect() as conn:
        rows = conn.execute("SELECT msg FROM audit").fetchall()
        assert [row["msg"] for row in rows] == ["seen;a;b"]
        assert conn.execute("SELECT v FROM t").fetchone()["v"] == "a;b"


def test_migrate_rejects_schema_newer_than_code(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.sqlite3")
    db.migrate()
    with db.transaction(immediate=True) as conn:
        conn.execute(
            "INSERT INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
            ("999_future", "999_future.sql", "2026-12-26T00:00:00Z"),
        )
    with pytest.raises(DatabaseError, match="newer"):
        db.migrate()


def test_upgrade_from_009_to_current_preserves_data(tmp_path: Path) -> None:
    old_migrations = tmp_path / "old_migrations"
    old_migrations.mkdir()
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.stem <= "009_privacy_data":
            shutil.copy(path, old_migrations / path.name)
    db_path = tmp_path / "app.sqlite3"
    old_db = Database(db_path, migrations_dir=old_migrations)
    old_db.migrate()
    with old_db.transaction(immediate=True) as conn:
        conn.execute("INSERT INTO app_meta(key, value) VALUES ('kept', 'yes')")
    current = Database(db_path)
    assert current.migrate() == ["010_draft_warning"]
    with current.connect() as conn:
        kept = conn.execute("SELECT value FROM app_meta WHERE key = 'kept'").fetchone()
        assert kept["value"] == "yes"
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(draft_packets)")}
        assert "warning_code" in columns


def _docx_bytes(
    *,
    include_document: bool = True,
    extra_entries: list[tuple[str, bytes]] | None = None,
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("_rels/.rels", "<Relationships/>")
        if include_document:
            zf.writestr("word/document.xml", "<w:document/>")
        for name, data in extra_entries or []:
            zf.writestr(name, data)
    return buffer.getvalue()


def test_upload_resume_validates_pdf_structure(env, owner) -> None:
    profiles = env.services.profiles
    profile = profiles.create_profile(owner.id, name="Backend")
    valid = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    profiles.upload_resume(
        owner.id, profile.id, filename="resume.pdf", content_type="application/pdf", data=valid
    )
    with pytest.raises(ValidationError, match="valid PDF"):
        profiles.upload_resume(
            owner.id,
            profile.id,
            filename="truncated.pdf",
            content_type="application/pdf",
            data=valid[:-20],
        )


def test_upload_resume_validates_docx_zip_members_and_limits(env, owner) -> None:
    profiles = env.services.profiles
    profile = profiles.create_profile(owner.id, name="Backend")
    docx_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    profiles.upload_resume(
        owner.id,
        profile.id,
        filename="resume.docx",
        content_type=docx_type,
        data=_docx_bytes(),
    )
    for bad in (
        _docx_bytes(include_document=False),
        _docx_bytes(extra_entries=[("../evil.xml", "<x/>")]),
        _docx_bytes(extra_entries=[("word/huge.bin", b"0" * (31 * 1024 * 1024))]),
    ):
        with pytest.raises(ValidationError, match="valid DOCX"):
            profiles.upload_resume(
                owner.id,
                profile.id,
                filename="bad.docx",
                content_type=docx_type,
                data=bad,
            )
    with pytest.raises(ValidationError, match="valid DOCX"):
        profiles.upload_resume(
            owner.id,
            profile.id,
            filename="fake.docx",
            content_type=docx_type,
            data=b"PK\x03\x04not-a-zip",
        )
