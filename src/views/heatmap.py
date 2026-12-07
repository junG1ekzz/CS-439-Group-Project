"""Panel B: Calendar Heatmap (Year x Month, metric selector, click-to-select month).

Reveals seasonality and regime shifts across 2020-2026 while preserving missing
months as blank/N/A cells (never zero). Clicking a cell selects that month to inspect
its layoff events.
"""

from __future__ import annotations

from typing import Callable
import numpy as np
import pandas as pd
from matplotlib.patches import Rectangle

from src.state import AppState, View
from src.style import METRIC_LABELS

MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

HEATMAP_METRICS = [
    'releases',
    'new_developers',
    'releases_per_developer',
    'low_engagement_share',
    'game_layoffs',
    'tech_layoffs',
    'postings_index',
]

_CMAPS = {
    'releases': 'Blues',
    'new_developers': 'PuBu',
    'releases_per_developer': 'Purples',
    'low_engagement_share': 'YlOrBr',
    'game_layoffs': 'Reds',
    'tech_layoffs': 'Oranges',
    'postings_index': 'Greens',
}


def _fmt_cell(val: float, metric: str) -> str:
    if pd.isna(val):
        return ''
    if metric == 'low_engagement_share':
        return f'{val * 100:.0f}%'
    if metric == 'releases_per_developer':
        return f'{val:.2f}'
    if metric == 'postings_index':
        return f'{val:.0f}'
    if abs(val) >= 10000:
        return f'{val / 1000:.0f}k'
    if abs(val) >= 1000:
        return f'{val / 1000:.1f}k'
    return f'{int(round(val))}'


class HeatmapView(View):
    """Year x Month calendar heatmap supporting click selection."""

    def __init__(
        self,
        ax,
        monthly: pd.DataFrame,
        on_month_selected: Callable[[pd.Timestamp], None] | None = None,
    ):
        super().__init__(ax, monthly)
        self.monthly = monthly.copy()
        self.monthly['month'] = pd.to_datetime(self.monthly['month'])
        self.monthly['year'] = self.monthly['month'].dt.year
        self.monthly['m_num'] = self.monthly['month'].dt.month
        self.on_month_selected = on_month_selected

        self.years: list[int] = sorted(self.monthly['year'].unique().tolist())
        self.last_state = AppState()

        self._cid_click = self.ax.figure.canvas.mpl_connect('button_press_event', self._on_click)

    def draw(self) -> None:
        self.update(self.last_state)

    def update(self, state: AppState) -> None:
        self.last_state = state
        ax = self.ax
        ax.clear()

        metric = state.heatmap_metric if state.heatmap_metric in self.monthly.columns else 'releases'
        grid = np.full((len(self.years), 12), np.nan, dtype=float)
        year_to_row = {y: i for i, y in enumerate(self.years)}

        for _, row in self.monthly.iterrows():
            r = year_to_row[int(row['year'])]
            c = int(row['m_num']) - 1
            val = row[metric]
            if pd.notna(val):
                grid[r, c] = float(val)

        cmap = ax.figure.canvas and None  # unused placeholder; use matplotlib colormaps
        import matplotlib as mpl
        cm = mpl.colormaps.get_cmap(_CMAPS.get(metric, 'Blues')).copy()
        cm.set_bad(color='#f1f5f9')

        valid_vals = grid[~np.isnan(grid)]
        vmin = float(valid_vals.min()) if len(valid_vals) else 0.0
        vmax = float(valid_vals.max()) if len(valid_vals) else 1.0
        if vmax <= vmin:
            vmax = vmin + 1.0

        masked = np.ma.masked_invalid(grid)
        ax.imshow(masked, cmap=cm, vmin=vmin, vmax=vmax, aspect='auto', interpolation='nearest')

        # Cell borders, numeric labels, brush dim/highlight, and selected month outline
        brush_start = pd.Timestamp(state.start).to_period('M').to_timestamp()
        brush_end = pd.Timestamp(state.end).to_period('M').to_timestamp()
        sel_m = pd.Timestamp(state.selected_month).to_period('M').to_timestamp() if state.selected_month is not None else None

        for r, yr in enumerate(self.years):
            for c in range(12):
                cell_ts = pd.Timestamp(year=yr, month=c + 1, day=1)
                val = grid[r, c]
                in_brush = brush_start <= cell_ts <= brush_end

                if np.isnan(val):
                    txt = '—'
                    t_col = '#94a3b8'
                else:
                    txt = _fmt_cell(val, metric)
                    norm_v = (val - vmin) / (vmax - vmin)
                    t_col = 'white' if norm_v > 0.58 else '#0f172a'

                ax.text(
                    c, r, txt,
                    ha='center', va='center',
                    fontsize=6.7,
                    fontweight='bold' if in_brush else 'normal',
                    alpha=1.0 if in_brush else 0.45,
                    color=t_col,
                )

                # Subtle dim overlay outside brush
                if not in_brush:
                    ax.add_patch(Rectangle(
                        (c - 0.5, r - 0.5), 1, 1,
                        facecolor='white', alpha=0.45, edgecolor='#e2e8f0', lw=0.5,
                    ))
                else:
                    ax.add_patch(Rectangle(
                        (c - 0.5, r - 0.5), 1, 1,
                        facecolor='none', edgecolor='#cbd5e1', lw=0.6,
                    ))

                # Selected month ring
                if sel_m is not None and cell_ts == sel_m:
                    ax.add_patch(Rectangle(
                        (c - 0.48, r - 0.48), 0.96, 0.96,
                        facecolor='none', edgecolor='#f59e0b', lw=2.3, zorder=6,
                    ))

        ax.set_xticks(range(12))
        ax.set_xticklabels(MONTH_NAMES, fontsize=7.3)
        ax.set_yticks(range(len(self.years)))
        ax.set_yticklabels([str(y) for y in self.years], fontsize=8.0, fontweight='bold')
        ax.set_title(
            f"B. {METRIC_LABELS.get(metric, metric)} [Click Cell to Pin Month]",
            fontsize=8.5, fontweight='bold', loc='left', pad=6,
        )
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)

        ax.figure.canvas.draw_idle()

    def _on_click(self, event) -> None:
        if event.inaxes != self.ax or event.xdata is None or event.ydata is None:
            return
        col = int(round(event.xdata))
        row = int(round(event.ydata))
        if 0 <= row < len(self.years) and 0 <= col < 12:
            clicked_month = pd.Timestamp(year=self.years[row], month=col + 1, day=1)
            if self.on_month_selected is not None:
                self.on_month_selected(clicked_month)


def _run_demo() -> None:
    import matplotlib.pyplot as plt

    months = pd.date_range('2020-01-01', '2026-06-01', freq='MS')
    rng = np.random.default_rng(11)
    df = pd.DataFrame({
        'month': months,
        'releases': rng.integers(700, 2200, len(months)).astype(float),
        'game_layoffs': [np.nan if m.year < 2022 else float(rng.integers(100, 4000)) for m in months],
    })

    fig, ax = plt.subplots(figsize=(8, 4))
    state = AppState(heatmap_metric='releases')

    def on_pick(m):
        state.selected_month = m
        view.update(state)
        print('Selected month:', m.strftime('%Y-%m'))

    view = HeatmapView(ax, df, on_month_selected=on_pick)
    view.update(state)
    plt.tight_layout()
    plt.show()


if __name__ == '__main__':
    _run_demo()
