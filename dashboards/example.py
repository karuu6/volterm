from __future__ import annotations

"""Example dashboard showing a simple table and line chart."""

import asyncio
import random
import time
from dataclasses import dataclass
from typing import Any, Dict, Hashable, Optional

from nicegui import ui

from dashboard_framework import DashboardPage
from page_registry import register_page


@dataclass(frozen=True)
class ExampleParams:
    symbol: str
    points: int


class ExampleDashboard(DashboardPage[ExampleParams, Dict[str, Any]]):
    """Sample dashboard with random time series data."""

    dashboard_id = "example_timeseries"

    def __init__(self) -> None:
        super().__init__(
            title="Example Dashboard",
            refresh_interval_s=3.0,
            stale_after_s=30.0,
            enable_autorefresh_toggle=True,
        )
        self._symbol_input: Optional[ui.input] = None
        self._points_input: Optional[ui.number] = None

    def build_params_ui(self) -> None:
        self._symbol_input = ui.input("Symbol", value="ABC").classes("w-48")
        self._points_input = ui.number("Points", value=20, min=5, max=200).classes(
            "w-48"
        )

    def get_params(self) -> ExampleParams:
        assert self._symbol_input is not None and self._points_input is not None
        return ExampleParams(
            symbol=str(self._symbol_input.value).strip().upper() or "ABC",
            points=int(self._points_input.value or 20),
        )

    def params_key(self, params: ExampleParams) -> Hashable:
        # Must be hashable and stable
        return (params.symbol, params.points)

    async def load_data(self, params: ExampleParams) -> Dict[str, Any]:
        # Simulate IO
        await asyncio.sleep(0.2)
        xs = list(range(params.points))
        ys = [random.random() for _ in xs]
        return {
            "symbol": params.symbol,
            "rows": [{"x": x, "y": y} for x, y in zip(xs, ys)],
            "ts": time.time(),
        }

    async def render_data(self, data: Dict[str, Any]) -> None:
        ui.label(
            f"Symbol: {data['symbol']} (updated: {time.strftime('%H:%M:%S', time.localtime(data['ts']))})"
        )

        rows = data["rows"]
        ui.table(
            columns=[
                {"name": "x", "label": "x", "field": "x", "sortable": True},
                {"name": "y", "label": "y", "field": "y", "sortable": True},
            ],
            rows=rows,
            row_key="x",
        ).classes("w-full")

        # Lightweight chart using ECharts
        ui.echart(
            {
                "xAxis": {"type": "category", "data": [r["x"] for r in rows]},
                "yAxis": {"type": "value"},
                "series": [{"type": "line", "data": [r["y"] for r in rows]}],
                "tooltip": {"trigger": "axis"},
            }
        ).classes("w-full h-64")


def mount_example() -> None:
    """Mount the example dashboard into the current page."""
    ExampleDashboard().mount()


register_page(path="/example", title="Example", builder=mount_example)
