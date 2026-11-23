import tempfile
import unittest
from pathlib import Path

import pandas as pd

from steam_timeline.clean_steam import (
    BROKEN_HEADER_FIELD,
    KEPT_COLUMNS,
    build_tables,
    load_games_csv,
    parse_release_date,
    prepare,
    resolve_header,
)


FULL_NAMES = [
    "AppID",
    "Name",
    "Release date",
    "Estimated owners",
    "Peak CCU",
    "Required age",
    "Price",
    "Discount",
    "DLC count",
    "About the game",
    "Supported languages",
    "Full audio languages",
    "Reviews",
    "Header image",
    "Website",
    "Support url",
    "Support email",
    "Windows",
    "Mac",
    "Linux",
    "Metacritic score",
    "Metacritic url",
    "User score",
    "Positive",
    "Negative",
    "Score rank",
    "Achievements",
    "Recommendations",
    "Notes",
    "Average playtime forever",
    "Average playtime two weeks",
    "Median playtime forever",
    "Median playtime two weeks",
    "Developers",
    "Publishers",
    "Categories",
    "Genres",
    "Tags",
    "Screenshots",
    "Movies",
]


def broken_header() -> list[str]:
    names = []
    for field in FULL_NAMES:
        if field == "Discount":
            names.append(BROKEN_HEADER_FIELD)
        elif field == "DLC count":
            continue
        else:
            names.append(field)
    return names


def data_row(app_id: str, name: str, release: str, genres: str = "Adventure") -> list[str]:
    row = [""] * 40
    row[0] = app_id
    row[1] = name
    row[2] = release
    row[6] = "9.99"
    row[7] = "0"
    row[8] = "1"
    row[23] = "10"
    row[24] = "2"
    row[33] = "Studio"
    row[34] = "Publisher"
    row[35] = "Single-player"
    row[36] = genres
    row[37] = "Indie"
    return row


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    import csv

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


class ParseDateTests(unittest.TestCase):
    def test_full_date(self):
        self.assertEqual(parse_release_date("Aug 1, 2023"), __import__("datetime").datetime(2023, 8, 1))

    def test_missing_and_impossible_dates(self):
        self.assertIsNone(parse_release_date(""))
        self.assertIsNone(parse_release_date("Coming soon"))
        self.assertIsNone(parse_release_date("2020"))
        self.assertIsNone(parse_release_date("Feb 30, 2020"))
        self.assertIsNone(parse_release_date(None))


class HeaderTests(unittest.TestCase):
    def test_repairs_inspected_mismatch(self):
        names, note = resolve_header(broken_header(), 40)
        self.assertEqual(names, FULL_NAMES)
        self.assertIn("not modified", note)

    def test_rejects_an_unknown_width_mismatch(self):
        with self.assertRaises(ValueError):
            resolve_header(["AppID", "Name"], 5)

    def test_load_aligns_genres_and_leaves_the_file_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.csv"
            original = None
            write_csv(path, broken_header(), [data_row("10", "Example", "Jan 2, 2020", "RPG")])
            original = path.read_bytes()
            frame, report = load_games_csv(path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(frame.loc[0, "Genres"], "RPG")
            self.assertEqual(frame.loc[0, "Price"], "9.99")
            self.assertEqual(report["header_fields"], 39)
            self.assertEqual(report["data_fields"], 40)
            self.assertEqual(list(frame.columns), KEPT_COLUMNS)

    def test_inconsistent_row_widths_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.csv"
            short = data_row("11", "Short", "Jan 2, 2020")
            short.pop()
            write_csv(path, broken_header(), [data_row("10", "Example", "Jan 2, 2020"), short])
            with self.assertRaises(ValueError) as caught:
                load_games_csv(path)
            self.assertIn("inconsistent data-row widths", str(caught.exception))


class TableTests(unittest.TestCase):
    def frame_from_rows(self, rows: list[tuple[str, str, str]]) -> pd.DataFrame:
        records = []
        for app_id, name, release in rows:
            records.append(
                {
                    "AppID": app_id,
                    "Name": name,
                    "Release date": release,
                    "Price": "1.00",
                    "Positive": "3",
                    "Negative": "1",
                    "Genres": "Indie",
                    "Tags": "Indie",
                    "Categories": "Single-player",
                    "Developers": "Studio",
                    "Publishers": "Publisher",
                }
            )
        return pd.DataFrame(records)

    def test_duplicate_appid_keeps_the_first_row_and_reports_the_conflict(self):
        frame = self.frame_from_rows(
            [
                ("7", "First Title", "Jan 15, 2020"),
                ("7", "Second Title", "Mar 2, 2020"),
                ("8", "Other", "Jan 20, 2020"),
            ]
        )
        cleaned, monthly, report = build_tables(frame)
        self.assertEqual(cleaned["Name"].tolist(), ["First Title", "Other"])
        self.assertEqual(report["duplicates"]["duplicate_rows_removed"], 1)
        self.assertEqual(report["duplicates"]["conflicting_appids"], ["7"])
        self.assertEqual(int(monthly["releases"].sum()), len(cleaned))

    def test_invalid_dates_are_removed(self):
        frame = self.frame_from_rows(
            [
                ("1", "Kept", "Jan 15, 2020"),
                ("2", "Soon", "Coming soon"),
                ("3", "Year only", "2020"),
                ("4", "Blank", ""),
            ]
        )
        cleaned, monthly, report = build_tables(frame)
        self.assertEqual(cleaned["AppID"].tolist(), ["1"])
        self.assertEqual(report["invalid_dates"], 3)
        self.assertEqual(int(monthly.loc[monthly["month"].eq("2020-01"), "releases"].iloc[0]), 1)

    def test_name_filter_keeps_a_game_with_dlc_in_the_title(self):
        frame = self.frame_from_rows(
            [
                ("1", "DLC Quest", "Jan 15, 2020"),
                ("2", "Space Playtest", "Jan 16, 2020"),
                ("3", "Horror Demo", "Jan 17, 2020"),
                ("4", "Hero Soundtrack", "Jan 18, 2020"),
            ]
        )
        cleaned, _, report = build_tables(frame)
        self.assertEqual(cleaned["Name"].tolist(), ["DLC Quest"])
        self.assertEqual(report["name_exclusions"]["playtest"], 1)
        self.assertEqual(report["name_exclusions"]["demo"], 1)
        self.assertEqual(report["name_exclusions"]["soundtrack"], 1)

    def test_dates_before_2003_are_left_out(self):
        frame = self.frame_from_rows(
            [
                ("1", "Postal", "Nov 14, 1997"),
                ("2", "Day of Defeat", "May 1, 2003"),
                ("3", "Half-Life 2", "Nov 16, 2004"),
            ]
        )
        cleaned, monthly, report = build_tables(frame)
        self.assertEqual(cleaned["Name"].tolist(), ["Day of Defeat", "Half-Life 2"])
        self.assertEqual(report["rows_before_start"], 1)
        self.assertEqual(monthly["month"].iloc[0], "2003-01")
        self.assertEqual(int(monthly.loc[monthly["month"].eq("2003-01"), "releases"].iloc[0]), 0)
        self.assertEqual(int(monthly.loc[monthly["month"].eq("2003-05"), "releases"].iloc[0]), 1)

    def test_empty_month_inside_coverage_is_zero_and_the_tail_is_omitted(self):
        rows = []
        app = 1
        for month, day_count in (
            (1, 30),
            (2, 30),
            (4, 30),
            (5, 30),
            (6, 30),
            (7, 2),
            (8, 1),
        ):
            for day in range(1, day_count + 1):
                rows.append((str(app), f"Game {app}", f"{_month_name(month)} {min(day, 28)}, 2020"))
                app += 1
        # March has no rows. July and August are the unrecovered tail.
        cleaned, monthly, report = build_tables(self.frame_from_rows(rows))
        self.assertEqual(report["coverage_end"], "2020-06")
        self.assertEqual(report["rows_after_coverage_cut"], 3)
        march = monthly.loc[monthly["month"].eq("2020-03"), "releases"]
        self.assertEqual(int(march.iloc[0]), 0)
        self.assertNotIn("2020-07", set(monthly["month"]))
        self.assertEqual(int(monthly["releases"].sum()), len(cleaned))
        self.assertEqual(cleaned["release_month"].min(), "2020-01")
        self.assertEqual(cleaned["release_month"].max(), "2020-06")

    def test_prepare_writes_matching_totals(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "games.csv"
            out = Path(tmp) / "processed"
            write_csv(
                raw,
                broken_header(),
                [
                    data_row("1", "One", "Jan 5, 2020"),
                    data_row("1", "Duplicate", "Feb 5, 2020"),
                    data_row("2", "Two", "Mar 5, 2020"),
                    data_row("3", "Soon", "Coming soon"),
                ],
            )
            before = raw.read_bytes()
            result = prepare(raw, out)
            self.assertEqual(raw.read_bytes(), before)
            cleaned = pd.read_csv(result["cleaned"], dtype=str)
            monthly = pd.read_csv(result["monthly"], dtype={"month": str})
            self.assertEqual(int(monthly["releases"].sum()), len(cleaned))
            self.assertEqual(set(cleaned["Name"]), {"One", "Two"})
            self.assertTrue((out / "data_quality_report.md").exists())
            report = (out / "data_quality_report.md").read_text(encoding="utf-8")
            self.assertIn("1 duplicate AppID row was removed", report)
            self.assertNotIn("No duplicate AppID was found", report)
            self.assertIn("1 row had a release date outside that shape and was removed", report)
            self.assertNotIn("No row in this file had a release date outside that shape", report)


def _month_name(month: int) -> str:
    return ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][month - 1]


if __name__ == "__main__":
    unittest.main()
