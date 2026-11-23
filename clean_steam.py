"""Clean the Fronkon Games Steam games.csv without modifying the raw file.

The raw header and the rules below were fixed only after reading this file:
every data row has 40 fields, the header has 39 because ``Discount`` and
``DLC count`` are concatenated, AppID is unique, and every release date
uses an English ``Mon D, YYYY`` form.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

from steam_timeline.aggregate_monthly import find_coverage_end, month_range, zero_fill

# Columns kept for the monthly count and for Caleb's genre, price, and review work.
KEPT_COLUMNS = [
    "AppID",
    "Name",
    "Release date",
    "Price",
    "Positive",
    "Negative",
    "Genres",
    "Tags",
    "Categories",
    "Developers",
    "Publishers",
]

BROKEN_HEADER_FIELD = "DiscountDLC count"
REPAIRED_PAIR = ("Discount", "DLC count")

_MONTHS = {
    name: index
    for index, name in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        start=1,
    )
}
_DATE_RE = re.compile(r"^([A-Za-z]{3})\s+(\d{1,2}),?\s+(\d{4})$")
# Word match, so "DLC Quest" stays and "Playtesting" is not treated as a playtest app.
_NAME_EXCLUSION = re.compile(r"\b(?:playtest|demo|soundtrack)\b", re.IGNORECASE)
# Steam's store dates before 2003 are original release dates, not store activity.
COVERAGE_START = datetime(2003, 1, 1)
COVERAGE_START_MONTH = "2003-01"

CLEANED_COLUMNS = [
    "AppID",
    "Name",
    "release_date",
    "release_month",
    "Price",
    "Positive",
    "Negative",
    "Genres",
    "Tags",
    "Categories",
    "Developers",
    "Publishers",
]


def parse_release_date(value: object) -> datetime | None:
    """Parse ``Mon D, YYYY``. Any other shape, including year-only, is invalid."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    match = _DATE_RE.match(text)
    if match is None:
        return None
    month = _MONTHS.get(match.group(1).title())
    if month is None:
        return None
    day = int(match.group(2))
    year = int(match.group(3))
    try:
        return datetime(year, month, day)
    except ValueError:
        return None


def resolve_header(header: list[str], data_width: int) -> tuple[list[str], str]:
    """Repair the known broken header in memory. Never rewrite the source file."""
    if BROKEN_HEADER_FIELD in header and data_width == len(header) + 1:
        names: list[str] = []
        for field in header:
            if field == BROKEN_HEADER_FIELD:
                names.extend(REPAIRED_PAIR)
            else:
                names.append(field)
        if len(names) != data_width:
            raise ValueError(
                f"header repair produced {len(names)} names for rows of width {data_width}"
            )
        return names, (
            "The raw header field 'DiscountDLC count' is one token, and every data "
            "row has one extra field. Names are split into Discount and DLC count "
            "while reading. The raw CSV is not modified."
        )
    if data_width != len(header):
        raise ValueError(
            f"header has {len(header)} fields but data rows have {data_width}; "
            "this is not the inspected DiscountDLC count mismatch"
        )
    return list(header), "Header field count matches data rows. No header repair was applied."


def inspect_csv_layout(path: Path) -> tuple[list[str], int, int]:
    """Read every data row and require one shared field count.

    The header repair depends on that width. Checking only the first row
    would hide a later short or long row.
    """
    import csv
    from collections import Counter

    widths: Counter[int] = Counter()
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValueError(f"{path} has no header row") from exc
        for row in reader:
            widths[len(row)] += 1
    if not widths:
        raise ValueError(f"{path} has a header but no data rows")
    if len(widths) != 1:
        detail = ", ".join(f"{width} fields x {count}" for width, count in sorted(widths.items()))
        raise ValueError(f"{path} has inconsistent data-row widths: {detail}")
    width, count = next(iter(widths.items()))
    return header, width, count


def load_games_csv(path: str | Path) -> tuple[pd.DataFrame, dict]:
    """Load the columns this task needs. The file at ``path`` is only opened for reading."""
    source = Path(path)
    before = source.stat().st_mtime_ns
    header, width, scanned_rows = inspect_csv_layout(source)
    names, header_note = resolve_header(header, width)
    missing = [column for column in KEPT_COLUMNS if column not in names]
    if missing:
        raise ValueError(f"required columns are absent after header resolution: {missing}")

    frame = pd.read_csv(
        source,
        skiprows=1,
        names=names,
        usecols=KEPT_COLUMNS,
        dtype=str,
        encoding="utf-8",
        keep_default_na=False,
    )
    frame = frame[KEPT_COLUMNS]
    if source.stat().st_mtime_ns != before:
        raise RuntimeError(f"raw file was modified while reading: {source}")
    report = {
        "source": str(source),
        "header_fields": len(header),
        "data_fields": width,
        "rows_scanned": scanned_rows,
        "header_rule": header_note,
        "rows_loaded": int(len(frame)),
    }
    return frame, report


def _exclusion_label(name: str) -> str | None:
    match = _NAME_EXCLUSION.search(name)
    if match is None:
        return None
    return match.group(0).lower()


def _duplicate_rule(blank_count: int, removed: int, conflict_count: int) -> str:
    if blank_count == 0:
        blank = "No blank AppID was removed."
    else:
        blank = f"{blank_count} rows with a blank AppID were removed."
    if removed == 0:
        duplicates = "No duplicate AppID was found, so no row was dropped for duplication."
    elif removed == 1:
        duplicates = "1 duplicate AppID row was removed by keeping the first row in file order."
    else:
        duplicates = f"{removed} duplicate AppID rows were removed by keeping the first row in file order."
    if removed:
        duplicates += (
            f" {conflict_count} of those AppIDs had different values in the kept columns; "
            "later rows were not merged."
        )
    return f"{blank} {duplicates} When an AppID repeats, the first row in file order is kept."


def deduplicate_appid(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Keep the first row for each AppID.

    This file was inspected before the rule was chosen: all 125,855 AppIDs
    were unique, so the rule drops nothing on the real CSV. Tests cover a
    repeated AppID. When kept columns disagree, the first row is still the
    one retained and the AppID is listed in the report.
    """
    if "AppID" not in frame.columns:
        raise ValueError("AppID column is required before deduplication")
    working = frame.copy()
    working["AppID"] = working["AppID"].astype(str).str.strip()
    blank = working["AppID"].eq("") | working["AppID"].str.lower().eq("nan")
    blank_count = int(blank.sum())
    working = working.loc[~blank].copy()

    duplicated_mask = working["AppID"].duplicated(keep=False)
    duplicate_ids = working.loc[duplicated_mask, "AppID"].unique().tolist()
    conflicts: list[str] = []
    compare_columns = [column for column in working.columns if column != "AppID"]
    for app_id, group in working.loc[duplicated_mask].groupby("AppID", sort=False):
        distinct = group[compare_columns].drop_duplicates()
        if len(distinct) > 1:
            conflicts.append(str(app_id))

    kept = working.drop_duplicates(subset=["AppID"], keep="first")
    removed = int(len(working) - len(kept))
    report = {
        "blank_appid_removed": blank_count,
        "duplicate_appids": [str(app_id) for app_id in duplicate_ids],
        "duplicate_rows_removed": removed,
        "conflicting_appids": conflicts,
        "rule": _duplicate_rule(blank_count, removed, len(conflicts)),
    }
    return kept.reset_index(drop=True), report


def build_tables(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Filter, aggregate, and return cleaned games, monthly counts, and the quality report."""
    deduped, duplicate_report = deduplicate_appid(frame)
    parsed = deduped.copy()
    parsed["parsed_date"] = parsed["Release date"].map(parse_release_date)
    invalid_mask = parsed["parsed_date"].isna()
    invalid_examples = (
        parsed.loc[invalid_mask, "Release date"].astype(str).value_counts().head(15).to_dict()
    )
    valid = parsed.loc[~invalid_mask].copy()

    valid["exclusion"] = valid["Name"].map(lambda name: _exclusion_label(str(name)))
    exclusion_counts = valid["exclusion"].dropna().value_counts().to_dict()
    retained = valid.loc[valid["exclusion"].isna()].copy()

    before_start = retained["parsed_date"] < COVERAGE_START
    rows_before_start = int(before_start.sum())
    retained = retained.loc[~before_start].copy()
    if len(retained) == 0:
        raise ValueError(f"no release dates on or after {COVERAGE_START_MONTH}")

    retained["release_month"] = retained["parsed_date"].map(lambda value: f"{value.year:04d}-{value.month:02d}")
    month_counts = retained["release_month"].value_counts().to_dict()
    coverage_end, coverage_detail = find_coverage_end(month_counts)
    coverage_start = COVERAGE_START_MONTH
    outside = retained["release_month"] > coverage_end
    outside_count = int(outside.sum())
    outside_by_month = retained.loc[outside, "release_month"].value_counts().sort_index().to_dict()
    in_window = retained.loc[~outside].copy()

    in_window["release_date"] = in_window["parsed_date"].map(lambda value: value.strftime("%Y-%m-%d"))
    for column in ("Price", "Positive", "Negative"):
        in_window[column] = pd.to_numeric(in_window[column], errors="coerce")

    cleaned = in_window[CLEANED_COLUMNS].reset_index(drop=True)
    covered_counts = cleaned["release_month"].value_counts().to_dict()
    monthly = zero_fill(covered_counts, coverage_start, coverage_end)

    if int(monthly["releases"].sum()) != len(cleaned):
        raise RuntimeError(
            f"monthly total {int(monthly['releases'].sum())} != cleaned rows {len(cleaned)}"
        )

    annual = (
        cleaned["release_month"]
        .str.slice(0, 4)
        .value_counts()
        .sort_index()
        .rename_axis("year")
        .reset_index(name="releases")
    )
    zero_months = monthly.loc[monthly["releases"].eq(0), "month"].tolist()
    report = {
        "rows_in_frame": int(len(frame)),
        "duplicates": duplicate_report,
        "invalid_dates": int(invalid_mask.sum()),
        "invalid_date_examples": {str(key): int(value) for key, value in invalid_examples.items()},
        "rows_before_start": rows_before_start,
        "name_exclusions": {str(key): int(value) for key, value in exclusion_counts.items()},
        "name_exclusion_rule": (
            "Drop a row when the name contains playtest, demo, or soundtrack as a whole word. "
            "DLC is not a name filter: the file has no type column, and a title such as "
            "'DLC Quest' is a game. The dataset author describes the file as published games "
            "without DLC, but thousands of rows are playtest apps."
        ),
        "coverage": coverage_detail,
        "coverage_start": coverage_start,
        "coverage_end": coverage_end,
        "months_in_table": int(len(monthly)),
        "rows_after_coverage_cut": outside_count,
        "rows_after_coverage_by_month": {str(key): int(value) for key, value in outside_by_month.items()},
        "cleaned_rows": int(len(cleaned)),
        "monthly_release_sum": int(monthly["releases"].sum()),
        "totals_match": True,
        "annual_releases": {str(row.year): int(row.releases) for row in annual.itertuples(index=False)},
        "zero_release_months": int(len(zero_months)),
        "zero_release_month_sample": zero_months[:8] + zero_months[-4:] if zero_months else [],
        "calendar_months": month_range(coverage_start, coverage_end)[:1]
        + month_range(coverage_start, coverage_end)[-1:],
    }
    return cleaned, monthly, report


def _date_shape_sentence(invalid_dates: int) -> str:
    if invalid_dates == 0:
        return "No row in this file had a release date outside that shape."
    if invalid_dates == 1:
        return "1 row had a release date outside that shape and was removed."
    return f"{invalid_dates} rows had a release date outside that shape and were removed."


def render_report(load_report: dict, table_report: dict) -> str:
    duplicates = table_report["duplicates"]
    annual_lines = "\n".join(
        f"| {year} | {count} |" for year, count in table_report["annual_releases"].items()
    )
    exclusion_lines = "\n".join(
        f"| {name} | {count} |" for name, count in sorted(table_report["name_exclusions"].items())
    ) or "| none | 0 |"
    return f"""# Steam release data quality

Source file: `{load_report.get("source", "in-memory frame")}`

## Record counts

| Step | Count |
| --- | ---: |
| Rows loaded | {load_report.get("rows_loaded", table_report["rows_in_frame"])} |
| Blank AppID removed | {duplicates["blank_appid_removed"]} |
| Duplicate AppID rows removed | {duplicates["duplicate_rows_removed"]} |
| Invalid release dates removed | {table_report["invalid_dates"]} |
| Name exclusions removed | {sum(table_report["name_exclusions"].values())} |
| Rows dated before {COVERAGE_START_MONTH} | {table_report["rows_before_start"]} |
| Rows dated after the coverage end | {table_report["rows_after_coverage_cut"]} |
| Rows in steam_cleaned.csv | {table_report["cleaned_rows"]} |
| Sum of steam_monthly.csv | {table_report["monthly_release_sum"]} |

The monthly sum matches the cleaned row count: {table_report["totals_match"]}.

## Header

Raw header fields: {load_report.get("header_fields", "n/a")}. Data fields: {load_report.get("data_fields", "n/a")}. Data rows scanned for width: {load_report.get("rows_scanned", "n/a")}.

{load_report.get("header_rule", "No separate load step.")}

## Duplicates

Duplicate AppIDs found: {len(duplicates["duplicate_appids"])}.
Conflicting AppIDs (same id, different kept columns): {len(duplicates["conflicting_appids"])}.

{duplicates["rule"]}

## Dates

Invalid dates: {table_report["invalid_dates"]}.
Examples: {json.dumps(table_report["invalid_date_examples"], ensure_ascii=False)}

A date is kept only when it matches an English month abbreviation, a day, and a four-digit year, and the day exists on that calendar. Year-only values and labels such as "Coming soon" are invalid. {_date_shape_sentence(table_report["invalid_dates"])}

## Name exclusions

{table_report["name_exclusion_rule"]}

| Excluded word | Rows |
| --- | ---: |
{exclusion_lines}

## Coverage

Observed candidate span before the tail cut: {table_report["coverage"].get("coverage_start_candidate")} through {table_report["coverage"].get("latest_parsed_month")}.

Monthly table: {table_report["coverage_start"]} through {table_report["coverage_end"]} ({table_report["months_in_table"]} months, including months with zero retained titles).

Release dates before {COVERAGE_START_MONTH} are left out ({table_report["rows_before_start"]} titles). {table_report["coverage"]["rule"]}

Rows dated after {table_report["coverage_end"]} are left out of both output tables, by month: {json.dumps(table_report["rows_after_coverage_by_month"])}.

Zero-release months inside the table: {table_report["zero_release_months"]}. Sample: {", ".join(table_report["zero_release_month_sample"]) or "none"}.

A zero inside the table means no retained title in this snapshot lists that month. Months before {COVERAGE_START_MONTH} are not in the table. Months after the coverage end are omitted.

## Annual release counts

Counts are retained titles after the filters above.

| Year | Releases |
| --- | ---: |
{annual_lines}

## What this file is not

This is a snapshot of apps listed when Fronkon Games scraped Steam. Delisted games are absent. The count is Steam store titles, not console, mobile, or live-service production. Playtest, demo, and soundtrack names are removed. The raw CSV is unchanged.
"""


def prepare(raw_path: str | Path, out_dir: str | Path) -> dict:
    """Write steam_cleaned.csv, steam_monthly.csv, and data_quality_report.md."""
    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    loaded, load_report = load_games_csv(raw_path)
    cleaned, monthly, table_report = build_tables(loaded)
    cleaned_path = destination / "steam_cleaned.csv"
    monthly_path = destination / "steam_monthly.csv"
    report_path = destination / "data_quality_report.md"
    cleaned.to_csv(cleaned_path, index=False)
    monthly.to_csv(monthly_path, index=False)
    report_path.write_text(render_report(load_report, table_report), encoding="utf-8")
    return {
        "cleaned": str(cleaned_path),
        "monthly": str(monthly_path),
        "report": str(report_path),
        "cleaned_rows": int(len(cleaned)),
        "monthly_rows": int(len(monthly)),
        "coverage_start": table_report["coverage_start"],
        "coverage_end": table_report["coverage_end"],
        "monthly_release_sum": table_report["monthly_release_sum"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean the Steam games CSV and write monthly release counts.")
    parser.add_argument("--raw", required=True, help="Path to the unmodified games.csv")
    parser.add_argument("--out-dir", required=True, help="Directory for the cleaned CSV, monthly CSV, and report")
    args = parser.parse_args()
    result = prepare(args.raw, args.out_dir)
    print(
        f"cleaned_rows={result['cleaned_rows']} months={result['monthly_rows']} "
        f"coverage={result['coverage_start']}..{result['coverage_end']} "
        f"sum={result['monthly_release_sum']}"
    )
    print(f"wrote {result['cleaned']}")
    print(f"wrote {result['monthly']}")
    print(f"wrote {result['report']}")


if __name__ == "__main__":
    main()
