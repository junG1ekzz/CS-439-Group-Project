"""Steam Games Dataset cleaning and monthly supply measures.

Produces `data/processed/steam_monthly.parquet` with columns:
- month: first day of month (pd.Timestamp)
- releases: count of games released that month
- new_developers: developers appearing for the first time in the dataset
- releases_per_developer: releases divided by distinct active developers that month
- low_engagement_share: share of releases with fewer than 10 total reviews
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

RAW_STEAM_PARQUET = Path('data/raw/steam/steam_games.parquet')
OUT_STEAM_MONTHLY = Path('data/processed/steam_monthly.parquet')

_NON_GAME_RE = re.compile(r'\b(?:playtest|demo|soundtrack)\b', re.IGNORECASE)
_MIN_COVERAGE_COLLAPSE = 200  # High-volume month (>200) dropping below 10% marks snapshot end


def _extract_developers(val: object) -> list[str]:
    """Normalize developer field (ndarray, list, or comma-separated string) to stripped names."""
    if val is None:
        return []
    if isinstance(val, (list, tuple, np.ndarray)):
        items = val
    elif isinstance(val, float) and pd.isna(val):
        return []
    else:
        items = str(val).split(',')
    return [str(d).strip() for d in items if str(d).strip()]


def find_snapshot_end(monthly_counts: pd.Series) -> pd.Timestamp | None:
    """Detect trailing incomplete month where release volume collapses at snapshot boundary."""
    if monthly_counts.empty:
        return None
    s = monthly_counts.sort_index()
    for i in range(len(s) - 1):
        curr_val = s.iloc[i]
        next_val = s.iloc[i + 1]
        if curr_val >= _MIN_COVERAGE_COLLAPSE and next_val < curr_val * 0.15:
            remainder = s.iloc[i + 1:]
            if (remainder < curr_val * 0.5).all():
                return pd.Timestamp(s.index[i])
    return pd.Timestamp(s.index[-1])


def clean_steam_df(
    df: pd.DataFrame,
    exclude_non_games: bool = True,
    drop_trailing_incomplete: bool = True,
) -> pd.DataFrame:
    """Clean raw Steam dataframe and compute monthly release & supply measures."""
    cols_map = {c.lower(): c for c in df.columns}

    def _col(name: str) -> str:
        if name.lower() in cols_map:
            return cols_map[name.lower()]
        raise KeyError(f'Missing expected column {name!r} in Steam dataframe')

    appid_col = _col('appID')
    name_col = _col('name')
    date_col = _col('release_date')
    dev_col = _col('developers')
    pos_col = _col('positive')
    neg_col = _col('negative')

    work = df[[appid_col, name_col, date_col, dev_col, pos_col, neg_col]].copy()
    work.columns = ['appID', 'name', 'release_date', 'developers', 'positive', 'negative']

    # Drop invalid/missing AppIDs and deduplicate
    work = work[work['appID'].notna()].copy()
    work['appID'] = work['appID'].astype(str).str.strip()
    work = work[work['appID'] != ''].drop_duplicates(subset=['appID'], keep='first')

    # Parse release dates; drop entries without a valid date
    work['parsed_date'] = pd.to_datetime(work['release_date'], format='mixed', errors='coerce')
    work = work[work['parsed_date'].notna()].copy()

    # Drop non-game entries (playtests, demos, soundtracks)
    if exclude_non_games:
        mask = work['name'].fillna('').astype(str).str.contains(_NON_GAME_RE)
        work = work[~mask].copy()

    work['month'] = work['parsed_date'].dt.to_period('M').dt.to_timestamp()
    work['total_reviews'] = (
        pd.to_numeric(work['positive'], errors='coerce').fillna(0)
        + pd.to_numeric(work['negative'], errors='coerce').fillna(0)
    )
    work['low_engagement'] = work['total_reviews'] < 10
    work['dev_list'] = work['developers'].apply(_extract_developers)

    # Sort chronologically so first appearance of each developer is accurate across history
    work = work.sort_values(['parsed_date', 'appID']).reset_index(drop=True)

    # Detect incomplete trailing snapshot boundary before aggregating
    raw_counts = work.groupby('month')['appID'].count()
    if drop_trailing_incomplete:
        cutoff = find_snapshot_end(raw_counts)
        if cutoff is not None:
            work = work[work['month'] <= cutoff].copy()

    seen_devs: set[str] = set()
    rows = []
    for month, grp in work.groupby('month', sort=True):
        releases = int(len(grp))
        active_devs: set[str] = set()
        new_devs = 0
        for devs in grp['dev_list']:
            for d in devs:
                active_devs.add(d)
                if d not in seen_devs:
                    seen_devs.add(d)
                    new_devs += 1

        releases_per_dev = (releases / len(active_devs)) if active_devs else np.nan
        low_eng_share = float(grp['low_engagement'].mean()) if releases > 0 else np.nan
        rows.append({
            'month': pd.Timestamp(month),
            'releases': releases,
            'new_developers': int(new_devs),
            'releases_per_developer': float(releases_per_dev),
            'low_engagement_share': float(low_eng_share),
        })

    out = pd.DataFrame(rows).sort_values('month').reset_index(drop=True)
    return out


def main(
    raw_path: Path | str = RAW_STEAM_PARQUET,
    out_path: Path | str = OUT_STEAM_MONTHLY,
) -> pd.DataFrame:
    """Load raw Steam dataset, compute monthly supply measures, and save parquet."""
    src = Path(raw_path)
    if not src.exists():
        raise FileNotFoundError(f'Raw Steam dataset not found at {src}')

    cols = ['appID', 'name', 'release_date', 'developers', 'positive', 'negative']
    raw_df = pd.read_parquet(src, columns=cols)
    monthly = clean_steam_df(raw_df)

    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    monthly.to_parquet(dst, index=False)

    recent = monthly[monthly['month'] >= '2020-01-01']
    print(f'[clean_steam] Saved {len(monthly)} months ({monthly["month"].min().date()} to {monthly["month"].max().date()}) -> {dst}')
    print(f'[clean_steam] 2020+ months: {len(recent)}, mean releases/mo: {recent["releases"].mean():.1f}, mean low-engagement share: {recent["low_engagement_share"].mean():.1%}')
    return monthly


if __name__ == '__main__':
    main()
