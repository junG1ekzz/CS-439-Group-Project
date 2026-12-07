"""Panel A: Master Timeline (Steam releases area + scaled-up game layoffs bars + brush).

Mirrors Steam releases above zero and game-industry layoffs below zero on one shared
monthly time axis, with scaled-up layoff bars for clear month-to-month visibility,
top peak event callouts, and SpanSelector brush support.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.dates as mdates
from matplotlib.dates import num2date

from src.state import AppState, View
from src.style import ACT_BANDS, COLORS, SEGMENT_COLORS


class TimelineView(View):
    """Master timeline panel driving the brushed date window across the dashboard."""

    def __init__(self, ax, data: dict[str, pd.DataFrame]):
        """data requires keys 'monthly' and 'events'."""
        super().__init__(ax, data)
        self.monthly = data['monthly'].copy()
        self.monthly['month'] = pd.to_datetime(self.monthly['month'])
        self.monthly = self.monthly.sort_values('month').reset_index(drop=True)

        self.events = data['events'].copy()
        if not self.events.empty:
            self.events['month'] = pd.to_datetime(self.events['month'])
            self.events['date'] = pd.to_datetime(self.events['date'])

        self.span_patch = None
        self.month_line = None
        self.month_annot = None
        self.mirror_ratio = 1.0
        self.last_segment: str | None = '__INIT__'
        self._drawn = False

    def _compute_layoff_series(self, segment: str | None) -> pd.Series:
        """Return monthly layoff totals aligned to self.monthly.index, optionally filtered to one segment."""
        months = self.monthly['month']
        if segment is None:
            return self.monthly['game_layoffs'].astype(float)

        if self.events.empty:
            return pd.Series(np.nan, index=self.monthly.index, dtype=float)

        sub = self.events[
            (self.events['segment'] == segment)
            & (self.events['month'] >= pd.Timestamp('2022-01-01'))
        ]
        if sub.empty:
            return pd.Series(np.nan, index=self.monthly.index, dtype=float)

        agg = sub.groupby('month')['jobs_cut'].agg(
            lambda s: float(s.dropna().sum()) if s.notna().any() else np.nan
        )
        return pd.Series(months.map(agg).values, index=self.monthly.index, dtype=float)

    def _draw_base(self, state: AppState) -> None:
        ax = self.ax
        ax.clear()

        months = self.monthly['month']
        releases = self.monthly['releases'].astype(float)
        layoffs = self._compute_layoff_series(state.segment)

        max_rel = float(releases.max()) if releases.notna().any() else 2500.0
        max_lay = float(layoffs.max()) if layoffs.notna().any() else 6500.0
        max_lay = max(max_lay, 500.0)
        # Scale up layoff bars so non-peak months remain tall and clearly legible
        self.mirror_ratio = (max_rel * 1.45) / max_lay

        # Subtle background period bands (no Boom/Bust period text labels)
        for _name, (s_dt, e_dt, bg_col) in ACT_BANDS.items():
            t0, t1 = pd.Timestamp(s_dt), pd.Timestamp(e_dt)
            ax.axvspan(t0, t1, color=bg_col, alpha=0.25, zorder=0)

        # Releases area above 0
        valid_rel = releases.notna()
        ax.fill_between(
            months[valid_rel], 0, releases[valid_rel],
            color=COLORS['releases'], alpha=0.28, zorder=2, label='Steam Releases (PC)',
        )
        ax.plot(
            months[valid_rel], releases[valid_rel],
            color=COLORS['releases'], lw=1.8, zorder=3,
        )

        # Layoffs bars below 0 (scaled up)
        valid_lay = layoffs.notna()
        lay_color = SEGMENT_COLORS.get(state.segment, COLORS['game_layoffs']) if state.segment else COLORS['game_layoffs']
        lay_label = f'Game Layoffs ({state.segment})' if state.segment else 'Game Layoffs (2022+)'
        ax.bar(
            months[valid_lay],
            -layoffs[valid_lay] * self.mirror_ratio,
            width=23,
            color=lay_color,
            alpha=0.86,
            zorder=3,
            label=lay_label,
        )

        # Annotate top 3 peak layoff months with top studio in that month
        if valid_lay.any() and not self.events.empty:
            ev_pool = self.events if state.segment is None else self.events[self.events['segment'] == state.segment]
            top_indices = layoffs[valid_lay].nlargest(3).index
            for row_idx in top_indices:
                m_ts = months.loc[row_idx]
                val = float(layoffs.loc[row_idx])
                if val <= 0:
                    continue
                m_ev = ev_pool[ev_pool['month'] == m_ts].dropna(subset=['jobs_cut']).nlargest(1, 'jobs_cut')
                if not m_ev.empty:
                    top_studio = m_ev.iloc[0]['studio']
                    label_txt = f"{m_ts.strftime('%b %y')}: {int(val):,}\n({top_studio})"
                else:
                    label_txt = f"{m_ts.strftime('%b %y')}: {int(val):,}"
                y_pos = -val * self.mirror_ratio
                ax.annotate(
                    label_txt,
                    xy=(m_ts, y_pos),
                    xytext=(0, -10),
                    textcoords='offset points',
                    ha='center', va='top',
                    fontsize=7.2,
                    color='#7f1d1d',
                    bbox=dict(boxstyle='round,pad=0.2', fc='#fff1f2', ec='#fecaca', alpha=0.92),
                    arrowprops=dict(arrowstyle='-', color='#dc2626', lw=0.7),
                    zorder=6,
                )

        # Center baseline & clean round tick marks on both halves
        ax.axhline(0, color='#334155', lw=1.1, zorder=4)
        y_bot = -max_lay * self.mirror_ratio * 1.38
        y_top = max_rel * 1.15
        ax.set_ylim(y_bot, y_top)
        ax.set_xlim(months.min() - pd.Timedelta(days=15), months.max() + pd.Timedelta(days=15))

        # Construct round y-ticks for releases (+) and layoffs (-)
        rel_step = 1000 if max_rel >= 1500 else 500
        pos_ticks = np.arange(0, max_rel + rel_step * 0.5, rel_step)
        lay_step = 2000 if max_lay >= 3000 else (1000 if max_lay >= 1500 else 500)
        lay_vals = np.arange(lay_step, max_lay * 1.15, lay_step)
        neg_ticks = -lay_vals * self.mirror_ratio
        all_ticks = np.concatenate([neg_ticks[::-1], pos_ticks])
        ax.set_yticks(all_ticks)

        ratio = self.mirror_ratio

        def _fmt_y(y_val, _pos):
            if abs(y_val) < 1e-6:
                return '0'
            if y_val > 0:
                return f'{int(round(y_val)):,}'
            real_lay = abs(y_val) / ratio
            return f'{int(round(real_lay)):,}'

        ax.yaxis.set_major_formatter(_fmt_y)
        ax.set_ylabel('Layoffs  |  Releases', fontsize=9, fontweight='bold')

        locator = mdates.AutoDateLocator(maxticks=10)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
        ax.grid(True, axis='y', linestyle=':', alpha=0.35, color='#94a3b8')
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)

        title_seg = f" — {state.segment}" if state.segment else ""
        ax.set_title(
            f"A. Master Timeline: Steam Releases (above) vs. Game Layoffs (below){title_seg} [Drag to Brush]",
            fontsize=9.5, fontweight='bold', loc='left', pad=6,
        )
        ax.legend(loc='lower left', frameon=True, facecolor='white', framealpha=0.9, fontsize=8, ncol=1)

        self.last_segment = state.segment
        self._drawn = True
        self.span_patch = None
        self.month_line = None
        self.month_annot = None

    def draw(self) -> None:
        self.update(AppState())

    def update(self, state: AppState) -> None:
        if not self._drawn or state.segment != self.last_segment:
            self._draw_base(state)

        if self.span_patch is not None:
            try:
                self.span_patch.remove()
            except ValueError:
                pass
            self.span_patch = None

        if self.month_line is not None:
            try:
                self.month_line.remove()
            except ValueError:
                pass
            self.month_line = None
        if self.month_annot is not None:
            try:
                self.month_annot.remove()
            except ValueError:
                pass
            self.month_annot = None

        is_full = (
            pd.Timestamp(state.start) <= self.monthly['month'].min()
            and pd.Timestamp(state.end) >= self.monthly['month'].max()
        )
        if not is_full:
            self.span_patch = self.ax.axvspan(
                state.start, state.end,
                color='#f59e0b', alpha=0.18, zorder=1,
            )

        # Linked highlight for month clicked in Panel B
        if state.selected_month is not None:
            sel_m = pd.Timestamp(state.selected_month).to_period('M').to_timestamp()
            self.month_line = self.ax.axvline(
                sel_m, color='#d97706', linestyle='--', lw=1.8, zorder=7,
            )
            row = self.monthly[self.monthly['month'] == sel_m]
            rel_txt = f"{int(row.iloc[0]['releases']):,} rel" if (not row.empty and pd.notna(row.iloc[0].get('releases'))) else "rel N/A"
            lay_s = self._compute_layoff_series(state.segment)
            lay_val = lay_s.loc[row.index[0]] if not row.empty else np.nan
            lay_txt = f"{int(lay_val):,} cut" if pd.notna(lay_val) else "cut N/A"
            _, y_top = self.ax.get_ylim()
            self.month_annot = self.ax.annotate(
                f"★ {sel_m:%b %Y}: {rel_txt} | {lay_txt}",
                xy=(sel_m, y_top * 0.93),
                xytext=(6, 0), textcoords='offset points',
                va='top', ha='left', fontsize=7.6, fontweight='bold', color='#92400e',
                bbox=dict(boxstyle='round,pad=0.22', fc='#fef3c7', ec='#f59e0b', alpha=0.95),
                zorder=8,
            )

        self.ax.figure.canvas.draw_idle()


def _run_demo() -> None:
    import matplotlib.pyplot as plt
    from matplotlib.widgets import SpanSelector

    months = pd.date_range('2020-01-01', '2026-06-01', freq='MS')
    rng = np.random.default_rng(7)
    monthly = pd.DataFrame({
        'month': months,
        'releases': np.linspace(700, 1900, len(months)) + rng.normal(0, 80, len(months)),
        'game_layoffs': [np.nan if m.year < 2022 else float(rng.integers(200, 2500)) for m in months],
    })
    events = pd.DataFrame({
        'studio': ['Studio A', 'Studio B'],
        'date': [pd.Timestamp('2024-01-15'), pd.Timestamp('2023-05-10')],
        'month': [pd.Timestamp('2024-01-01'), pd.Timestamp('2023-05-01')],
        'jobs_cut': [1900.0, 900.0],
        'parent': ['Microsoft', 'Embracer Group'],
        'segment': ['Console', 'Indie'],
    })

    fig, ax = plt.subplots(figsize=(11, 4))
    view = TimelineView(ax, {'monthly': monthly, 'events': events})
    state = AppState()
    view.update(state)

    def on_select(xmin, xmax):
        t0 = pd.Timestamp(num2date(xmin).replace(tzinfo=None))
        t1 = pd.Timestamp(num2date(xmax).replace(tzinfo=None))
        state.start, state.end = t0, t1
        view.update(state)

    span = SpanSelector(ax, on_select, 'horizontal', useblit=True, interactive=True)
    fig._span = span
    plt.tight_layout()
    plt.show()


if __name__ == '__main__':
    _run_demo()
