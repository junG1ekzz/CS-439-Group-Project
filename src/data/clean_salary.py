"""BLS OEWS Software Developer Salary & Occupation Context Cleaner.

Reads `data/raw/industry_data/bls_combined_data.csv` (and optionally any
`national_M{year}_dl.xlsx` files if provided), extracts Software Developers
(SOC `15-1252` / `151252`) and companion computer-occupation rows, converts
suppressed entries to NaN, and writes `data/processed/salary_annual.parquet`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

RAW_BLS_CSV = Path('data/raw/industry_data/bls_combined_data.csv')
OUT_SALARY = Path('data/processed/salary_annual.parquet')


def _format_soc(val: object) -> str:
    s = str(val).strip()
    if '-' in s:
        return s
    if len(s) == 6 and s.isdigit():
        return f'{s[:2]}-{s[2:]}'
    return s


def clean_bls_combined_df(df: pd.DataFrame) -> pd.DataFrame:
    """Clean `bls_combined_data.csv` keeping populated annual records (2019+)."""
    work = df.copy()
    work['occ_code'] = work['OCC_CODE'].apply(_format_soc)
    work['occ_title'] = work['OCC_TITLE'].astype('string').str.strip()
    work['year'] = pd.to_numeric(work['YEAR'], errors='coerce').astype('Int64')
    work['employment'] = pd.to_numeric(work['employment'], errors='coerce')
    work['mean_wage'] = pd.to_numeric(work['annual_mean_wage'], errors='coerce')
    work['median_wage'] = pd.to_numeric(work['annual_median_wage'], errors='coerce')
    work['p25_wage'] = pd.to_numeric(work.get('annual_25th_percentile'), errors='coerce')
    work['p75_wage'] = pd.to_numeric(work.get('annual_75th_percentile'), errors='coerce')

    # Drop unpopulated pre-2019 SOC rows where all wage/employment values are NaN
    work = work[work['median_wage'].notna() | work['mean_wage'].notna()].copy()
    work['year'] = work['year'].astype(int)
    work['ref_date'] = pd.to_datetime(work['year'].astype(str) + '-05-01')

    cols = [
        'ref_date',
        'year',
        'occ_code',
        'occ_title',
        'median_wage',
        'mean_wage',
        'p25_wage',
        'p75_wage',
        'employment',
    ]
    return work[cols].sort_values(['occ_code', 'year']).reset_index(drop=True)


def salary_monthly(salary: pd.DataFrame, months: Iterable[pd.Timestamp], soc: str = '15-1252') -> pd.Series:
    """Expand annual salary to monthly step values without interpolation (May reference)."""
    months_idx = pd.DatetimeIndex(months)
    sub = salary[salary['occ_code'] == soc].copy()
    if sub.empty:
        return pd.Series(np.nan, index=months_idx, name='salary')
    s = sub.drop_duplicates(subset=['ref_date']).sort_values('ref_date').set_index('ref_date')['median_wage']
    return s.reindex(s.index.union(months_idx)).ffill().reindex(months_idx).rename('salary')


def main(
    raw_path: Path | str = RAW_BLS_CSV,
    out_path: Path | str = OUT_SALARY,
) -> pd.DataFrame:
    src = Path(raw_path)
    if not src.exists():
        raise FileNotFoundError(f'BLS combined CSV not found at {src}')

    raw_df = pd.read_csv(src)
    cleaned = clean_bls_combined_df(raw_df)

    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_parquet(dst, index=False)

    sw = cleaned[cleaned['occ_code'] == '15-1252']
    print(
        f'[clean_salary] Saved {len(cleaned)} occupation-year rows -> {dst}; '
        f'Software Developers (15-1252): {len(sw)} years ({sw["year"].min()}-{sw["year"].max()})'
    )
    return cleaned


if __name__ == '__main__':
    main()
