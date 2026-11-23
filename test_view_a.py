import unittest
from datetime import datetime
from types import SimpleNamespace

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from steam_timeline.view_a import (
    _AWAITING,
    clip_month_span,
    create_timeline,
    format_summary,
    selection_summary,
    span_to_months,
)


def monthly_frame() -> pd.DataFrame:
    months = pd.period_range("2023-10", "2024-06", freq="M")
    releases = [10, 0, 30, 5, 7, 8, 9, 4, 6]
    return pd.DataFrame({"month": [str(month) for month in months], "releases": releases})


class SpanTests(unittest.TestCase):
    def test_inclusive_month_boundaries_and_a_reversed_drag(self):
        start, end = span_to_months(
            mdates.date2num(datetime(2024, 1, 31)),
            mdates.date2num(datetime(2024, 2, 1)),
        )
        self.assertEqual((start, end), ("2024-01", "2024-02"))
        start, end = span_to_months(
            mdates.date2num(datetime(2024, 5, 31)),
            mdates.date2num(datetime(2024, 5, 1)),
        )
        self.assertEqual((start, end), ("2024-05", "2024-05"))

    def test_summary_compares_an_equal_preceding_window(self):
        summary = selection_summary(monthly_frame(), "2024-01", "2024-03")
        # Jan 5, Feb 7, Mar 8. Preceding Oct 10, Nov 0, Dec 30.
        self.assertEqual(summary["total_releases"], 20)
        self.assertEqual(summary["month_count"], 3)
        self.assertAlmostEqual(summary["average_monthly_releases"], 20 / 3)
        self.assertTrue(summary["preceding_available"])
        self.assertEqual(summary["preceding_start"], "2023-10")
        self.assertEqual(summary["preceding_end"], "2023-12")
        self.assertEqual(summary["preceding_total"], 40)
        self.assertEqual(summary["difference"], -20)
        self.assertAlmostEqual(summary["percent_difference"], -50.0)

    def test_summary_skips_the_preceding_window_when_history_does_not_cover_it(self):
        summary = selection_summary(monthly_frame(), "2023-10", "2023-11")
        self.assertFalse(summary["preceding_available"])
        self.assertIsNone(summary["difference"])
        text = format_summary(summary, full_series=False)
        self.assertIn("No preceding interval", text)

    def test_zero_preceding_total_has_no_percentage_and_no_class_label(self):
        summary = selection_summary(monthly_frame(), "2023-12", "2023-12")
        # November is the preceding month and its count is 0.
        self.assertEqual(summary["preceding_total"], 0)
        self.assertIsNone(summary["percent_difference"])
        text = format_summary(summary, full_series=False)
        self.assertIn("percentage undefined because the preceding total is 0", text)
        self.assertNotIn("higher", text.lower())
        self.assertNotIn("lower", text.lower())
        self.assertNotIn("flat", text.lower())
        self.assertNotIn("similar", text.lower())


class TimelineTests(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_selector_stays_referenced_and_callback_uses_inclusive_months(self):
        seen = []
        result = create_timeline(monthly_frame(), on_range_selected=lambda start, end: seen.append((start, end)))
        self.assertIs(result.selector, result.figure.span_selector)
        result.on_select(
            mdates.date2num(datetime(2024, 1, 15)),
            mdates.date2num(datetime(2024, 3, 2)),
        )
        self.assertEqual(seen, [("2024-01", "2024-03")])
        self.assertIn("2024-01 to 2024-03", result.figure.texts[-1].get_text())

    def test_repeat_brush_updates_the_readout(self):
        result = create_timeline(monthly_frame())
        result.on_select(mdates.date2num(datetime(2024, 1, 2)), mdates.date2num(datetime(2024, 1, 20)))
        self.assertIn("2024-01 to 2024-01", result.figure.texts[-1].get_text())
        result.on_select(mdates.date2num(datetime(2024, 6, 1)), mdates.date2num(datetime(2024, 6, 18)))
        self.assertIn("2024-06 to 2024-06", result.figure.texts[-1].get_text())

    def test_hover_shows_the_monthly_count(self):
        result = create_timeline(monthly_frame())
        upper = result.figure.axes[0]
        event = SimpleNamespace(inaxes=upper, xdata=mdates.date2num(datetime(2024, 1, 18)))
        result.figure._on_hover(event)
        self.assertTrue(result.figure._hover_annotation.get_visible())
        self.assertEqual(result.figure._hover_annotation.get_text(), "2024-01 · 5 Steam titles")

    def test_lower_panel_waits_when_layoffs_are_absent(self):
        result = create_timeline(monthly_frame())
        texts = [text.get_text() for text in result.figure.axes[1].texts]
        self.assertIn(_AWAITING, texts)
        self.assertEqual(len(result.figure.axes[1].patches), 0)

    def test_lower_panel_draws_supplied_layoffs_and_events(self):
        layoffs = pd.DataFrame({"month": ["2024-01", "2024-03"], "layoffs": [100, 40]})
        events = pd.DataFrame({"month": ["2024-03"], "label": ["Studio cuts"]})
        result = create_timeline(monthly_frame(), layoffs_df=layoffs, events_df=events)
        lower = result.figure.axes[1]
        self.assertNotIn(_AWAITING, [text.get_text() for text in lower.texts])
        self.assertEqual(len(lower.patches), 2)
        self.assertTrue(any("Studio cuts" in text.get_text() for text in lower.texts))

    def test_selection_before_the_series_is_clamped(self):
        seen = []
        result = create_timeline(monthly_frame(), on_range_selected=lambda start, end: seen.append((start, end)))
        result.on_select(mdates.date2num(datetime(2023, 1, 15)), mdates.date2num(datetime(2023, 12, 2)))
        self.assertEqual(seen, [("2023-10", "2023-12")])

    def test_selection_after_the_series_is_clamped(self):
        seen = []
        result = create_timeline(monthly_frame(), on_range_selected=lambda start, end: seen.append((start, end)))
        result.on_select(mdates.date2num(datetime(2024, 5, 10)), mdates.date2num(datetime(2024, 12, 1)))
        self.assertEqual(seen, [("2024-05", "2024-06")])

    def test_selection_entirely_outside_the_series_is_ignored(self):
        seen = []
        result = create_timeline(monthly_frame(), on_range_selected=lambda start, end: seen.append((start, end)))
        before = result.figure.texts[-1].get_text()
        result.on_select(mdates.date2num(datetime(2020, 1, 1)), mdates.date2num(datetime(2020, 6, 1)))
        result.on_select(mdates.date2num(datetime(2030, 3, 1)), mdates.date2num(datetime(2030, 1, 1)))
        self.assertEqual(seen, [])
        self.assertEqual(result.figure.texts[-1].get_text(), before)
        self.assertIsNone(clip_month_span("2020-01", "2020-06", "2023-10", "2024-06"))

    def test_layoffs_outside_the_steam_range_do_not_widen_the_axis(self):
        layoffs = pd.DataFrame({"month": ["2020-01", "2024-01", "2030-06"], "layoffs": [50, 10, 80]})
        result = create_timeline(monthly_frame(), layoffs_df=layoffs)
        left, right = result.figure.axes[0].get_xlim()
        self.assertGreater(left, mdates.date2num(datetime(2023, 6, 1)))
        self.assertLess(right, mdates.date2num(datetime(2024, 8, 1)))
        self.assertEqual(len(result.figure.axes[1].patches), 3)

    def test_empty_release_table_is_rejected(self):
        with self.assertRaises(ValueError):
            create_timeline(pd.DataFrame(columns=["month", "releases"]))


if __name__ == "__main__":
    unittest.main()
