"""Shared application state and base View interface."""

from __future__ import annotations

from dataclasses import dataclass, field
import pandas as pd


@dataclass
class AppState:
    start: pd.Timestamp = field(default_factory=lambda: pd.Timestamp('2020-01-01'))
    end: pd.Timestamp = field(default_factory=lambda: pd.Timestamp('2026-10-01'))
    selected_month: pd.Timestamp | None = None
    heatmap_metric: str = 'releases'
    segment: str | None = None
    compare_x: str = 'postings_index'
    compare_y: str = 'releases'
    act: str = '2020-2026'

    def __post_init__(self) -> None:
        self.start = pd.Timestamp(self.start)
        self.end = pd.Timestamp(self.end)
        if self.selected_month is not None:
            self.selected_month = pd.Timestamp(self.selected_month)


class View:
    """Base view interface: reads AppState + data tables, draws onto a Matplotlib Axes."""

    def __init__(self, ax, data):
        self.ax = ax
        self.data = data

    def draw(self) -> None:
        """First render of the view."""
        raise NotImplementedError

    def update(self, state: AppState) -> None:
        """Redraw after an AppState change."""
        raise NotImplementedError
