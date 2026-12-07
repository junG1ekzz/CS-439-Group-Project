"""Panel D: Connected Scatterplot Comparing Any Two Selected Metrics Over Time.

Plots Metric X (`state.compare_x`) against Metric Y (`state.compare_y`) across
overlapping months, connected in chronological order with a clear colorbar showing
year/time progression, directional arrows, interactive hover tooltips showing the
date & values, and linked highlighting when a month is selected in Panel B.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib as mpl
from matplotlib.dates import date2num

from src.data.clean_salary import salary_monthly
from src.state import AppState, View
from src.style import METRIC_LABELS

COMPARE_METRICS = [
    'postings_index',
    'releases',
    'game_layoffs',
    'tech_layoffs',
    'new_developers',
    'releases_per_developer',
    'low_engagement_share',
    'median_wage',
]

SHORT_AXIS_LABELS = {
    'releases': 'Steam Releases / mo',
    'new_developers': 'New Steam Devs / mo',
    'releases_per_developer': 'Releases / Active Dev',
    'low_engagement_share': 'Low-Engagement Share',
    'game_layoffs': 'Game Layoffs (jobs cut)',
    'tech_layoffs': 'Tech Layoffs (jobs cut)',
    'postings_index': 'Software Postings (Feb 2020=100)',
    'median_wage': 'SW Dev Median Wage (USD)',
}


def _format_axis_val(val: float, metric: str) -> str:
    if metric == 'low_engagement_share':
        return f'{val * 100:.0f}%'
    if metric == 'median_wage':
        return f'${val / 1000:.0f}k'
    if metric == 'releases_per_developer':
        return f'{val:.2f}'
    if abs(val) >= 1000:
        return f'{val / 1000:.0f}k' if abs(val) >= 10000 else f'{val / 1000:.1f}k'
    return f'{val:.0f}'


def _format_tooltip_val(val: float, metric: str) -> str:
    if pd.isna(val):
        return 'N/A'
    if metric == 'low_engagement_share':
        return f'{val * 100:.1f}%'
    if metric == 'median_wage':
        return f'${val:,.0f}'
    if metric == 'releases_per_developer':
        return f'{val:.2f}'
    if metric == 'postings_index':
        return f'{val:.1f}'
    return f'{int(round(val)):,}'


class CompareScatterView(View):
    """Connected scatterplot comparing any two metrics with chronological color encoding and hover tooltip."""

    def __init__(self, ax, data: dict[str, pd.DataFrame]):
        """data requires 'monthly' and optionally 'salary' or 'annual'."""
        super().__init__(ax, data)
        monthly = data['monthly'].copy()
        monthly['month'] = pd.to_datetime(monthly['month'])
        monthly = monthly.sort_values('month').set_index('month')

        if 'salary' in data and not data['salary'].empty:
            monthly['median_wage'] = salary_monthly(data['salary'], monthly.index, soc='15-1252')
        elif 'annual' in data and not data['annual'].empty and 'median_wage' in data['annual'].columns:
            ann = data['annual'].dropna(subset=['median_wage']).copy()
            ann['ref_date'] = pd.to_datetime(ann['year'].astype(int).astype(str) + '-05-01')
            s = ann.set_index('ref_date')['median_wage']
            monthly['median_wage'] = s.reindex(s.index.union(monthly.index)).ffill().reindex(monthly.index)

        self.df = monthly
        self.cbar = None
        self.last_state = AppState()
        self.paired = pd.DataFrame()
        self.x_col = 'postings_index'
        self.y_col = 'releases'
        self.annot = None
        self.hover_ring = None

        canvas = self.ax.figure.canvas
        self._cid_motion = canvas.mpl_connect('motion_notify_event', self._on_hover)
        self._cid_leave = canvas.mpl_connect('axes_leave_event', self._on_leave)

    def draw(self) -> None:
        self.update(self.last_state)

    def update(self, state: AppState) -> None:
        self.last_state = state
        ax = self.ax

        if self.cbar is not None:
            try:
                self.cbar.remove()
            except Exception:
                pass
            self.cbar = None

        ax.clear()

        x_col = state.compare_x if state.compare_x in self.df.columns else 'postings_index'
        y_col = state.compare_y if state.compare_y in self.df.columns else 'releases'
        self.x_col = x_col
        self.y_col = y_col

        # Handle identical X and Y column cleanly without duplicate-column selection issues
        if x_col == y_col:
            s = self.df[x_col].dropna().astype(float)
            paired = pd.DataFrame({'_x': s, '_y': s}, index=s.index)
        else:
            raw_p = self.df[[x_col, y_col]].dropna().astype(float)
            paired = pd.DataFrame({'_x': raw_p[x_col], '_y': raw_p[y_col]}, index=raw_p.index)

        self.paired = paired
        if paired.empty:
            ax.text(0.5, 0.5, "No overlapping observations for this pair.", ha='center', va='center', transform=ax.transAxes)
            self.annot = None
            self.hover_ring = None
            ax.figure.canvas.draw_idle()
            return

        start = pd.Timestamp(state.start)
        end = pd.Timestamp(state.end)
        in_range = (paired.index >= start) & (paired.index <= end)

        x_vals = paired['_x'].values
        y_vals = paired['_y'].values
        t_nums = date2num(paired.index.to_pydatetime())

        cmap = mpl.colormaps['viridis']
        norm = mpl.colors.Normalize(vmin=t_nums.min(), vmax=t_nums.max())

        # Chronological connecting trajectory
        ax.plot(x_vals, y_vals, color='#94a3b8', lw=1.0, alpha=0.35, zorder=1)
        if in_range.sum() >= 2:
            ax.plot(
                x_vals[in_range], y_vals[in_range],
                color='#334155', lw=1.5, alpha=0.75, zorder=2,
            )
            idxs = np.where(in_range)[0]
            if len(idxs) >= 4:
                step = max(2, len(idxs) // 4)
                for k in idxs[:-1:step]:
                    if k + 1 < len(x_vals) and in_range[k + 1]:
                        ax.annotate(
                            '',
                            xy=(x_vals[k + 1], y_vals[k + 1]),
                            xytext=(x_vals[k], y_vals[k]),
                            arrowprops=dict(arrowstyle='->', color='#334155', lw=1.2, alpha=0.75, shrinkA=3, shrinkB=3),
                            zorder=3,
                        )

        # Faded out-of-range dots
        if (~in_range).any():
            ax.scatter(
                x_vals[~in_range], y_vals[~in_range],
                c=t_nums[~in_range], cmap=cmap, norm=norm,
                s=22, alpha=0.16, edgecolors='none', zorder=3,
            )

        # Highlighted in-range dots
        if in_range.any():
            ax.scatter(
                x_vals[in_range], y_vals[in_range],
                c=t_nums[in_range], cmap=cmap, norm=norm,
                s=46, alpha=0.95, edgecolors='white', linewidths=0.7, zorder=4,
            )
            in_df = paired[in_range]
            for ts, row_pt in [(in_df.index[0], in_df.iloc[0]), (in_df.index[-1], in_df.iloc[-1])]:
                ax.annotate(
                    ts.strftime('%b %y'),
                    xy=(float(row_pt['_x']), float(row_pt['_y'])),
                    xytext=(5, 5), textcoords='offset points',
                    fontsize=7.2, fontweight='bold', color='#0f172a',
                    bbox=dict(boxstyle='round,pad=0.15', fc='white', ec='#cbd5e1', alpha=0.88),
                    zorder=6,
                )

        # Linked highlight if a month cell was clicked in Panel B
        if state.selected_month is not None:
            sel_m = pd.Timestamp(state.selected_month).to_period('M').to_timestamp()
            if sel_m in paired.index:
                sx = float(paired.loc[sel_m, '_x'])
                sy = float(paired.loc[sel_m, '_y'])
                ax.scatter(
                    [sx], [sy],
                    s=150, facecolor='none', edgecolor='#f59e0b', linewidths=2.4, zorder=8,
                )
                ax.annotate(
                    f"★ {sel_m:%b %Y}",
                    xy=(sx, sy), xytext=(8, -14), textcoords='offset points',
                    fontsize=7.6, fontweight='bold', color='#92400e',
                    bbox=dict(boxstyle='round,pad=0.2', fc='#fef3c7', ec='#f59e0b', alpha=0.95),
                    zorder=9,
                )

        # Year colorbar
        sm = mpl.cm.ScalarMappable(cmap=cmap, norm=norm)
        sm.set_array([])
        self.cbar = ax.figure.colorbar(sm, ax=ax, fraction=0.045, pad=0.025)
        tick_years = sorted(set(paired.index.year))
        tick_nums = [date2num(pd.Timestamp(f'{yr}-01-01')) for yr in tick_years]
        valid_ticks = [(tn, str(yr)) for tn, yr in zip(tick_nums, tick_years) if t_nums.min() <= tn <= t_nums.max()]
        if valid_ticks:
            self.cbar.set_ticks([t[0] for t in valid_ticks])
            self.cbar.set_ticklabels([t[1] for t in valid_ticks])
        self.cbar.ax.tick_params(labelsize=7.2)
        self.cbar.set_label('Month Color = Year', fontsize=7.5, fontweight='bold')

        # Correlation readout
        r_full = float(paired['_x'].corr(paired['_y'])) if paired['_x'].std() > 0 and paired['_y'].std() > 0 else np.nan
        if in_range.sum() >= 3 and paired.loc[in_range, '_x'].std() > 0 and paired.loc[in_range, '_y'].std() > 0:
            r_win = float(paired.loc[in_range, '_x'].corr(paired.loc[in_range, '_y']))
            stat_txt = f"Selected r = {r_win:+.2f} (n={int(in_range.sum())})"
        elif pd.notna(r_full):
            stat_txt = f"Full r = {r_full:+.2f} (n={len(paired)})"
        else:
            stat_txt = f"n = {len(paired)} months"

        ax.text(
            0.97, 0.96, stat_txt,
            transform=ax.transAxes, va='top', ha='right', fontsize=7.6, fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='#cbd5e1', alpha=0.9),
            zorder=7,
        )

        xmin, xmax = ax.get_xlim()
        ymin, ymax = ax.get_ylim()
        ax.set_xlim(xmin, xmax + (xmax - xmin) * 0.06)
        ax.set_ylim(ymin, ymax + (ymax - ymin) * 0.08)

        ax_lbl_x = SHORT_AXIS_LABELS.get(x_col, METRIC_LABELS.get(x_col, x_col))
        ax_lbl_y = SHORT_AXIS_LABELS.get(y_col, METRIC_LABELS.get(y_col, y_col))
        ax.set_xlabel(ax_lbl_x, fontsize=8.3, fontweight='bold')
        ax.set_ylabel(ax_lbl_y, fontsize=8.3, fontweight='bold')
        ax.xaxis.set_major_formatter(lambda v, _: _format_axis_val(v, x_col))
        ax.yaxis.set_major_formatter(lambda v, _: _format_axis_val(v, y_col))
        ax.tick_params(labelsize=7.5)
        ax.grid(True, linestyle=':', alpha=0.35, color='#94a3b8')
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)

        ax.set_title(
            "D. Connected Scatter (Hover Point for Date)",
            fontsize=9.2, fontweight='bold', loc='left', pad=6,
        )

        # Hover ring + tooltip annotation (re-created after ax.clear())
        self.hover_ring, = ax.plot(
            [], [], marker='o', markersize=10,
            markerfacecolor='none', markeredgecolor='#0f172a', markeredgewidth=1.8,
            linestyle='none', visible=False, zorder=10,
        )
        self.annot = ax.annotate(
            "",
            xy=(0, 0),
            xytext=(10, 12),
            textcoords='offset points',
            bbox=dict(boxstyle='round,pad=0.35', fc='#1e293b', ec='#475569', alpha=0.94),
            color='white',
            fontsize=7.8,
            zorder=11,
        )
        self.annot.set_in_layout(False)
        self.annot.set_visible(False)

        ax.figure.canvas.draw_idle()

    def _find_nearest_point(self, event) -> tuple[pd.Timestamp, float, float] | None:
        """Find nearest scatter point within 18 display pixels of the mouse cursor."""
        if event.inaxes != self.ax or self.paired.empty or event.x is None or event.y is None:
            return None
        pts_data = np.column_stack([self.paired['_x'].values, self.paired['_y'].values])
        pts_px = self.ax.transData.transform(pts_data)
        dists = np.hypot(pts_px[:, 0] - event.x, pts_px[:, 1] - event.y)
        idx = int(np.argmin(dists))
        if dists[idx] > 18.0:
            return None
        ts = self.paired.index[idx]
        return ts, float(pts_data[idx, 0]), float(pts_data[idx, 1])

    def _on_hover(self, event) -> None:
        if self.annot is None or self.hover_ring is None:
            return
        hit = self._find_nearest_point(event)
        if hit is None:
            self._hide_tooltip()
            return

        ts, px, py = hit
        x_name = SHORT_AXIS_LABELS.get(self.x_col, self.x_col)
        y_name = SHORT_AXIS_LABELS.get(self.y_col, self.y_col)
        text = (
            f"{ts.strftime('%B %Y')}\n"
            f"{x_name}: {_format_tooltip_val(px, self.x_col)}\n"
            f"{y_name}: {_format_tooltip_val(py, self.y_col)}"
        )

        self.annot.xy = (px, py)
        self.annot.set_text(text)
        self.annot.set_visible(True)
        self._position_tooltip()

        self.hover_ring.set_data([px], [py])
        self.hover_ring.set_visible(True)
        self.ax.figure.canvas.draw_idle()

    def _position_tooltip(self) -> None:
        canvas = self.ax.figure.canvas
        renderer = canvas.get_renderer()
        axes_bbox = self.ax.get_window_extent(renderer)
        anchor_x, anchor_y = self.ax.transData.transform(self.annot.xy)
        preferred_x = -1 if anchor_x >= axes_bbox.x0 + axes_bbox.width / 2 else 1
        preferred_y = -1 if anchor_y >= axes_bbox.y0 + axes_bbox.height / 2 else 1

        candidates = (
            (preferred_x, preferred_y),
            (-preferred_x, preferred_y),
            (preferred_x, -preferred_y),
            (-preferred_x, -preferred_y),
        )
        best_position = candidates[0]
        smallest_overflow = float('inf')
        for x_side, y_side in candidates:
            self.annot.set_position((10 * x_side, 12 * y_side))
            self.annot.set_ha('right' if x_side < 0 else 'left')
            self.annot.set_va('top' if y_side < 0 else 'bottom')
            tooltip_bbox = self.annot.get_window_extent(renderer)
            overflow = (
                max(0, axes_bbox.x0 - tooltip_bbox.x0)
                + max(0, tooltip_bbox.x1 - axes_bbox.x1)
                + max(0, axes_bbox.y0 - tooltip_bbox.y0)
                + max(0, tooltip_bbox.y1 - axes_bbox.y1)
            )
            if overflow < smallest_overflow:
                best_position = (x_side, y_side)
                smallest_overflow = overflow
            if overflow == 0:
                break

        x_side, y_side = best_position
        offset_x, offset_y = 10 * x_side, 12 * y_side
        self.annot.set_ha('right' if x_side < 0 else 'left')
        self.annot.set_va('top' if y_side < 0 else 'bottom')
        self.annot.set_position((offset_x, offset_y))
        tooltip_bbox = self.annot.get_window_extent(renderer)
        shift_x = (
            max(0, axes_bbox.x0 - tooltip_bbox.x0)
            - max(0, tooltip_bbox.x1 - axes_bbox.x1)
        )
        shift_y = (
            max(0, axes_bbox.y0 - tooltip_bbox.y0)
            - max(0, tooltip_bbox.y1 - axes_bbox.y1)
        )
        points_per_pixel = 72 / self.ax.figure.dpi
        self.annot.set_position((
            offset_x + shift_x * points_per_pixel,
            offset_y + shift_y * points_per_pixel,
        ))

    def _hide_tooltip(self) -> None:
        changed = False
        if self.annot is not None and self.annot.get_visible():
            self.annot.set_visible(False)
            changed = True
        if self.hover_ring is not None and self.hover_ring.get_visible():
            self.hover_ring.set_visible(False)
            changed = True
        if changed:
            self.ax.figure.canvas.draw_idle()

    def _on_leave(self, _event) -> None:
        self._hide_tooltip()


def _run_demo() -> None:
    import matplotlib.pyplot as plt

    months = pd.date_range('2020-02-01', '2026-01-01', freq='MS')
    t = np.linspace(0, 3 * np.pi, len(months))
    monthly = pd.DataFrame({
        'month': months,
        'postings_index': 120 + 60 * np.sin(t),
        'releases': 1000 + 400 * np.sin(t - 0.8) + np.linspace(0, 600, len(months)),
    })

    fig, ax = plt.subplots(figsize=(5.5, 5.2))
    view = CompareScatterView(ax, {'monthly': monthly})
    view.update(AppState(start=pd.Timestamp('2022-01-01'), end=pd.Timestamp('2024-12-01')))
    plt.tight_layout()
    plt.show()


if __name__ == '__main__':
    _run_demo()
