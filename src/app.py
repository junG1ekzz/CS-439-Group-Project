"""Main PyQt6 Dashboard Application (4-Panel Layout).

Layout:
- Top bar: Year-range selector buttons (2020–2021, 2022–2023, 2024–2026, 2020–2026)
- Panel A (Top, full width): Master timeline (Steam releases area + scaled-up game layoffs bars + SpanSelector)
- Bottom row (3 balanced columns):
  - Panel B: Calendar heatmap with metric selector
  - Panel C: Quarterly stacked bars by studio segment
  - Panel D: Connected scatterplot comparing any two selected metrics (square aspect)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure repo root is importable when executed directly
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Ensure Qt platform plugins are discoverable inside conda environments
if 'QT_PLUGIN_PATH' not in os.environ:
    _conda_qt = Path(sys.prefix) / 'lib' / 'qt6' / 'plugins'
    if _conda_qt.exists():
        os.environ['QT_PLUGIN_PATH'] = str(_conda_qt)

import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.dates import date2num, num2date
from matplotlib.figure import Figure
from matplotlib.widgets import SpanSelector
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.state import AppState
from src.story import ACT_ORDER, get_act
from src.style import METRIC_LABELS
from src.views.compare import COMPARE_METRICS, CompareScatterView
from src.views.heatmap import HEATMAP_METRICS, HeatmapView, _fmt_cell
from src.views.segments import SegmentsView
from src.views.timeline import TimelineView

PROCESSED_DIR = Path('data/processed')


def load_processed_data(processed_dir: Path | str = PROCESSED_DIR) -> dict[str, pd.DataFrame]:
    """Load processed parquet tables; build them if missing."""
    d = Path(processed_dir)
    required = [
        d / 'monthly.parquet',
        d / 'annual.parquet',
        d / 'layoff_events.parquet',
        d / 'salary_annual.parquet',
    ]
    if not all(p.exists() for p in required):
        from src.data.build_tables import main as build_main
        build_main(run_cleaners=True)

    return {
        'monthly': pd.read_parquet(d / 'monthly.parquet'),
        'annual': pd.read_parquet(d / 'annual.parquet'),
        'events': pd.read_parquet(d / 'layoff_events.parquet'),
        'salary': pd.read_parquet(d / 'salary_annual.parquet'),
    }


class DashboardWindow(QMainWindow):
    """Main 4-panel desktop dashboard window."""

    state_changed = pyqtSignal(object)

    def __init__(self, data: dict[str, pd.DataFrame]):
        super().__init__()
        self.data = data
        self.state = AppState()

        self.setWindowTitle("Boom and Bust in the Game Industry (2020–2026)")
        self.resize(1460, 900)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(35)
        self._debounce.timeout.connect(self._broadcast_state)

        self.state_changed.connect(self._on_state_applied)

        self._init_ui()
        self._apply_act('2020-2026')

    def _make_canvas(self, w: float, h: float) -> tuple[Figure, FigureCanvasQTAgg, object]:
        fig = Figure(figsize=(w, h), dpi=100, layout='constrained')
        canvas = FigureCanvasQTAgg(fig)
        ax = fig.add_subplot(111)
        return fig, canvas, ax

    def _init_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(6)

        # --- Top Control Bar ---
        top_frame = QFrame()
        top_frame.setFrameShape(QFrame.Shape.StyledPanel)
        top_frame.setStyleSheet("QFrame { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; }")
        top_lay = QHBoxLayout(top_frame)
        top_lay.setContentsMargins(10, 6, 10, 6)

        top_lay.addWidget(QLabel("<b>Time Range:</b>"))
        self.act_buttons: dict[str, QPushButton] = {}
        self.act_group = QButtonGroup(self)
        self.act_group.setExclusive(True)
        for act_name in ACT_ORDER:
            act_obj = get_act(act_name)
            btn = QPushButton(act_obj.label)
            btn.setCheckable(True)
            btn.setStyleSheet(
                "QPushButton { padding: 4px 12px; border: 1px solid #94a3b8; border-radius: 4px; background: white; font-weight: 600; }"
                "QPushButton:checked { background: #1e293b; color: white; border-color: #1e293b; }"
            )
            btn.clicked.connect(lambda _checked, n=act_name: self._apply_act(n))
            self.act_group.addButton(btn)
            self.act_buttons[act_name] = btn
            top_lay.addWidget(btn)

        top_lay.addSpacing(14)
        self.range_label = QLabel()
        self.range_label.setStyleSheet("font-weight: 600; color: #334155; font-size: 9.5pt; border: none;")
        top_lay.addWidget(self.range_label)

        top_lay.addSpacing(14)
        self.seg_badge = QLabel("Segment: All")
        self.seg_badge.setStyleSheet("color: #475569; font-size: 9pt; border: none;")
        clear_seg_btn = QPushButton("Clear Segment Filter")
        clear_seg_btn.setFixedHeight(24)
        clear_seg_btn.clicked.connect(lambda: self._on_segment_selected(None))
        reset_brush_btn = QPushButton("Reset Range")
        reset_brush_btn.setFixedHeight(24)
        reset_brush_btn.clicked.connect(lambda: self._apply_act('2020-2026'))

        top_lay.addWidget(self.seg_badge)
        top_lay.addWidget(clear_seg_btn)
        top_lay.addStretch()
        top_lay.addWidget(reset_brush_btn)
        outer.addWidget(top_frame)

        # --- Panel A: Master Timeline (Top, Full Width) ---
        self.fig_a, self.canvas_a, self.ax_a = self._make_canvas(13.0, 2.8)
        self.view_a = TimelineView(self.ax_a, {'monthly': self.data['monthly'], 'events': self.data['events']})
        self.view_a.draw()
        outer.addWidget(self._wrap_panel(self.canvas_a), stretch=4)

        self.span_selector = SpanSelector(
            self.ax_a,
            self._on_brush,
            'horizontal',
            useblit=True,
            interactive=True,
            drag_from_anywhere=True,
            props=dict(alpha=0.22, facecolor='#f59e0b'),
        )

        # --- Bottom Row: B (Heatmap) | C (Segments) | D (Connected Scatter, Square) ---
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(6)
        outer.addLayout(bottom_row, stretch=6)

        self.fig_b, self.canvas_b, self.ax_b = self._make_canvas(4.6, 4.4)
        self.view_b = HeatmapView(self.ax_b, self.data['monthly'], on_month_selected=self._on_month_selected)
        bottom_row.addWidget(self._wrap_panel(self.canvas_b, self._build_b_controls()), stretch=10)

        self.fig_c, self.canvas_c, self.ax_c = self._make_canvas(4.4, 4.4)
        self.view_c = SegmentsView(self.ax_c, self.data['events'], on_segment_selected=self._on_segment_selected)
        bottom_row.addWidget(self._wrap_panel(self.canvas_c), stretch=9)

        self.fig_d, self.canvas_d, self.ax_d = self._make_canvas(4.6, 4.4)
        self.view_d = CompareScatterView(self.ax_d, {
            'monthly': self.data['monthly'],
            'annual': self.data['annual'],
            'salary': self.data['salary'],
        })
        bottom_row.addWidget(self._wrap_panel(self.canvas_d, self._build_d_controls()), stretch=10)

    def _wrap_panel(self, canvas: FigureCanvasQTAgg, toolbar: QWidget | None = None) -> QFrame:
        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        frame.setStyleSheet("QFrame { background: white; border: 1px solid #cbd5e1; border-radius: 4px; }")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(2)
        if toolbar is not None:
            lay.addWidget(toolbar)
        lay.addWidget(canvas, stretch=1)
        return frame

    def _build_b_controls(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.addWidget(QLabel("Metric:"))
        self.heatmap_combo = QComboBox()
        for m in HEATMAP_METRICS:
            self.heatmap_combo.addItem(METRIC_LABELS.get(m, m), userData=m)
        self.heatmap_combo.currentIndexChanged.connect(self._on_heatmap_metric_changed)
        lay.addWidget(self.heatmap_combo, stretch=1)
        self.cell_readout = QLabel("")
        self.cell_readout.setStyleSheet("color: #b45309; font-weight: 600; font-size: 8pt;")
        lay.addWidget(self.cell_readout)
        return w

    def _build_d_controls(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(2)

        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.addWidget(QLabel("<b>X-Axis:</b>"))
        self.x_combo = QComboBox()
        for m in COMPARE_METRICS:
            self.x_combo.addItem(METRIC_LABELS.get(m, m), userData=m)
        self.x_combo.setCurrentIndex(COMPARE_METRICS.index(self.state.compare_x))
        self.x_combo.currentIndexChanged.connect(self._on_compare_changed)
        row1.addWidget(self.x_combo, stretch=1)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.addWidget(QLabel("<b>Y-Axis:</b>"))
        self.y_combo = QComboBox()
        for m in COMPARE_METRICS:
            self.y_combo.addItem(METRIC_LABELS.get(m, m), userData=m)
        self.y_combo.setCurrentIndex(COMPARE_METRICS.index(self.state.compare_y))
        self.y_combo.currentIndexChanged.connect(self._on_compare_changed)
        row2.addWidget(self.y_combo, stretch=1)
        lay.addLayout(row2)
        return w

    # --- State mutation slots ---
    def _schedule_update(self) -> None:
        self._debounce.start()

    def _broadcast_state(self) -> None:
        self.state_changed.emit(self.state)

    def _apply_act(self, act_name: str) -> None:
        act = get_act(act_name)
        self.state.act = act.name
        self.state.start = act.start
        self.state.end = act.end
        if act_name in self.act_buttons:
            self.act_buttons[act_name].setChecked(True)

        if hasattr(self, 'span_selector') and self.span_selector is not None:
            if act.name == '2020-2026':
                self.span_selector.clear()
            else:
                self.span_selector.extents = (date2num(act.start), date2num(act.end))
                self.span_selector.set_visible(True)

        self._broadcast_state()

    def _on_brush(self, xmin: float, xmax: float) -> None:
        t0 = pd.Timestamp(num2date(xmin).replace(tzinfo=None))
        t1 = pd.Timestamp(num2date(xmax).replace(tzinfo=None))
        if (t1 - t0).days < 20:
            self._apply_act('2020-2026')
            return
        self.state.start = t0.to_period('M').to_timestamp()
        self.state.end = t1.to_period('M').to_timestamp()
        self.state.act = '2020-2026'
        self.act_buttons['2020-2026'].setChecked(True)
        self._schedule_update()

    def _on_month_selected(self, month: pd.Timestamp) -> None:
        self.state.selected_month = None if self.state.selected_month == month else month
        self._broadcast_state()

    def _on_segment_selected(self, segment: str | None) -> None:
        self.state.segment = segment
        self.seg_badge.setText(f"Segment: {segment or 'All'}")
        self._broadcast_state()

    def _on_heatmap_metric_changed(self, idx: int) -> None:
        metric = self.heatmap_combo.itemData(idx)
        if metric:
            self.state.heatmap_metric = metric
            self._broadcast_state()

    def _on_compare_changed(self) -> None:
        xm = self.x_combo.currentData()
        ym = self.y_combo.currentData()
        if xm:
            self.state.compare_x = xm
        if ym:
            self.state.compare_y = ym
        self._broadcast_state()

    def _on_state_applied(self, state: AppState) -> None:
        self.range_label.setText(f"Period: {state.start:%b %Y} – {state.end:%b %Y}")
        self.view_a.update(state)
        self.view_b.update(state)
        self.view_c.update(state)
        self.view_d.update(state)
        self._refresh_cell_readout(state)

    def _refresh_cell_readout(self, state: AppState) -> None:
        if state.selected_month is None:
            self.cell_readout.setText("")
            return
        m_df = self.data['monthly']
        m_ts = state.selected_month.to_period('M').to_timestamp()
        row = m_df[pd.to_datetime(m_df['month']) == m_ts]
        if row.empty or state.heatmap_metric not in row.columns:
            self.cell_readout.setText(f"★ {m_ts:%b %Y}: N/A")
            return
        r = row.iloc[0]
        val = r[state.heatmap_metric]
        txt = _fmt_cell(val, state.heatmap_metric) if pd.notna(val) else "N/A"
        self.cell_readout.setText(f"★ {m_ts:%b %Y}: {txt} (pinned)")


def main(argv: list[str] | None = None) -> None:
    args = sys.argv if argv is None else argv
    app = QApplication(args)
    data = load_processed_data()
    win = DashboardWindow(data)
    win.show()

    if '--snapshot' in args:
        out_path = Path('reports/dashboard_full.png')
        out_path.parent.mkdir(parents=True, exist_ok=True)

        def _save_and_quit():
            win.grab().save(str(out_path))
            print(f"[src.app] Saved dashboard snapshot -> {out_path}")
            app.quit()

        QTimer.singleShot(300, _save_and_quit)
    elif '--test' in args:
        QTimer.singleShot(150, app.quit)

    sys.exit(app.exec())


if __name__ == '__main__':
    main()
