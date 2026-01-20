from __future__ import annotations

"""Simple in-memory page registry for dashboards."""

from dataclasses import dataclass
from typing import Callable, List


@dataclass(frozen=True)
class PageDef:
    """Definition for a NiceGUI route and its content builder."""

    path: str
    title: str
    builder: Callable[[], None]


_PAGES: List[PageDef] = []


def register_page(*, path: str, title: str, builder: Callable[[], None]) -> None:
    """Register a page so the app can build routes and navigation."""
    _PAGES.append(PageDef(path=path, title=title, builder=builder))


def get_pages() -> List[PageDef]:
    """Return a snapshot of registered pages."""
    return list(_PAGES)
