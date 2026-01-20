from __future__ import annotations

"""App shell and routing for the NiceGUI dashboard suite."""

from typing import Callable, Iterable

from nicegui import ui

from page_registry import PageDef, get_pages

# Import dashboards to register pages.
import dashboards.example  # noqa: F401
import dashboards.heatmap  # noqa: F401

APP_TITLE = "Volterm"
DRAWER_WIDTH = 110


def _build_shell(page: PageDef, content_builder: Callable[[], None]) -> None:
    """Render the shared app chrome and the page's content."""
    drawer = ui.left_drawer(value=True).props("show-if-above bordered").classes(
        "bg-gray-50"
    ).style("width: fit-content;")
    _render_sidebar(drawer, get_pages())
    _render_header(drawer, page.title)
    with ui.column().classes("p-4 gap-4 w-full"):
        content_builder()


def _render_sidebar(drawer: ui.left_drawer, pages: Iterable[PageDef]) -> None:
    """Populate the left drawer with navigation links."""
    with drawer:
        ui.label("Dashboards").classes("text-xs font-bold px-3 pt-3")
        for nav_page in pages:
            ui.link(nav_page.title, nav_page.path).classes("px-3 py-2 w-full text-sm")


def _render_header(drawer: ui.left_drawer, page_title: str) -> None:
    """Render the top header with a drawer toggle and page title."""
    with ui.header().classes(replace="row items-center"):
        ui.button("Menu", on_click=drawer.toggle, icon="menu").props(
            "flat color=black"
        )
        ui.label(APP_TITLE).classes("text-lg font-semibold px-2")
        ui.element("div").classes("flex-grow")
        ui.label(page_title).classes("text-sm text-gray-500 pr-4")


def _register_pages() -> None:
    """Register routes for all pages and a default index."""
    pages = get_pages()
    if not pages:
        return

    for page in pages:
        @ui.page(page.path)
        def _page(p: PageDef = page) -> None:
            _build_shell(p, p.builder)

    @ui.page("/")
    def _index() -> None:
        ui.navigate.to(pages[0].path)


def run() -> None:
    """Entrypoint for the NiceGUI app."""
    _register_pages()
    ui.run()
