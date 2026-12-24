"""Shared error-payload builder for server-rendered forms."""

from __future__ import annotations

from typing import Any


def build_error_payload(items: list[dict[str, str]]) -> dict[str, Any]:
    """Build summary items, per-field messages, and first focus target."""
    field_errors: dict[str, str] = {}
    for item in items:
        field = item.get("field", "")
        if field:
            field_errors.setdefault(field, item["message"])
    focus_field = next((item["field"] for item in items if item.get("field")), "")
    return {
        "error_items": items,
        "field_errors": field_errors,
        "focus_field": focus_field,
    }
