"""
Boom and Bust in the Game Industry - main window (dashboard layout).

Run:  python main.py      (or python main_window.py)

+------------------------------------------------------------------+
| Years: [2015] to [2026]  [Reset]        drag on A to select range |
+------------------------------------------------------------------+
| A. Layoffs vs Game Releases          (full range, shows the brush) |
|    |<====== brushed range ======>|                                 |
+-------------------------------+----------------------------------+
| B. Layoffs vs Salary          | C. Layoffs vs Job Openings       |
|    (zooms to the brush)       |    (zooms to the brush)          |
+-------------------------------+----------------------------------+

The brush is owned by the main window. Chart authors don't touch it.

---------------------------------------------------------------------------
How a teammate plugs in a chart
---------------------------------------------------------------------------
Create one file under charts/ (plus an empty charts/__init__.py) and define a
class that subclasses ChartView:

    # charts/salary.py
    import pandas as pd
    from main_window import ChartView

    class SalaryChart(ChartView):
        caption = "One sentence on what the reader should notice."

        def draw_chart(self):
            df = pd.read_csv("data/salary_layoffs.csv", parse_dates=["month"])
            self.ax.bar(df["month"], df["layoffs"], width=25,
                        color="tab:red", alpha=0.5, label="Layoffs")
            self.ax.set_ylabel("Employees laid off")
            ax2 = self.ax.twinx()             # twin axes share the x range
            ax2.plot(df["month"], df["salary"], label="Median salary")
            ax2.set_ylabel("USD")

Rules:
  * Draw on self.ax (use self.ax.twinx() for a second y axis).
  * Don't set a title; the panel header shows it.
  * The x axis is time. Datetimes by default; if your x values are plain
    integer years, set  x_is_date = False  on your class.
  * When the brush changes, set_time_range(t0, t1) is called with two
    pandas Timestamps. The default zooms the x axis. Override it if you need
    more (e.g. re-aggregating, updating a text label).
  * Don't call plt.show() or plt.figure(); everything lives in self.fig.
"""

import importlib
import sys
import traceback

import matplotlib
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.widgets import SpanSelector
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

# ---------------------------------------------------------------------------
# Config: edit these when teammates' files are ready
# ---------------------------------------------------------------------------
YEAR_MIN, YEAR_MAX = 2015, 2026

# Same font size for every chart so the dashboard looks like one piece
matplotlib.rcParams.update({"font.size": 8, "axes.titlesize": 9})

# key: (module, class name, panel title)
TIMELINE = ("charts.releases", "ReleasesChart", "A. Layoffs vs Game Releases")
SALARY   = ("charts.salary",   "SalaryChart",   "B. Layoffs vs Salary")
JOBS     = ("charts.jobs",     "JobsChart",     "C. Layoffs vs Job Openings")


# ---------------------------------------------------------------------------
# Base class every chart subclasses
# ---------------------------------------------------------------------------
class ChartView(FigureCanvasQTAgg):
    caption = ""
    x_is_date = True

    def __init__(self, parent=None):
        # Fixed dpi so the dashboard looks the same on every teammate's machine
        self.fig = Figure(figsize=(6, 3), dpi=100, layout="constrained")
        super().__init__(self.fig)
        self.setParent(parent)
        self.ax = self.fig.add_subplot()
        if self.x_is_date:
            # Readable ticks at any zoom level (2015 ... / Jan Apr Jul ...)
            locator = mdates.AutoDateLocator(maxticks=8)
            self.ax.xaxis.set_major_locator(locator)
            self.ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
        self.draw_chart()

    def draw_chart(self):
        raise NotImplementedError

    def set_time_range(self, t0, t1):
        if self.x_is_date:
            self.ax.set_xlim(t0, t1)
        else:
            self.ax.set_xlim(_decimal_year(t0), _decimal_year(t1))
        self.draw_idle()


def _decimal_year(t):
    return t.year + (t.dayofyear - 1) / 365.25


# When run as a script this module is "__main__". Register it under its real
# name too, so `from main_window import ChartView` in a chart file gets this
# same class instead of re-importing the file (which would break isinstance).
sys.modules.setdefault("main_window", sys.modules[__name__])


# ---------------------------------------------------------------------------
# Fallbacks while teammates' charts aren't merged yet
# ---------------------------------------------------------------------------
class PlaceholderChart(ChartView):
    """Mock data: layoffs (bars) vs a second series (line)."""

    caption = "MOCK DATA: chart not merged yet."

    def __init__(self, series_name, seed, parent=None):
        self.series_name, self.seed = series_name, seed
        super().__init__(parent)

    def draw_chart(self):
        rng = np.random.default_rng(self.seed)
        months = pd.date_range(f"{YEAR_MIN}-01-01", f"{YEAR_MAX}-12-01", freq="MS")
        t = np.arange(len(months))
        layoffs = rng.gamma(2, 1200, len(t)) * (months >= "2022-01-01")
        series = 100 + t * rng.uniform(0.3, 1.2) + rng.normal(0, 8, len(t))

        self.ax.bar(months, layoffs, width=25, color="tab:red", alpha=0.5, label="Layoffs")
        self.ax.set_ylabel("Employees laid off")
        ax2 = self.ax.twinx()
        ax2.plot(months, series, color="tab:blue", label=self.series_name)
        ax2.set_ylabel(self.series_name)
        self.fig.legend(loc="outside upper right", ncols=2, frameon=False, fontsize=8)
        self.fig.text(0.5, 0.5, "MOCK", fontsize=50, color="gray", alpha=0.15,
                      ha="center", va="center", rotation=15)


class ErrorChart(QLabel):
    """Shown when a teammate's module exists but crashes, so the bug is visible."""

    def __init__(self, module, err_text):
        super().__init__(f"Error loading {module}:\n\n{err_text}")
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setWordWrap(True)
        self.setStyleSheet("color: #b00020; font-family: monospace; font-size: 9pt;")


def load_chart(spec, seed):
    """Return (widget, status) where status is 'ok', 'mock' or 'error'."""
    module_name, class_name, title = spec
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as e:
        if e.name in (module_name, module_name.split(".")[0]):
            return PlaceholderChart(title.split(" vs ")[-1], seed), "mock"
        return ErrorChart(module_name, traceback.format_exc()), "error"
    except Exception:
        return ErrorChart(module_name, traceback.format_exc()), "error"

    try:
        return getattr(module, class_name)(), "ok"
    except Exception:
        return ErrorChart(module_name, traceback.format_exc()), "error"


def make_panel(title, widget):
    """Bordered box: bold header, chart, optional caption."""
    frame = QFrame()
    frame.setFrameShape(QFrame.Shape.StyledPanel)
    v = QVBoxLayout(frame)
    v.setContentsMargins(6, 4, 6, 4)
    header = QLabel(title)
    header.setStyleSheet("font-weight: bold; font-size: 11pt;")
    v.addWidget(header)
    v.addWidget(widget, stretch=1)
    caption = getattr(widget, "caption", "")
    if caption:
        cap = QLabel(caption)
        cap.setWordWrap(True)
        cap.setStyleSheet("color: #555;")
        v.addWidget(cap)
    return frame


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Boom and Bust in the Game Industry")
        self.resize(1200, 820)
        self.full_range = (pd.Timestamp(f"{YEAR_MIN}-01-01"),
                           pd.Timestamp(f"{YEAR_MAX}-12-31"))

        # --- load the three charts ---
        statuses = {}
        widgets = {}
        for i, spec in enumerate((TIMELINE, SALARY, JOBS)):
            widgets[spec], statuses[spec[2]] = load_chart(spec, seed=i)
        self.timeline = widgets[TIMELINE]
        self.followers = [w for w in (widgets[SALARY], widgets[JOBS])
                          if isinstance(w, ChartView)]

        # --- control bar ---
        self.from_box = QSpinBox(minimum=YEAR_MIN, maximum=YEAR_MAX, value=YEAR_MIN)
        self.to_box = QSpinBox(minimum=YEAR_MIN, maximum=YEAR_MAX, value=YEAR_MAX)
        self.from_box.valueChanged.connect(self.on_spinbox)
        self.to_box.valueChanged.connect(self.on_spinbox)
        reset_btn = QPushButton("Reset")
        reset_btn.clicked.connect(self.reset_range)
        self.range_label = QLabel()
        self.range_label.setStyleSheet("color: #555;")

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Years:"))
        controls.addWidget(self.from_box)
        controls.addWidget(QLabel("to"))
        controls.addWidget(self.to_box)
        controls.addWidget(reset_btn)
        controls.addSpacing(16)
        controls.addWidget(self.range_label)
        controls.addStretch()

        # --- layout: A on top, B | C below ---
        bottom = QHBoxLayout()
        bottom.addWidget(make_panel(SALARY[2], widgets[SALARY]))
        bottom.addWidget(make_panel(JOBS[2], widgets[JOBS]))

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(controls)
        layout.addWidget(make_panel(TIMELINE[2] + "  (drag to select a time range)",
                                    self.timeline), stretch=5)
        layout.addLayout(bottom, stretch=4)
        self.setCentralWidget(central)

        self.span = self.make_brush()
        self.make_menu()
        self.show_status(statuses)
        self.apply_range(*self.full_range)

    # --- brush on the timeline ---
    def make_brush(self):
        if not isinstance(self.timeline, ChartView):
            return None
        self.timeline.set_time_range(*self.full_range)
        # With twinx() the twin sits on top and receives the mouse events,
        # so attach the selector to the topmost axes sharing A's x axis.
        ax = self.timeline.ax
        shared = [a for a in self.timeline.fig.axes
                  if a is ax or a.get_shared_x_axes().joined(a, ax)]
        span = SpanSelector(shared[-1], self.on_brush, "horizontal",
                            useblit=True, interactive=True, drag_from_anywhere=True,
                            props=dict(facecolor="tab:orange", alpha=0.2))
        return span   # must be kept as an attribute or it gets garbage-collected

    def _to_ts(self, x):
        if self.timeline.x_is_date:
            return pd.Timestamp(mdates.num2date(x)).tz_localize(None)
        year = int(x)
        return pd.Timestamp(f"{year}-01-01") + pd.Timedelta(days=(x - year) * 365.25)

    def _from_ts(self, t):
        return mdates.date2num(t) if self.timeline.x_is_date else _decimal_year(t)

    def on_brush(self, xmin, xmax):
        t0, t1 = self._to_ts(xmin), self._to_ts(xmax)
        if (t1 - t0).days < 20:          # a click, not a drag: clear the brush
            self.reset_range()
            return
        self.apply_range(t0, t1, from_brush=True)

    # --- range changes from any source end up here ---
    def apply_range(self, t0, t1, from_brush=False):
        for chart in self.followers:
            try:
                chart.set_time_range(t0, t1)
            except Exception:
                traceback.print_exc()

        for box, year in ((self.from_box, t0.year), (self.to_box, t1.year)):
            box.blockSignals(True)       # don't let this trigger on_spinbox
            box.setValue(year)
            box.blockSignals(False)

        is_full = (t0, t1) == self.full_range
        if self.span is not None and not from_brush:
            if is_full:
                self.span.clear()
            else:
                self.span.extents = (self._from_ts(t0), self._from_ts(t1))
                self.span.set_visible(True)
            self.timeline.draw_idle()

        self.range_label.setText("Showing all years" if is_full else
                                 f"Selected: {t0:%b %Y} - {t1:%b %Y}")

    def on_spinbox(self):
        y0, y1 = self.from_box.value(), self.to_box.value()
        if y0 > y1:  # keep from <= to: move whichever box the user didn't touch
            y0, y1 = (y1, y1) if self.sender() is self.to_box else (y0, y0)
        self.apply_range(pd.Timestamp(f"{y0}-01-01"), pd.Timestamp(f"{y1}-12-31"))

    def reset_range(self):
        self.apply_range(*self.full_range)

    # --- menu / status ---
    def make_menu(self):
        file_menu = self.menuBar().addMenu("&File")
        save = QAction("Save dashboard as PNG...", self, shortcut="Ctrl+S")
        save.triggered.connect(self.save_png)
        quit_ = QAction("Quit", self, shortcut="Ctrl+Q")
        quit_.triggered.connect(self.close)
        file_menu.addAction(save)
        file_menu.addAction(quit_)

    def save_png(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save dashboard", "dashboard.png",
                                              "PNG (*.png)")
        if path:
            self.centralWidget().grab().save(path)

    def show_status(self, statuses):
        mock = [t for t, s in statuses.items() if s == "mock"]
        err = [t for t, s in statuses.items() if s == "error"]
        parts = []
        if mock:
            parts.append("MOCK: " + ", ".join(mock))
        if err:
            parts.append("ERROR: " + ", ".join(err))
        self.statusBar().showMessage("   |   ".join(parts) or "All charts loaded.")
        if parts:
            self.statusBar().setStyleSheet("color: #b00020;")


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()