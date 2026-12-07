"""Software Development Job Postings cleaning script (Indeed Hiring Lab).

Aggregates the daily U.S. Software Development Job Postings Index (Feb 1, 2020 = 100)
to monthly means and verifies the Feb 2020 baseline (~100).

Produces `data/processed/postings_monthly.parquet`.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

RAW_POSTINGS_CSV = Path(
    'data/raw/industry_data/Indeed Hiring Lab - Job Postings Tracker - software_development_postings_US.csv'
)
OUT_POSTINGS_MONTHLY = Path('data/processed/postings_monthly.parquet')


def clean_postings_df(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate daily Indeed postings index to monthly means."""
    work = df.copy()
    work['date'] = pd.to_datetime(work['date'], errors='coerce')
    work = work[work['date'].notna()].copy()
    work['indeed_job_postings_index'] = pd.to_numeric(
        work['indeed_job_postings_index'], errors='coerce'
    )
    work['month'] = work['date'].dt.to_period('M').dt.to_timestamp()

    total_df = work[work['variable'].str.lower() == 'total postings']
    new_df = work[work['variable'].str.lower() == 'new postings']

    total_m = total_df.groupby('month')['indeed_job_postings_index'].mean().rename('postings_index')
    new_m = new_df.groupby('month')['indeed_job_postings_index'].mean().rename('new_postings_index')

    out = pd.concat([total_m, new_m], axis=1).reset_index().sort_values('month').reset_index(drop=True)
    return out


def main(
    raw_path: Path | str = RAW_POSTINGS_CSV,
    out_path: Path | str = OUT_POSTINGS_MONTHLY,
) -> pd.DataFrame:
    src = Path(raw_path)
    if not src.exists():
        raise FileNotFoundError(f'Indeed postings CSV not found at {src}')

    raw_df = pd.read_csv(src)
    monthly = clean_postings_df(raw_df)

    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    monthly.to_parquet(dst, index=False)

    feb_row = monthly[monthly['month'] == pd.Timestamp('2020-02-01')]
    feb_val = feb_row['postings_index'].iloc[0] if not feb_row.empty else float('nan')
    print(
        f'[clean_postings] Saved {len(monthly)} months '
        f'({monthly["month"].min().date()} to {monthly["month"].max().date()}); '
        f'Feb 2020 mean = {feb_val:.2f} -> {dst}'
    )
    return monthly


if __name__ == '__main__':
    main()
