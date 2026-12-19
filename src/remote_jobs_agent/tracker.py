"""Append-only local JSONL tracker (gitignored output directory)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

TRACKER_FILENAME = "tracker.jsonl"


def append_tracker_event(
    out_dir: str | Path,
    event: Mapping[str, Any],
    *,
    timestamp: str | None = None,
) -> Path:
    """Append one JSON line event; never rewrite existing lines."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    tracker_path = out_path / TRACKER_FILENAME
    payload: dict[str, Any] = dict(event)
    if timestamp is None:
        timestamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    payload["timestamp"] = timestamp
    line = json.dumps(payload, sort_keys=True, ensure_ascii=False) + "\n"
    with tracker_path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    return tracker_path
