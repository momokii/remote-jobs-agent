"""Ops helper drills (backup/restore) without external services."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load_script(name: str):
    path = REPO / "scripts" / name
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_backup_restore_drill_roundtrip_and_tamper_detection(env, owner) -> None:
    profiles = env.services.profiles
    profile = profiles.create_profile(owner.id, name="Drill")
    profiles.set_profile_data(owner.id, profile.id, {"full_name": "Drill Candidate"})
    profiles.upload_resume(
        owner.id,
        profile.id,
        filename="resume.pdf",
        content_type="application/pdf",
        data=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\nDrill resume",
    )
    script = _load_script("backup_restore_drill.py")
    report = script.run_drill(env.settings.data_dir)
    assert report["status"] == "ok"
    assert report["decrypted_records"] == 1
    assert report["tamper_detected"] is True
    assert script.main(["--data-dir", str(env.settings.data_dir)]) == 0


def test_backup_restore_drill_requires_database(tmp_path: Path) -> None:
    script = _load_script("backup_restore_drill.py")
    with pytest.raises(FileNotFoundError):
        script.run_drill(tmp_path / "missing")


def test_backup_restore_drill_requires_encrypted_record(env, owner) -> None:
    script = _load_script("backup_restore_drill.py")
    with pytest.raises(RuntimeError, match="no encrypted resume"):
        script.run_drill(env.settings.data_dir)


def test_secret_scan_detects_high_confidence_patterns_without_echoing(
    tmp_path: Path, capsys
) -> None:
    script = _load_script("secret_scan.py")
    private_key = "-----BEGIN " + "PRIVATE KEY-----\nMIIB\n-----END PRIVATE KEY-----\n"
    token = "ghp_" + "A" * 36
    leaked = tmp_path / "leaked.txt"
    leaked.write_text(
        private_key
        + "home=/home/"
        + "exampleuser/app ip=100.100."
        + "10.20 token="
        + token
        + "\n",
        encoding="utf-8",
    )
    clean = tmp_path / "clean.md"
    clean.write_text("Use <repo> and <base-url> with placeholders.\n", encoding="utf-8")
    findings = script.scan_files([leaked, clean], tmp_path)
    names = {name for _path, _line, name in findings}
    assert {"private-key-block", "github-token", "home-path", "cgnat-ip"}.issubset(names)
    assert script.main([str(leaked)]) == 1
    output = capsys.readouterr()
    assert token not in output.out and "PRIVATE KEY" not in output.out
    assert script.main([str(clean)]) == 0


def test_secret_scan_history_detects_removed_leak(tmp_path: Path) -> None:
    import subprocess

    script = _load_script("secret_scan.py")
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    leaked = "path=/home/" + "leakuser/app ip=100." + "100.10.20\n"
    (repo / "docs.md").write_text(leaked, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "add leaked file"], cwd=repo, check=True)
    (repo / "docs.md").write_text("clean file\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "clean file"], cwd=repo, check=True)
    findings = script.scan_history(repo)
    assert findings
    assert all(name == "history-sensitive-pattern" for _sha, _line, name in findings)


def test_verify_wheel_reports_missing_assets(tmp_path: Path) -> None:
    import tarfile
    import zipfile

    script = _load_script("verify_wheel.py")
    dist = tmp_path / "dist"
    dist.mkdir()
    with zipfile.ZipFile(dist / "fake-0.1.0-py3-none-any.whl", "w") as wheel:
        wheel.writestr("fake-0.1.0.dist-info/METADATA", "Name: fake\nVersion: 0.1.0\n")
    with tarfile.open(dist / "fake-0.1.0.tar.gz", "w:gz"):
        pass
    errors = script.verify(dist)
    assert errors
    assert any("license" in item.lower() for item in errors)
