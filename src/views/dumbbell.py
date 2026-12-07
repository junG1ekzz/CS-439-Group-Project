"""Panel E: Indexed Change Dumbbell Chart (Start vs. End of selected period).

Compares all key metrics in different units on a common indexed scale (Start = 100)
between the start and end years/months of the brushed window—without dual axes.
Respects missing series boundaries (e.g. game layoffs start in 2022; BLS 15-1252 starts in 2021).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.state import AppState, View
from src.style import COLORS


_METRICS = [
    ('releases', 'Steam Releases (annual/avg)', 'monthly'),
    ('new_developers', 'New Steam Developers', 'monthly'),
    ('low_engagement_share', 'Low-Engagement Share', 'monthly'),
    ('postings_index', 'Software Postings (Indeed)', 'monthly'),
    ('tech_layoffs', 'Tech Layoffs (layoffs.fyi)', 'monthly'),
    ('game_layoffs', 'Game Layoffs (vg-layoffs)', 'monthly'),
    ('median_wage', 'SW Dev Median Wage (BLS)', 'annual'),
]


def _fmt_raw(metric: str, val: float) -> str:
    if pd.isna(val):
        return 'N/A'
    if metric == 'low_engagement_share':
        return f'{val * 100:.0f}%'
    if metric == 'median_wage':
        return f'${val / 1000:.1f}k'
    if metric == 'postings_index':
        return f'{val:.0f}'
    if abs(val) >= 1000:
        return f'{val / 1000:.1f}k'
    return f'{int(round(val))}'


class DumbbellView(View):
    """Dumbbell chart showing indexed change (Start = 100 vs. End) across metrics."""

    def __init__(self, ax, data: dict[str, pd.DataFrame]):
        """data requires keys 'monthly' and 'annual'."""
        super().__init__(ax, data)
        self.monthly = data['monthly'].copy()
        self.monthly['month'] = pd.to_datetime(self.monthly['month'])
        self.monthly['year'] = self.monthly['month'].dt.year

        self.annual = data['annual'].copy()
        self.last_state = AppState()

    def draw(self) -> None:
        self.update(self.last_state)

    def _get_endpoints(self, col: str, source: str, y0: int, y1: int) -> tuple[float, float, int, int] | None:
        """Compute (start_val, end_val, actual_y0, actual_y1) using annual means/sums without fabricating NaNs."""
        if source == 'annual':
            sub = self.annual[(self.annual['year'] >= y0) & (self.annual['year'] <= y1)].dropna(subset=[col])
            if len(sub) < 2:
                return None
            r0, r1 = sub.iloc[0], sub.iloc[-1]
            return float(r0[col]), float(r1[col]), int(r0['year']), int(r1['year'])

        # Monthly -> aggregate to annual mean across years with >=3 observed months
        sub_m = self.monthly[(self.monthly['year'] >= y0) & (self.monthly['year'] <= y1)].dropna(subset=[col])
        if sub_m.empty:
            return None
        grp = sub_m.groupby('year')[col].agg(['mean', 'count'])
        yr_means = grp[grp['count'] >= 3]['mean'].dropna()
        if len(yr_means) < 2:
            yr_means = grp['mean'].dropna()
        if len(yr_means) < 2:
            return None
        ay0, ay1 = int(yr_means.index[0]), int(yr_means.index[-1])
        return float(yr_means.iloc[0]), float(yr_means.iloc[-1]), ay0, ay1

    def update(self, state: AppState) -> None:
        self.last_state = state
        ax = self.ax
        ax.clear()

        y0 = int(pd.Timestamp(state.start).year)
        y1 = int(pd.Timestamp(state.end).year)
        if y1 <= y0:
            y1 = y0 + 1

        records = []
        for col, label, src in _METRICS:
            ep = self._get_endpoints(col, src, y0, y1)
            if ep is None:
                continue
            v0, v1, ay0, ay1 = ep
            if v0 == 0 or pd.isna(v0) or pd.isna(v1):
                continue
            idx_end = (v1 / v0) * 100.0
            pct = idx_end - 100.0
            span_note = '' if (ay0 == y0 and ay1 == y1) else f' ({ay0}→{ay1})'
            records.append({
                'col': col,
                'label': f'{label}{span_note}',
                'v0': v0,
                'v1': v1,
                'idx_end': idx_end,
                'pct': pct,
            })

        if not records:
            ax.text(
                0.5, 0.5,
                f"Select at least 2 calendar years to compare indexed change\n(Current: {y0}–{y1})",
                ha='center', va='center', transform=ax.transAxes, color='#64748b', fontsize=9,
            )
            ax.set_title("E. Change Across Period (Indexed, Start = 100)", fontsize=9.5, fontweight='bold', loc='left', pad=6)
            for side in ('top', 'right'):
                ax.spines[side].set_visible(False)
            ax.figure.canvas.draw_idle()
            return

        # Plot from top to bottom
        records = list(reversed(records))
        y_pos = np.arange(len(records))

        ax.axvline(100.0, color='#64748b', linestyle='--', lw=1.1, zorder=1)

        max_x = max(max(r['idx_end'] for r in records), 120.0)
        min_x = min(min(r['idx_end'] for r in records), 80.0)

        for i, r in enumerate(records):
            col_hex = COLORS.get(r['col'], '#334155')
            ax.plot([100.0, r['idx_end']], [i, i], color=col_hex, lw=2.6, alpha=0.8, zorder=2)
            # Start dot (open circle at 100)
            ax.scatter([100.0], [i], facecolor='white', edgecolor='#475569', s=52, linewidths=1.6, zorder=3)
            # End dot (filled circle)
            ax.scatter([r['idx_end']], [i], facecolor=col_hex, edgecolor='white', s=68, linewidths=1.0, zorder=4)

            txt = f"{r['pct']:+.0f}%  ({_fmt_raw(r['col'], r['v0'])}→{_fmt_raw(r['col'], r['v1'])})"
            x_txt = max(100.0, r['idx_end'])
            ax.text(
                x_txt + (max_x - min_x) * 0.025, i, txt,
                va='center', ha='left', fontsize=7.5, color='#1e293b', fontweight='bold',
            )

        ax.set_yticks(y_pos)
        ax.set_yticklabels([r['label'] for r in records], fontsize=7.8)
        ax.set_xlim(max(0.0, min_x - 22), max_x + (max_x - min_x) * 0.72)
        ax.set_xlabel('Index (Start = 100; monthly avg or annual level)', fontsize=8.3, fontweight='bold')
        ax.grid(True, axis='x', linestyle=':', alpha=0.35, color='#94a3b8')
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)

        ax.set_title(
            f"E. Indexed Change ({y0}–{y1}, Start=100)",
            fontsize=9.0, fontweight='bold', loc='left', pad=6,
        )
        ax.figure.canvas.draw_idle()


def _run_demo() -> None:
    import matplotlib.pyplot as plt

    months = pd.date_range('2020-01-01', '2025-12-01', freq='MS')
    monthly = pd.DataFrame({
        'month': months,
        'releases': np.linspace(800, 1800, len(months)),
        'new_developers': np.linspace(500, 1200, len(months)),
        'low_engagement_share': np.linspace(0.36, 0.84, len(months)),
        'postings_index': np.concatenate([np.linspace(100, 195, 30), np.linspace(190, 65, len(months) - 30)]),
        'tech_layoffs': np.linspace(2000, 10000, len(months)),
        'game_layoffs': [np.nan if m.year < 2022 else 800.0 for m in months],
    })
    annual = pd.DataFrame({
        'year': [2020, 2021, 2022, 2023, 2024, 2025],
        'median_wage': [np.nan, 120730.0, 127260.0, 132270.0, 133080.0, 135980.0],
    })

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    view = DumbbellView(ax, {'monthly': monthly, 'annual': annual})
    view.update(AppState(start=pd.Timestamp('2020-01-01'), end=pd.Timestamp('2025-12-01')))
    plt.tight_layout()
    plt.show()


if __name__ == '__main__':
    _run_demo()
