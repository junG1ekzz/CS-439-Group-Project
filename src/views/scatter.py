"""Panel D: Connected Scatterplot (Software Job Postings vs. Steam Releases with Lag).

Plots postings_index (t - lag) on x against Steam releases (t) on y, connected in
chronological order and colored by time. Points outside [state.start, state.end] fade out,
and live Pearson r + sample size update with the lag slider.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib as mpl
from matplotlib.dates import date2num

from src.data.build_tables import lagged_corr
from src.state import AppState, View


class ScatterView(View):
    """Connected scatter plot linking software postings and Steam releases across lags."""

    def __init__(self, ax, monthly: pd.DataFrame):
        super().__init__(ax, monthly)
        df = monthly.copy()
        df['month'] = pd.to_datetime(df['month'])
        self.df = df.sort_values('month').set_index('month')
        self.last_state = AppState()
        self.cbar = None

    def draw(self) -> None:
        self.update(self.last_state)

    def update(self, state: AppState) -> None:
        self.last_state = state
        ax = self.ax
        ax.clear()

        lag = int(state.lag)
        shifted_postings = self.df['postings_index'].shift(lag)
        paired = pd.DataFrame({
            'postings': shifted_postings,
            'releases': self.df['releases'],
        }).dropna()

        if paired.empty:
            ax.text(0.5, 0.5, "No overlapping months for this lag.", ha='center', va='center', transform=ax.transAxes)
            ax.figure.canvas.draw_idle()
            return

        start = pd.Timestamp(state.start)
        end = pd.Timestamp(state.end)
        in_range = (paired.index >= start) & (paired.index <= end)

        x_all = paired['postings'].values
        y_all = paired['releases'].values
        t_nums = date2num(paired.index.to_pydatetime())

        cmap = mpl.colormaps['viridis']
        norm = mpl.colors.Normalize(vmin=t_nums.min(), vmax=t_nums.max())

        # Chronological trajectory line (subtle so points stay legible)
        ax.plot(x_all, y_all, color='#94a3b8', lw=1.0, alpha=0.45, zorder=1)
        if in_range.sum() >= 2:
            ax.plot(x_all[in_range], y_all[in_range], color='#334155', lw=1.6, alpha=0.8, zorder=2)

        # Faded out-of-range points
        if (~in_range).any():
            ax.scatter(
                x_all[~in_range], y_all[~in_range],
                c=t_nums[~in_range], cmap=cmap, norm=norm,
                s=24, alpha=0.18, edgecolors='none', zorder=3,
            )

        # Highlighted in-range points
        if in_range.any():
            ax.scatter(
                x_all[in_range], y_all[in_range],
                c=t_nums[in_range], cmap=cmap, norm=norm,
                s=52, alpha=0.95, edgecolors='white', linewidths=0.8, zorder=4,
            )

            # Label key milestone points (first and last in range)
            in_df = paired[in_range]
            for ts, row_pt in [(in_df.index[0], in_df.iloc[0]), (in_df.index[-1], in_df.iloc[-1])]:
                ax.annotate(
                    ts.strftime('%b %y'),
                    xy=(row_pt['postings'], row_pt['releases']),
                    xytext=(5, 5), textcoords='offset points',
                    fontsize=7.3, fontweight='bold', color='#1e293b',
                    bbox=dict(boxstyle='round,pad=0.15', fc='white', ec='#cbd5e1', alpha=0.85),
                    zorder=5,
                )

        # Correlation stats (on active window if >= 3 pts, plus full series at lag)
        r_full = float(paired['releases'].corr(paired['postings']))
        if in_range.sum() >= 3:
            r_win = float(paired.loc[in_range, 'releases'].corr(paired.loc[in_range, 'postings']))
            stat_line = f"Window r = {r_win:+.2f} (n={int(in_range.sum())})  |  Full r = {r_full:+.2f}"
        else:
            stat_line = f"Full r = {r_full:+.2f} (n={len(paired)})"

        lag_dir = (
            f"postings leads by {lag} mo" if lag > 0
            else (f"releases leads by {-lag} mo" if lag < 0 else "concurrent (lag = 0 mo)")
        )
        ax.text(
            0.97, 0.96,
            f"Lag: {lag:+d} mo ({lag_dir})\n{stat_line}\nDescriptive only (~5 yrs; not causal)",
            transform=ax.transAxes, va='top', ha='right', fontsize=7.6,
            bbox=dict(boxstyle='round,pad=0.35', fc='white', ec='#cbd5e1', alpha=0.92),
            zorder=6,
        )

        ax.set_xlabel(f"Software Job Postings Index (Feb 2020 = 100, shifted {lag:+d} mo)", fontsize=8.5, fontweight='bold')
        ax.set_ylabel("Monthly Steam Releases", fontsize=8.5, fontweight='bold')
        ax.grid(True, linestyle=':', alpha=0.35, color='#94a3b8')
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)

        ax.set_title(
            "D. Connected Scatter: Software Postings vs. Steam Releases",
            fontsize=9.5, fontweight='bold', loc='left', pad=6,
        )
        ax.figure.canvas.draw_idle()


def _run_demo() -> None:
    import matplotlib.pyplot as plt

    months = pd.date_range('2020-02-01', '2026-01-01', freq='MS')
    t = np.linspace(0, 3 * np.pi, len(months))
    df = pd.DataFrame({
        'month': months,
        'postings_index': 120 + 60 * np.sin(t),
        'releases': 1000 + 400 * np.sin(t - 0.8) + np.linspace(0, 600, len(months)),
    })

    fig, ax = plt.subplots(figsize=(7, 4.5))
    view = ScatterView(ax, df)
    view.update(AppState(start=pd.Timestamp('2022-01-01'), end=pd.Timestamp('2024-12-01'), lag=6))
    plt.tight_layout()
    plt.show()


if __name__ == '__main__':
    _run_demo()
