"""High-confidence secret/host-leak scan for tracked repository files.

Run: uv run python scripts/secret_scan.py [paths...]
Exits non-zero when patterns are found; prints file, line, and pattern name
without echoing the matched secret.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("openai-like-key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("home-path", re.compile(r"/home/[A-Za-z0-9_-]+/")),
    (
        "cgnat-ip",
        re.compile(r"\b100\.(?:6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]{1,3}\.[0-9]{1,3}\b"),
    ),
)
SKIP_SUFFIXES = {".png", ".ico", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".woff2"}
HISTORY_PATTERNS: tuple[tuple[str, str], ...] = (
    ("private-key-block", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("github-token", r"gh[pousr]_[A-Za-z0-9]{20,}"),
    ("aws-access-key", r"AKIA[0-9A-Z]{16}"),
    ("openai-like-key", r"sk-[A-Za-z0-9]{20,}"),
    ("home-path", r"/home/[A-Za-z0-9_-]+/"),
    (
        "cgnat-ip",
        r"100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]{1,3}\.[0-9]{1,3}",
    ),
)
HISTORY_REGEX = "|".join(f"({pattern})" for _name, pattern in HISTORY_PATTERNS)


def scan_text(path: str, text: str) -> list[tuple[str, int, str]]:
    findings: list[tuple[str, int, str]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for name, pattern in PATTERNS:
            if pattern.search(line):
                findings.append((path, line_number, name))
    return findings


def tracked_files(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False
    )
    if result.returncode == 0:
        names = [item for item in result.stdout.decode("utf-8", "replace").split("\0") if item]
        return [root / name for name in names]
    return [
        path
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git" not in path.parts and "node_modules" not in path.parts
    ]


def scan_files(paths: list[Path], root: Path) -> list[tuple[str, int, str]]:
    findings: list[tuple[str, int, str]] = []
    for path in paths:
        if not path.is_file() or path.suffix.lower() in SKIP_SUFFIXES:
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:1024]:
            continue
        text = raw.decode("utf-8", errors="replace")
        rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)
        findings.extend(scan_text(rel, text))
    return findings


def scan_history(root: Path) -> list[tuple[str, int, str]]:
    """Scan all git history for high-confidence sensitive patterns."""
    if not (root / ".git").exists():
        return []
    findings: list[tuple[str, int, str]] = []
    seen: set[str] = set()
    for args in (
        ["git", "log", "--all", "--format=%H", "-G", HISTORY_REGEX, "--", "."],
        ["git", "log", "--all", "--format=%H", "--grep", HISTORY_REGEX, "--regexp-ignore-case"],
    ):
        result = subprocess.run(args, cwd=root, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            continue
        for sha in result.stdout.splitlines():
            sha = sha.strip()
            if sha and sha not in seen:
                seen.add(sha)
                findings.append((sha, 0, "history-sensitive-pattern"))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--history",
        action="store_true",
        help="Scan all git history commits instead of the working tree.",
    )
    parser.add_argument("paths", nargs="*", help="Explicit files (default: tracked files).")
    args = parser.parse_args(argv)
    root = Path.cwd()
    if args.history:
        findings = scan_history(root)
        for commit, _line, name in findings:
            print(f"history:{commit}: {name}")
        if findings:
            print(f"secret_scan --history: FAIL ({len(findings)} commit(s))", file=sys.stderr)
            return 1
        print("secret_scan --history: PASS")
        return 0
    paths = [Path(item) for item in args.paths] if args.paths else tracked_files(root)
    findings = scan_files(paths, root)
    for path, line, name in findings:
        print(f"{path}:{line}: {name}")
    if findings:
        print(f"secret_scan: FAIL ({len(findings)} finding(s))", file=sys.stderr)
        return 1
    print(f"secret_scan: PASS ({len(paths)} file(s) scanned)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
