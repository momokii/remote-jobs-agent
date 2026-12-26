"""Verify built wheel/sdist metadata and required package data (offline).

Usage:
    uv build --out-dir /tmp/rja-dist
    uv run python scripts/verify_wheel.py --dist-dir /tmp/rja-dist
"""

from __future__ import annotations

import argparse
import sys
import tarfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOURCE_MIGRATIONS = REPO / "src" / "remote_jobs_agent" / "storage" / "migrations"


def verify(dist_dir: Path) -> list[str]:
    wheels = sorted(dist_dir.glob("*.whl"))
    sdists = sorted(dist_dir.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise RuntimeError(f"expected one wheel and one sdist in {dist_dir}")
    errors: list[str] = []
    expected_migrations = len(list(SOURCE_MIGRATIONS.glob("*.sql")))
    with zipfile.ZipFile(wheels[0]) as archive:
        names = archive.namelist()
        metadata_name = next((n for n in names if n.endswith(".dist-info/METADATA")), None)
        if metadata_name is None:
            raise RuntimeError("wheel has no METADATA")
        metadata = archive.read(metadata_name).decode("utf-8", errors="replace")
        if "License-Expression: MIT" not in metadata and "\nLicense: MIT" not in metadata:
            errors.append("wheel metadata does not declare the MIT license")
        if "Name: remote-jobs-agent" not in metadata or "Version: " not in metadata:
            errors.append("wheel metadata missing name/version")
        if not any(n.endswith("/web/templates/base.html") for n in names):
            errors.append("wheel missing web templates")
        if not any("/web/static/css/app.css" in n for n in names):
            errors.append("wheel missing web static assets")
        migrations = [n for n in names if "/storage/migrations/" in n and n.endswith(".sql")]
        if len(migrations) != expected_migrations:
            errors.append(
                f"wheel should contain {expected_migrations} migrations, found {len(migrations)}"
            )
        if "LICENSE" not in names and not any(n.endswith("/LICENSE") for n in names):
            errors.append("wheel missing LICENSE")
    with tarfile.open(sdists[0], "r:gz") as archive:
        sdist_names = archive.getnames()
        if not any(name.endswith("/LICENSE") for name in sdist_names):
            errors.append("sdist missing LICENSE")
        if not any(name.endswith("/pyproject.toml") for name in sdist_names):
            errors.append("sdist missing pyproject.toml")
        if len([n for n in sdist_names if "/storage/migrations/" in n and n.endswith(".sql")]) != (
            expected_migrations
        ):
            errors.append("sdist migration count mismatch")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", default="/tmp/rja-dist")
    args = parser.parse_args(argv)
    try:
        errors = verify(Path(args.dist_dir))
    except (RuntimeError, OSError, zipfile.BadZipFile, tarfile.TarError) as exc:
        print(f"verify_wheel: FAIL: {exc}", file=sys.stderr)
        return 1
    if errors:
        for error in errors:
            print(f"verify_wheel: FAIL: {error}", file=sys.stderr)
        return 1
    print("verify_wheel: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
