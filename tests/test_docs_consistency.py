"""Keep current documentation aligned with implemented code."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

from remote_jobs_agent.models import Flag

REPO = Path(__file__).resolve().parents[1]
CURRENT_DOCS = (
    "README.md",
    "docs/README.md",
    "docs/CONTEXT.md",
    "docs/architecture.md",
    "docs/user-flow.md",
    "docs/operations.md",
    "docs/brand.md",
    "docs/live-smoke.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "spec/capability-map.md",
    "AGENTS.md",
)
ENV_VAR_RE = re.compile(
    r"\b(?:RJA_[A-Z0-9_]+|OPENCODE_GO_[A-Z0-9_]+|REMOTE_JOBS_AGENT_[A-Z0-9_]+)\b"
)
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def _text(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def test_readme_documents_every_config_env_var_and_flag() -> None:
    readme = _text("README.md")
    envs: set[str] = set()
    for path in (REPO / "src" / "remote_jobs_agent").rglob("*.py"):
        envs.update(ENV_VAR_RE.findall(path.read_text(encoding="utf-8")))
    missing_envs = sorted(env for env in envs if env not in readme)
    assert missing_envs == [], f"env vars missing from README: {missing_envs}"
    missing_flags = [flag.value for flag in Flag if f"`{flag.value}`" not in readme]
    assert missing_flags == [], f"flags missing from README: {missing_flags}"


def test_readme_migration_count_matches_repository() -> None:
    migrations = list((REPO / "src/remote_jobs_agent/storage/migrations").glob("*.sql"))
    readme = _text("README.md")
    assert f"{len(migrations)} ordered SQL migrations" in readme
    assert "9 ordered migrations" not in readme.lower()


def test_current_docs_do_not_mark_specs_proposed_and_links_resolve() -> None:
    markdown_files = [
        *(REPO / rel for rel in CURRENT_DOCS),
        *(REPO / "spec").glob("*.md"),
        REPO / "tasks/plan.md",
        *(REPO / "docs").rglob("*.md"),
    ]
    for path in sorted(set(markdown_files)):
        rel = path.relative_to(REPO).as_posix()
        text = path.read_text(encoding="utf-8")
        for href in LINK_RE.findall(text):
            if href.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = unquote(href.split("#", 1)[0])
            if not target:
                continue
            resolved = (path.parent / target).resolve()
            assert resolved.exists(), (rel, href)
    for spec in (REPO / "spec").glob("SPEC-*.md"):
        assert "Proposed — awaiting human review" not in spec.read_text(encoding="utf-8"), spec.name


def test_historical_snapshots_are_marked() -> None:
    for folder in ("docs/research", "docs/plans", "docs/audits"):
        for path in (REPO / folder).glob("*.md"):
            head = "\n".join(path.read_text(encoding="utf-8").splitlines()[:6])
            assert "Historical snapshot" in head, path.name


def test_license_file_and_readme_agree() -> None:
    license_text = (REPO / "LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License")
    assert "Permission is hereby granted, free of charge" in license_text
    readme = _text("README.md")
    assert "## License" in readme
    assert "MIT License" in readme
    assert "No open-source license has been added yet" not in readme


def test_readme_documents_architecture_e2e_and_public_files() -> None:
    readme = _text("README.md")
    assert readme.count("```mermaid") >= 2
    for token in (
        "Architecture at a glance",
        "E2E test matrix",
        "tools/browser-audit/e2e.mjs",
        "tools/browser-audit/audit.mjs",
        "scripts/browser_fixture_server.py",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "MIT License",
    ):
        assert token in readme, token
    for rel in ("CONTRIBUTING.md", "SECURITY.md", "LICENSE"):
        assert (REPO / rel).is_file(), rel


def test_pyproject_version_and_license_match_package_and_readme() -> None:
    import tomllib

    data = tomllib.loads(_text("pyproject.toml"))
    project = data["project"]
    from remote_jobs_agent import __version__

    assert project["version"] == __version__
    assert project["license"] == "MIT"
    assert project.get("license-files") == ["LICENSE"]
    assert project["urls"]["Repository"] == "https://github.com/momokii/remote-jobs-agent"
    assert (REPO / "LICENSE").is_file()
    assert "MIT License" in _text("README.md")
