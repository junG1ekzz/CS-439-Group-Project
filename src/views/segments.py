"""Panel C: Who Was Hit — Quarterly Layoffs by Segment (Stacked Bars).

Supports clicking a segment bar or legend item to filter Panel A to that segment.
"""

from __future__ import annotations

from typing import Callable
import numpy as np
import pandas as pd

from src.state import AppState, View
from src.style import SEGMENT_COLORS

SEGMENT_ORDER = ['Console', 'Mobile', 'Online', 'Publishing', 'Indie', 'AR/VR', 'Tech', 'Unknown']


class SegmentsView(View):
    """Quarterly stacked bar chart by studio segment."""

    def __init__(
        self,
        ax,
        events: pd.DataFrame,
        on_segment_selected: Callable[[str | None], None] | None = None,
    ):
        super().__init__(ax, events)
        self.events = events.copy()
        if not self.events.empty:
            self.events['date'] = pd.to_datetime(self.events['date'])
            self.events['month'] = pd.to_datetime(self.events['month'])
        self.on_segment_selected = on_segment_selected

        self.last_state = AppState()
        self._bar_segments: list[tuple[object, str]] = []
        self._legend_segments: dict[object, str] = {}

        self._cid_click = self.ax.figure.canvas.mpl_connect('button_press_event', self._on_click)

    def draw(self) -> None:
        self.update(self.last_state)

    def update(self, state: AppState) -> None:
        self.last_state = state
        ax = self.ax
        ax.clear()
        self._bar_segments.clear()
        self._legend_segments.clear()

        start = pd.Timestamp(state.start)
        end = pd.Timestamp(state.end)

        sub = self.events[
            (self.events['date'] >= start)
            & (self.events['date'] <= end)
        ].copy()

        known = sub[sub['jobs_cut'].notna() & (sub['jobs_cut'] > 0)].copy()

        if known.empty:
            ax.text(
                0.5, 0.5,
                f"No known game-layoff headcounts in {start.strftime('%b %Y')}–{end.strftime('%b %Y')}\n"
                "(Game layoff tracking begins in 2022)",
                ha='center', va='center', transform=ax.transAxes, color='#64748b', fontsize=9,
            )
            ax.set_title("C. Quarterly Layoffs by Segment", fontsize=9.2, fontweight='bold', loc='left', pad=6)
            for side in ('top', 'right'):
                ax.spines[side].set_visible(False)
            ax.figure.canvas.draw_idle()
            return

        known['quarter'] = known['date'].dt.to_period('Q')
        piv = known.pivot_table(
            index='quarter',
            columns='segment',
            values='jobs_cut',
            aggfunc='sum',
            fill_value=0.0,
        ).sort_index()

        quarters = [str(q) for q in piv.index]
        x = np.arange(len(quarters))
        bottom = np.zeros(len(quarters))

        cols = [s for s in SEGMENT_ORDER if s in piv.columns] + [c for c in piv.columns if c not in SEGMENT_ORDER]
        for seg in cols:
            vals = piv[seg].values.astype(float)
            is_active = (state.segment is None) or (state.segment == seg)
            bars = ax.bar(
                x, vals, bottom=bottom,
                color=SEGMENT_COLORS.get(seg, '#64748b'),
                alpha=0.92 if is_active else 0.25,
                edgecolor='white', linewidth=0.5,
                label=seg,
            )
            for b in bars:
                self._bar_segments.append((b, seg))
            bottom += vals

        max_total = float(bottom.max()) if len(bottom) else 1000.0
        # Generous headroom so legend never covers any bar (including 2024Q1/2024Q2)
        ax.set_ylim(0, max_total * 1.32)

        # Linked highlight for the quarter containing Panel B's selected_month
        if state.selected_month is not None:
            sel_q = str(pd.Timestamp(state.selected_month).to_period('Q'))
            if sel_q in quarters:
                qi = quarters.index(sel_q)
                ax.axvspan(qi - 0.45, qi + 0.45, color='#fef3c7', ec='#f59e0b', lw=1.4, alpha=0.75, zorder=0)
                q_total = float(bottom[qi])
                ax.text(
                    qi, q_total + max_total * 0.025, f"★ {sel_q}",
                    ha='center', va='bottom', fontsize=7.2, fontweight='bold', color='#92400e',
                )

        ax.set_xticks(x)
        step = 3 if len(quarters) > 12 else (2 if len(quarters) > 8 else 1)
        ax.set_xticklabels([q if i % step == 0 else '' for i, q in enumerate(quarters)], rotation=30, ha='right', fontsize=7.2)
        ax.set_ylabel('Reported Jobs Cut', fontsize=8.3, fontweight='bold')
        ax.yaxis.set_major_formatter(lambda v, _: f'{v/1000:.1f}k' if v >= 1000 else f'{int(v)}')
        ax.grid(True, axis='y', linestyle=':', alpha=0.35, color='#94a3b8')
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)

        seg_note = f" [Filter: {state.segment}]" if state.segment else ""
        ax.set_title(f"C. Quarterly Layoffs by Segment{seg_note}", fontsize=8.8, fontweight='bold', loc='left', pad=6)

        leg = ax.legend(
            loc='upper right',
            frameon=True, facecolor='white', framealpha=0.92,
            fontsize=6.8, ncol=3,
        )
        for handle, txt in zip(leg.legend_handles, leg.get_texts()):
            handle.set_picker(True)
            txt.set_picker(True)
            self._legend_segments[handle] = txt.get_text()
            self._legend_segments[txt] = txt.get_text()

        ax.figure.canvas.draw_idle()

    def _on_click(self, event) -> None:
        if self.on_segment_selected is None or event.inaxes != self.ax:
            return

        for artist, seg in self._legend_segments.items():
            hit, _ = artist.contains(event)
            if hit:
                next_seg = None if self.last_state.segment == seg else seg
                self.on_segment_selected(next_seg)
                return

        for bar, seg in self._bar_segments:
            hit, _ = bar.contains(event)
            if hit:
                next_seg = None if self.last_state.segment == seg else seg
                self.on_segment_selected(next_seg)
                return


def _run_demo() -> None:
    import matplotlib.pyplot as plt

    rng = np.random.default_rng(5)
    dates = pd.date_range('2022-01-15', '2025-10-15', freq='20D')
    segs = ['Console', 'Mobile', 'Online', 'Publishing', 'Indie']
    events = pd.DataFrame({
        'studio': [f'Studio {i}' for i in range(len(dates))],
        'date': dates,
        'month': dates.to_period('M').to_timestamp(),
        'jobs_cut': rng.integers(20, 600, len(dates)).astype(float),
        'parent': ['Independent'] * len(dates),
        'segment': rng.choice(segs, len(dates)),
    })

    fig, ax = plt.subplots(figsize=(8, 4.5))
    state = AppState()

    def on_seg(seg):
        state.segment = seg
        view.update(state)

    view = SegmentsView(ax, events, on_segment_selected=on_seg)
    view.update(state)
    plt.tight_layout()
    plt.show()


if __name__ == '__main__':
    _run_demo()
