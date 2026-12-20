"""Pagination primitives shared by all list views."""

from __future__ import annotations

import math
from dataclasses import dataclass

from remote_jobs_agent.errors import ValidationError

ALLOWED_PER_PAGE = (20, 25, 50, 100)
DEFAULT_PER_PAGE = 25


@dataclass(frozen=True)
class PageQuery:
    page: int = 1
    per_page: int = DEFAULT_PER_PAGE

    @classmethod
    def parse(cls, params: object) -> PageQuery:
        # Supports Starlette QueryParams / dict-like get()
        raw_page = params.get("page", "1") if hasattr(params, "get") else "1"  # type: ignore[union-attr]
        raw_per_page = (
            params.get("per_page", str(DEFAULT_PER_PAGE))  # type: ignore[union-attr]
            if hasattr(params, "get")
            else str(DEFAULT_PER_PAGE)
        )
        try:
            page = int(str(raw_page).strip() or "1")
        except ValueError as exc:
            raise ValidationError("page must be a positive integer") from exc
        if page < 1:
            raise ValidationError("page must be a positive integer")
        try:
            per_page = int(str(raw_per_page).strip() or str(DEFAULT_PER_PAGE))
        except ValueError as exc:
            raise ValidationError("per_page is not allowed") from exc
        if per_page not in ALLOWED_PER_PAGE:
            raise ValidationError("per_page is not allowed")
        return cls(page=page, per_page=per_page)


@dataclass(frozen=True)
class Page[T]:
    items: list[T]
    page: int
    per_page: int
    total: int
    pages: int

    @property
    def has_prev(self) -> bool:
        return self.page > 1

    @property
    def has_next(self) -> bool:
        return self.page < self.pages

    @property
    def start_index(self) -> int:
        if not self.items:
            return 0
        return (self.page - 1) * self.per_page + 1

    @property
    def end_index(self) -> int:
        if not self.items:
            return 0
        return self.start_index + len(self.items) - 1


def _compute_pages(total: int, per_page: int) -> int:
    if total <= 0:
        return 1
    return max(1, math.ceil(total / per_page))


def clamp_page(query: PageQuery, total: int) -> tuple[PageQuery, bool]:
    pages = _compute_pages(total, query.per_page)
    clamped = min(query.page, pages)
    return PageQuery(page=clamped, per_page=query.per_page), clamped != query.page


def build_page[T](items: list[T], total: int, query: PageQuery) -> Page[T]:
    pages = _compute_pages(total, query.per_page)
    page = min(query.page, pages)
    return Page(
        items=items,
        page=page,
        per_page=query.per_page,
        total=total,
        pages=pages,
    )


def page_window(page: int, pages: int) -> list[int | None]:
    if pages <= 7:
        return list(range(1, pages + 1))
    window: list[int | None] = [1]
    start = max(2, page - 1)
    end = min(pages - 1, page + 1)
    if start > 2:
        window.append(None)
    window.extend(range(start, end + 1))
    if end < pages - 1:
        window.append(None)
    window.append(pages)
    return window
