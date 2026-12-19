"""CLI entry point placeholder for V0 scaffold.

Implementation lands in the follow-up tasks (`tasks/plan.md` T2-T7).
"""

from __future__ import annotations

import argparse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remote-jobs-agent",
        description="Dry-run remote job sourcing and application drafts (no submissions).",
    )
    parser.add_argument("--version", action="version", version="remote-jobs-agent 0.1.0")
    return parser


def main() -> int:
    parser = build_parser()
    parser.parse_args()
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
