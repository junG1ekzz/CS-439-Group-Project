"""Turn parsed release months into a continuous monthly count table."""

from __future__ import annotations

from typing import Mapping

import pandas as pd

# A one-title month falling to zero is the sparse 1990s catalog, not a
# broken scrape. The snapshot boundary in this file is a drop from a
# high-volume month (about 1,700 titles) that never comes back.
MIN_COLLAPSE_FROM = 20
DROP_FRACTION = 0.1
RECOVERY_FRACTION = 0.5


def month_range(start: str, end: str) -> list[str]:
    """Inclusive list of YYYY-MM strings from start through end."""
    if start > end:
        raise ValueError(f"start month {start} is after end month {end}")
    cursor = pd.Period(start, freq="M")
    last = pd.Period(end, freq="M")
    months: list[str] = []
    while cursor <= last:
        months.append(str(cursor))
        cursor += 1
    return months


def find_coverage_end(counts: Mapping[str, int]) -> tuple[str, dict]:
    """Return the last month that should be treated as observed.

    Months after a permanent collapse are omitted instead of stored as
    zero releases. A collapse is the first month C with at least
    MIN_COLLAPSE_FROM titles whose next month is below DROP_FRACTION of
    C and no later month returns to RECOVERY_FRACTION of C.
    """
    if not counts:
        raise ValueError("cannot determine coverage from an empty count map")

    start = min(counts)
    end = max(counts)
    calendar = month_range(start, end)
    present = {month: int(counts.get(month, 0)) for month in calendar}

    collapse = None
    for index, month in enumerate(calendar[:-1]):
        current = present[month]
        nxt = present[calendar[index + 1]]
        if current < MIN_COLLAPSE_FROM:
            continue
        if nxt >= DROP_FRACTION * current:
            continue
        later_max = max(present[name] for name in calendar[index + 1 :])
        if later_max >= RECOVERY_FRACTION * current:
            continue
        collapse = {
            "last_covered_month": month,
            "last_covered_count": current,
            "next_month": calendar[index + 1],
            "next_count": nxt,
            "later_max": later_max,
        }
        break

    if collapse is None:
        covered_end = end
        detail = {
            "last_covered_month": end,
            "rule": "no permanent drop; coverage runs through the latest parsed month",
        }
    else:
        covered_end = collapse["last_covered_month"]
        detail = {
            **collapse,
            "rule": (
                f"Coverage ends at {covered_end} because {collapse['next_month']} "
                f"falls below {DROP_FRACTION:.0%} of that month and no later month "
                f"returns to {RECOVERY_FRACTION:.0%} of it."
            ),
        }
    detail["coverage_start_candidate"] = start
    detail["latest_parsed_month"] = end
    return covered_end, detail


def zero_fill(counts: Mapping[str, int], start: str, end: str) -> pd.DataFrame:
    """Build month, releases for every month from start through end.

    A month inside this window with no retained games is 0. Months outside
    the window are not added.
    """
    rows = [{"month": month, "releases": int(counts.get(month, 0))} for month in month_range(start, end)]
    frame = pd.DataFrame(rows)
    if int(frame["releases"].sum()) != sum(int(counts.get(month, 0)) for month in frame["month"]):
        raise RuntimeError("monthly totals do not match the counts inside the coverage window")
    return frame

