"""Small bilingual translation catalog (English fallback)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

LOCALES = ("en", "id")
FALLBACK_LOCALE = "en"
CATALOG_DIR = Path(__file__).parent / "i18n"
LOCALE_TAGS = {"en": "en-US", "id": "id-ID"}


@lru_cache(maxsize=1)
def _load_catalogs() -> dict[str, dict[str, str]]:
    catalogs: dict[str, dict[str, str]] = {}
    for locale in LOCALES:
        path = CATALOG_DIR / f"{locale}.json"
        catalogs[locale] = json.loads(path.read_text(encoding="utf-8"))
    return catalogs


class Translator:
    def __init__(self) -> None:
        self._catalogs = _load_catalogs()

    def locales(self) -> tuple[str, ...]:
        return LOCALES

    def catalog(self, locale: str) -> dict[str, str]:
        return self._catalogs.get(locale, self._catalogs[FALLBACK_LOCALE])

    def has_key(self, locale: str, key: str) -> bool:
        return key in self._catalogs.get(locale, {})

    def t(self, locale: str, key: str, **params: Any) -> str:
        catalog = self._catalogs.get(locale, self._catalogs[FALLBACK_LOCALE])
        template = catalog.get(key)
        if template is None:
            template = self._catalogs[FALLBACK_LOCALE].get(key, key)
        try:
            return template.format(**params)
        except (KeyError, IndexError, ValueError):
            return template

    def bind(self, locale: str) -> Any:
        def translate(key: str, **params: Any) -> str:
            return self.t(locale, key, **params)

        return translate


_TRANSLATOR = Translator()


def get_translator() -> Translator:
    return _TRANSLATOR


def normalize_locale(value: str | None) -> str | None:
    if not value:
        return None
    lowered = value.strip().lower().replace("_", "-")
    if lowered.startswith("id"):
        return "id"
    if lowered.startswith("en"):
        return "en"
    return None


def _parse_accept_language(header: str | None) -> str | None:
    if not header:
        return None
    candidates: list[tuple[float, str]] = []
    for part in header.split(","):
        pieces = [piece.strip() for piece in part.split(";")]
        tag = pieces[0]
        quality = 1.0
        for piece in pieces[1:]:
            if piece.startswith("q="):
                try:
                    quality = float(piece[2:])
                except ValueError:
                    quality = 0.0
        normalized = normalize_locale(tag)
        if normalized:
            candidates.append((quality, normalized))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def resolve_locale(
    *,
    account_locale: str | None = None,
    cookie_locale: str | None = None,
    accept_language: str | None = None,
) -> str:
    for candidate in (
        normalize_locale(account_locale),
        normalize_locale(cookie_locale),
        _parse_accept_language(accept_language),
    ):
        if candidate in LOCALES:
            return candidate
    return FALLBACK_LOCALE


def locale_tag(locale: str) -> str:
    return LOCALE_TAGS.get(locale, LOCALE_TAGS[FALLBACK_LOCALE])
