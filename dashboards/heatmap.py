from __future__ import annotations

"""Example dashboard that renders a random heatmap for an MxN grid."""

import asyncio
import random
from dataclasses import dataclass
from typing import Any, Dict, Hashable, Optional

from nicegui import ui

from dashboard_framework import DashboardPage
from page_registry import register_page


@dataclass(frozen=True)
class HeatmapParams:
    rows: int
    cols: int


class HeatmapDashboard(DashboardPage[HeatmapParams, Dict[str, Any]]):
    dashboard_id = "example_heatmap"

    def __init__(self) -> None:
        super().__init__(
            title="Heatmap Dashboard",
            refresh_interval_s=3.0,
            stale_after_s=30.0,
            enable_autorefresh_toggle=True,
        )
        self._rows_input: Optional[ui.number] = None
        self._cols_input: Optional[ui.number] = None

    def build_params_ui(self) -> None:
        self._rows_input = ui.number("Rows (M)", value=10, min=1, max=50).classes(
            "w-40"
        )
        self._cols_input = ui.number("Cols (N)", value=12, min=1, max=50).classes(
            "w-40"
        )

    def get_params(self) -> HeatmapParams:
        assert self._rows_input is not None and self._cols_input is not None
        if self._rows_input.value > 50 or self._cols_input.value > 50:
            raise ValueError("Rows and cols must be at most 50")

        return HeatmapParams(
            rows=int(self._rows_input.value or 10),
            cols=int(self._cols_input.value or 12),
        )

    def params_key(self, params: HeatmapParams) -> Hashable:
        return (params.rows, params.cols)

    async def load_data(self, params: HeatmapParams) -> Dict[str, Any]:
        await asyncio.sleep(0.2)
        data = []
        for r in range(params.rows):
            for c in range(params.cols):
                value = round(random.random(), 2)
                data.append(
                    {"value": [c, r, value], "label": {"show": True, "formatter": f"{value:.2f}"}}
                )
        return {"rows": params.rows, "cols": params.cols, "data": data}

    async def render_data(self, data: Dict[str, Any]) -> None:
        rows = int(data["rows"])
        cols = int(data["cols"])
        ui.echart(
            {
                "tooltip": {"position": "top"},
                "grid": {"height": "65%", "top": "10%", "bottom": "18%"},
                "xAxis": {"type": "category", "data": list(range(cols))},
                "yAxis": {"type": "category", "data": list(range(rows))},
                "visualMap": {
                    "min": 0,
                    "max": 1,
                    "calculable": True,
                    "orient": "horizontal",
                    "left": "center",
                    "bottom": "0%",
                    "text": ["High", "Low"],
                },
                "series": [
                    {
                        "name": "Heatmap",
                        "type": "heatmap",
                        "data": data["data"],
                        "emphasis": {
                            "itemStyle": {"shadowBlur": 10, "shadowColor": "rgba(0,0,0,0.4)"}
                        },
                    }
                ],
            }
        ).classes("w-full h-96")


def mount_heatmap() -> None:
    HeatmapDashboard().mount()


register_page(path="/heatmap", title="Heatmap", builder=mount_heatmap)
