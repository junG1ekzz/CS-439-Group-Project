"""View A: Steam releases above, gaming layoffs below, with a shared time axis.

The lower panel is drawn only from a layoffs table the caller supplies.
This module does not invent layoff counts.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.widgets import SpanSelector

_AWAITING = "Awaiting gaming industry layoffs data"


@dataclass
class TimelineResult:
    """Hold the selector on the result so a later PyQt embed stays interactive."""

    figure: Figure
    selector: SpanSelector
    on_select: callable


def _as_month(value: object) -> str:
    text = str(value).strip()
    if len(text) >= 7 and text[4] == "-":
        period = pd.Period(text[:7], freq="M")
        return str(period)
    parsed = pd.to_datetime(text, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"cannot read a month from {value!r}")
    return f"{parsed.year:04d}-{parsed.month:02d}"


def _prepare_monthly(frame: pd.DataFrame, value_column: str) -> pd.DataFrame:
    if "month" not in frame.columns or value_column not in frame.columns:
        raise ValueError(f"expected columns 'month' and '{value_column}'")
    out = frame.copy()
    out["month"] = out["month"].map(_as_month)
    if out["month"].duplicated().any():
        duplicated = out.loc[out["month"].duplicated(), "month"].unique().tolist()
        raise ValueError(f"duplicate months in {value_column} table: {duplicated}")
    out[value_column] = pd.to_numeric(out[value_column], errors="coerce")
    if value_column == "releases" and out[value_column].isna().any():
        raise ValueError("releases contains values that are not numbers")
    out = out.sort_values("month").reset_index(drop=True)
    return out


def span_to_months(xmin: float, xmax: float) -> tuple[str, str]:
    """Inclusive YYYY-MM bounds. A drag that stays inside one month selects that month."""
    if xmin > xmax:
        xmin, xmax = xmax, xmin
    start = _timestamp_from_mpl(xmin).to_period("M")
    end = _timestamp_from_mpl(xmax).to_period("M")
    return str(start), str(end)


def _timestamp_from_mpl(number: float) -> pd.Timestamp:
    parsed = mdates.num2date(number)
    return pd.Timestamp(year=parsed.year, month=parsed.month, day=parsed.day)


def months_between(start: str, end: str) -> list[str]:
    if start > end:
        raise ValueError(f"start month {start} is after end month {end}")
    cursor = pd.Period(start, freq="M")
    last = pd.Period(end, freq="M")
    months: list[str] = []
    while cursor <= last:
        months.append(str(cursor))
        cursor += 1
    return months


def selection_summary(monthly: pd.DataFrame, start: str, end: str) -> dict:
    """Totals for the inclusive window, and the preceding window of equal length.

    The preceding window is reported only when every one of its months is
    inside ``monthly``. Differences are numeric. No high/low cutoff is applied.
    """
    table = monthly.set_index("month")["releases"]
    selected = months_between(start, end)
    missing = [month for month in selected if month not in table.index]
    if missing:
        raise ValueError(f"selected months are outside the release table: {missing}")
    total = int(table.loc[selected].sum())
    count = len(selected)
    average = total / count
    start_period = pd.Period(start, freq="M")
    prev_end = start_period - 1
    prev_start = prev_end - (count - 1)
    preceding = months_between(str(prev_start), str(prev_end))
    summary = {
        "start_month": start,
        "end_month": end,
        "month_count": count,
        "total_releases": total,
        "average_monthly_releases": average,
        "preceding_available": False,
        "preceding_start": str(prev_start),
        "preceding_end": str(prev_end),
        "preceding_total": None,
        "difference": None,
        "percent_difference": None,
    }
    if all(month in table.index for month in preceding):
        preceding_total = int(table.loc[preceding].sum())
        difference = total - preceding_total
        percent = None if preceding_total == 0 else (difference / preceding_total) * 100
        summary.update(
            {
                "preceding_available": True,
                "preceding_total": preceding_total,
                "difference": difference,
                "percent_difference": percent,
            }
        )
    return summary


def format_summary(summary: dict, full_series: bool) -> str:
    window = f"{summary['start_month']} to {summary['end_month']} ({summary['month_count']} months)"
    lead = f"Full series {window}" if full_series else window
    text = (
        f"{lead}: {summary['total_releases']} Steam titles, "
        f"{summary['average_monthly_releases']:.1f} per month."
    )
    if not summary["preceding_available"]:
        return text + "\nNo preceding interval of equal length is inside the series."
    difference = summary["difference"]
    sign = f"{difference:+d}"
    if summary["percent_difference"] is None:
        percent = "percentage undefined because the preceding total is 0"
    else:
        percent = f"{summary['percent_difference']:+.1f}%"
    return (
        f"{text}\nPreceding {summary['preceding_start']} to {summary['preceding_end']}: "
        f"{summary['preceding_total']} titles. Difference: {sign} ({percent})."
    )


def clip_month_span(start: str, end: str, first: str, last: str) -> tuple[str, str] | None:
    """Clamp an inclusive month span to the Steam series.

    Returns None when the span does not overlap ``first``..``last``.
    """
    if end < start:
        start, end = end, start
    if end < first or start > last:
        return None
    return max(start, first), min(end, last)


def _month_start(month: str) -> datetime:
    period = pd.Period(month, freq="M")
    return datetime(period.year, period.month, 1)


def create_timeline(
    steam_df: pd.DataFrame,
    layoffs_df: pd.DataFrame | None = None,
    events_df: pd.DataFrame | None = None,
    on_range_selected=None,
) -> TimelineResult:
    """Build the two-panel timeline.

    ``on_range_selected`` is called as ``on_range_selected(start_month, end_month)``
    with inclusive YYYY-MM strings. The returned selector is also stored on
    ``figure.span_selector``.
    """
    if steam_df is None or len(steam_df) == 0:
        raise ValueError("steam_df must contain at least one month")
    steam = _prepare_monthly(steam_df, "releases")
    layoffs = None
    if layoffs_df is not None and len(layoffs_df) > 0:
        layoffs = _prepare_monthly(layoffs_df, "layoffs")
    events = _prepare_events(events_df)

    figure, (upper, lower) = plt.subplots(
        2,
        1,
        sharex=True,
        figsize=(11, 7),
        gridspec_kw={"height_ratios": [1.2, 1]},
    )
    x_values = [_month_start(month) for month in steam["month"]]
    upper.plot(x_values, steam["releases"], color="#1f4e79", linewidth=1.4, label="Steam releases")
    upper.set_ylabel("Steam titles per month")
    upper.legend(loc="upper left", frameon=False)
    upper.grid(True, axis="y", alpha=0.3)
    coverage = f"{steam['month'].iloc[0]} to {steam['month'].iloc[-1]}"
    figure.suptitle(f"Steam releases and gaming layoffs, {coverage}", fontsize=13, y=0.98)

    if layoffs is None:
        lower.set_yticks([])
        for spine in ("left", "right", "top"):
            lower.spines[spine].set_visible(False)
        lower.text(0.5, 0.55, _AWAITING, transform=lower.transAxes, ha="center", va="center", fontsize=12)
    else:
        plotted = layoffs.dropna(subset=["layoffs"])
        if len(plotted) == 0:
            lower.text(0.5, 0.55, _AWAITING, transform=lower.transAxes, ha="center", va="center", fontsize=12)
        else:
            layoff_x = [_month_start(month) for month in plotted["month"]]
            lower.bar(
                layoff_x,
                plotted["layoffs"],
                width=20,
                color="#9c2f2f",
                label="Reported layoffs",
                align="center",
            )
            lower.set_ylabel("Jobs cut per month")
            lower.legend(loc="upper left", frameon=False)
            lower.grid(True, axis="y", alpha=0.3)
    _draw_events(lower, events)
    lower.set_xlabel("Month")
    locator = mdates.AutoDateLocator()
    formatter = mdates.ConciseDateFormatter(locator)
    upper.xaxis.set_major_locator(locator)
    upper.xaxis.set_major_formatter(formatter)

    footnote = (
        "Steam titles per month in this snapshot. A month drawn at zero is an empty month "
        "inside the cleaned table. This is not a count of games released on every platform."
    )
    figure.text(0.01, 0.005, footnote, fontsize=8, color="#333333", va="bottom")
    stats = figure.text(0.06, 0.935, "", fontsize=8, va="top", color="#222222")
    figure.tight_layout(rect=(0, 0.04, 1, 0.88))
    # Layoff or event dates must not widen the shared axis past the Steam table.
    first_month = steam["month"].iloc[0]
    last_month = steam["month"].iloc[-1]
    pad = timedelta(days=15)
    upper.set_xlim(_month_start(first_month) - pad, _month_start(last_month) + pad)

    lookup = dict(zip(steam["month"], steam["releases"].astype(int)))
    hover = upper.annotate(
        "",
        xy=(0, 0),
        xytext=(12, 12),
        textcoords="offset points",
        bbox={"boxstyle": "round", "fc": "white", "ec": "#1f4e79", "alpha": 0.95},
        fontsize=8,
    )
    hover.set_visible(False)

    def on_hover(event) -> None:
        if event.inaxes is not upper or event.xdata is None:
            if hover.get_visible():
                hover.set_visible(False)
                figure.canvas.draw_idle()
            return
        month = str(_timestamp_from_mpl(event.xdata).to_period("M"))
        if month not in lookup:
            hover.set_visible(False)
            figure.canvas.draw_idle()
            return
        releases = lookup[month]
        hover.xy = (_month_start(month), releases)
        hover.set_text(f"{month} · {releases} Steam titles")
        hover.set_visible(True)
        figure.canvas.draw_idle()

    def on_select(xmin: float, xmax: float) -> None:
        start, end = span_to_months(xmin, xmax)
        clipped = clip_month_span(start, end, first_month, last_month)
        if clipped is None:
            return
        start, end = clipped
        stats.set_text(format_summary(selection_summary(steam, start, end), full_series=False))
        figure.canvas.draw_idle()
        if on_range_selected is not None:
            on_range_selected(start, end)

    full = selection_summary(steam, steam["month"].iloc[0], steam["month"].iloc[-1])
    stats.set_text(format_summary(full, full_series=True))

    selector = SpanSelector(
        upper,
        on_select,
        "horizontal",
        useblit=False,
        props={"alpha": 0.25, "facecolor": "#f2c14e"},
        interactive=False,
        drag_from_anywhere=True,
    )
    figure.span_selector = selector
    figure._hover_annotation = hover
    figure.canvas.mpl_connect("motion_notify_event", on_hover)
    figure._on_hover = on_hover
    figure._on_select = on_select
    return TimelineResult(figure=figure, selector=selector, on_select=on_select)


def _prepare_events(events_df: pd.DataFrame | None) -> pd.DataFrame | None:
    if events_df is None or len(events_df) == 0:
        return None
    if "label" not in events_df.columns or "month" not in events_df.columns:
        raise ValueError("events_df must have columns 'month' and 'label'")
    events = events_df.copy()
    events["month"] = events["month"].map(_as_month)
    events["label"] = events["label"].astype(str)
    return events.reset_index(drop=True)


def _draw_events(axis: Axes, events: pd.DataFrame | None) -> None:
    if events is None:
        return
    _, ymax = axis.get_ylim()
    for row in events.itertuples(index=False):
        when = _month_start(row.month)
        axis.axvline(when, color="#666666", linewidth=0.8, linestyle="--")
        axis.text(when, ymax, f" {row.label}", rotation=90, va="top", ha="left", fontsize=7, color="#333333")


def save_steam_only(monthly_csv: str, output_path: str) -> TimelineResult:
    steam = pd.read_csv(monthly_csv, dtype={"month": str})
    result = create_timeline(steam)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    result.figure.savefig(output, dpi=120)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Draw View A. Layoff and event files are optional.")
    parser.add_argument("--monthly", required=True, help="steam_monthly.csv with columns month, releases")
    parser.add_argument("--layoffs", default=None, help="Optional CSV with columns month, layoffs")
    parser.add_argument("--events", default=None, help="Optional CSV with columns month, label")
    parser.add_argument("--output", required=True, help="PNG path")
    args = parser.parse_args()
    steam = pd.read_csv(args.monthly, dtype={"month": str})
    layoffs = pd.read_csv(args.layoffs) if args.layoffs else None
    events = pd.read_csv(args.events) if args.events else None
    result = create_timeline(steam, layoffs_df=layoffs, events_df=events)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    result.figure.savefig(output, dpi=120)
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
