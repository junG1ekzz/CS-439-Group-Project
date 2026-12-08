"""Unit tests for all four views (A-D) and DashboardWindow integration."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from src.story import get_act
from src.state import AppState
from src.style import ACT_BANDS
from src.views.compare import CompareScatterView
from src.views.heatmap import HeatmapView
from src.views.segments import SegmentsView
from src.views.timeline import TimelineView


@pytest.fixture
def sample_tables():
    months = pd.date_range('2020-01-01', '2025-12-01', freq='MS')
    rng = np.random.default_rng(123)

    monthly = pd.DataFrame({
        'month': months,
        'releases': np.linspace(800, 2000, len(months)) + rng.normal(0, 40, len(months)),
        'new_developers': np.linspace(500, 1200, len(months)),
        'releases_per_developer': np.full(len(months), 0.98),
        'low_engagement_share': np.linspace(0.35, 0.85, len(months)),
        'game_layoffs': [np.nan if m.year < 2022 else float(rng.integers(200, 3000)) for m in months],
        'game_layoff_events': [np.nan if m.year < 2022 else int(rng.integers(2, 15)) for m in months],
        'tech_layoffs': rng.integers(1000, 25000, len(months)).astype(float),
        'postings_index': [np.nan if m == pd.Timestamp('2020-01-01') else float(120 + rng.normal(0, 15)) for m in months],
    })

    events = pd.DataFrame({
        'studio': ['Studio One', 'Studio Two', 'Studio Three', 'Studio Four'],
        'date': pd.to_datetime(['2022-06-15', '2023-03-10', '2024-01-20', '2025-04-05']),
        'month': pd.to_datetime(['2022-06-01', '2023-03-01', '2024-01-01', '2025-04-01']),
        'jobs_cut': [400.0, 800.0, 1900.0, 300.0],
        'parent': ['Sony', 'Embracer Group', 'Microsoft', 'Independent'],
        'segment': ['Mobile', 'Indie', 'Console', 'Online'],
    })

    annual = pd.DataFrame({
        'year': [2020, 2021, 2022, 2023, 2024, 2025],
        'median_wage': [np.nan, 120730.0, 127260.0, 132270.0, 133080.0, 135980.0],
    })

    salary = pd.DataFrame({
        'ref_date': pd.to_datetime([f'{y}-05-01' for y in range(2021, 2026)]),
        'year': list(range(2021, 2026)),
        'occ_code': ['15-1252'] * 5,
        'occ_title': ['Software Developers'] * 5,
        'median_wage': [120730.0, 127260.0, 132270.0, 133080.0, 135980.0],
        'mean_wage': [120990.0, 132930.0, 138110.0, 144570.0, 148100.0],
        'employment': [1364180.0, 1534790.0, 1656880.0, 1654440.0, 1687890.0],
    })

    return {'monthly': monthly, 'events': events, 'annual': annual, 'salary': salary}


def test_preset_ranges_match_contiguous_timeline_bands():
    preset_names = ['2020-2021', '2022-2023', '2024-2026']
    preset_ranges = []
    for name in preset_names:
        act = get_act(name)
        exclusive_end = act.end + pd.offsets.MonthBegin(1)
        preset_ranges.append((act.start.strftime('%Y-%m-%d'), exclusive_end.strftime('%Y-%m-%d')))
    band_ranges = [(start, end) for start, end, _color in ACT_BANDS.values()]

    assert preset_ranges == band_ranges
    assert all(previous[1] == current[0] for previous, current in zip(band_ranges, band_ranges[1:]))


def test_timeline_view_and_segment_filter(sample_tables):
    fig, ax = plt.subplots()
    view = TimelineView(ax, {'monthly': sample_tables['monthly'], 'events': sample_tables['events']})
    view.draw()
    assert len(ax.lines) >= 1

    state = AppState(start=pd.Timestamp('2022-01-01'), end=pd.Timestamp('2024-12-01'), segment='Console')
    view.update(state)
    assert view.span_patch is not None
    assert 'Console' in ax.get_title(loc='left')
    assert not ax.texts
    plt.close(fig)


def test_heatmap_view_metrics(sample_tables):
    fig, ax = plt.subplots()
    view = HeatmapView(ax, sample_tables['monthly'])
    for metric in ('releases', 'game_layoffs', 'low_engagement_share', 'postings_index'):
        state = AppState(heatmap_metric=metric, selected_month=pd.Timestamp('2024-01-01'))
        view.update(state)
        assert len(ax.images) == 1
    plt.close(fig)


def test_segments_view_bars(sample_tables):
    fig, ax = plt.subplots()
    view = SegmentsView(ax, sample_tables['events'])
    view.update(AppState(start=pd.Timestamp('2022-01-01'), end=pd.Timestamp('2025-12-01')))
    assert len(ax.patches) > 0

    view.update(AppState(start=pd.Timestamp('2020-01-01'), end=pd.Timestamp('2021-12-01')))
    plt.close(fig)


def test_compare_scatter_view(sample_tables):
    fig, ax = plt.subplots()
    view = CompareScatterView(ax, sample_tables)

    state = AppState(
        start=pd.Timestamp('2021-01-01'),
        end=pd.Timestamp('2025-12-01'),
        compare_x='postings_index',
        compare_y='releases',
    )
    view.update(state)
    assert view.cbar is not None
    assert len(ax.collections) >= 1

    state.compare_y = 'game_layoffs'
    view.update(state)
    assert len(ax.collections) >= 1
    plt.close(fig)


def test_compare_scatter_hover_does_not_change_layout(sample_tables):
    fig = plt.figure(figsize=(5, 5), layout='constrained')
    ax = fig.add_subplot(111)
    view = CompareScatterView(ax, sample_tables)
    view.update(AppState())
    fig.canvas.draw()
    initial_position = ax.get_position().bounds

    point = view.paired.iloc[-1]
    x, y = float(point['_x']), float(point['_y'])
    event_x, event_y = ax.transData.transform((x, y))
    view._on_hover(SimpleNamespace(inaxes=ax, x=event_x, y=event_y))
    fig.canvas.draw()

    assert view.annot.get_visible()
    np.testing.assert_allclose(ax.get_position().bounds, initial_position, atol=1e-6)
    plt.close(fig)


def test_compare_scatter_tooltip_flips_inside_axes(sample_tables):
    fig = plt.figure(figsize=(5, 5), layout='constrained')
    ax = fig.add_subplot(111)
    view = CompareScatterView(ax, sample_tables)
    view.update(AppState())
    fig.canvas.draw()
    horizontal_sides = set()
    vertical_sides = set()

    edge_indices = {
        view.paired['_x'].idxmin(),
        view.paired['_x'].idxmax(),
        view.paired['_y'].idxmin(),
        view.paired['_y'].idxmax(),
    }
    for index in edge_indices:
        point = view.paired.loc[index]
        x, y = float(point['_x']), float(point['_y'])
        event_x, event_y = ax.transData.transform((x, y))
        view._on_hover(SimpleNamespace(inaxes=ax, x=event_x, y=event_y))
        fig.canvas.draw()

        renderer = fig.canvas.get_renderer()
        axes_bbox = ax.get_window_extent(renderer)
        tooltip_bbox = view.annot.get_window_extent(renderer)
        assert tooltip_bbox.x0 >= axes_bbox.x0 - 1e-3
        assert tooltip_bbox.x1 <= axes_bbox.x1 + 1e-3
        assert tooltip_bbox.y0 >= axes_bbox.y0 - 1e-3
        assert tooltip_bbox.y1 <= axes_bbox.y1 + 1e-3
        horizontal_sides.add(view.annot.get_position()[0] < 0)
        vertical_sides.add(view.annot.get_position()[1] < 0)

    assert horizontal_sides == {False, True}
    assert vertical_sides == {False, True}
    plt.close(fig)


def test_dashboard_window_smoke(sample_tables):
    conda_qt = Path(sys.prefix) / 'lib' / 'qt6' / 'plugins'
    if conda_qt.exists() and 'QT_PLUGIN_PATH' not in os.environ:
        os.environ['QT_PLUGIN_PATH'] = str(conda_qt)
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

    from PyQt6.QtWidgets import QApplication
    from src.app import DashboardWindow

    app = QApplication.instance() or QApplication([])
    win = DashboardWindow(sample_tables)

    win._apply_act('2022-2023')
    assert win.state.act == '2022-2023'
    assert win.state.start == pd.Timestamp('2022-01-01')
    assert win.state.end == pd.Timestamp('2023-12-01')
    win._on_month_selected(pd.Timestamp('2024-01-01'))
    assert 'Jan 2024' in win.cell_readout.text()
    win._on_segment_selected('Console')
    assert win.state.segment == 'Console'

    win.x_combo.setCurrentIndex(2)
    win.y_combo.setCurrentIndex(3)
    assert win.state.compare_x is not None
    assert win.state.compare_y is not None
    win.close()
