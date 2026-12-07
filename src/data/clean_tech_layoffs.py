"""Tech Layoffs cleaning script (layoffs.fyi baseline).

Reads `data/raw/layoffs/layoffs_fyi.csv`, keeps date, company, headcount, and
industry, aggregates to monthly totals (`tech_layoffs`, `tech_layoff_events`),
and saves `data/processed/tech_layoffs_monthly.parquet`.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

RAW_TECH_CSV = Path('data/raw/layoffs/layoffs_fyi.csv')
OUT_TECH_MONTHLY = Path('data/processed/tech_layoffs_monthly.parquet')


def clean_tech_layoffs_df(df: pd.DataFrame) -> pd.DataFrame:
    """Clean per-event tech layoffs table and aggregate by month."""
    work = df.copy()
    date_col = 'Date' if 'Date' in work.columns else 'date'
    comp_col = 'Company' if 'Company' in work.columns else 'company'
    cut_col = '# Laid Off' if '# Laid Off' in work.columns else 'jobs_cut'

    work['date'] = pd.to_datetime(work[date_col], errors='coerce')
    work = work[work['date'].notna()].copy()
    work['company'] = work[comp_col].astype(str).str.strip()
    work['jobs_cut'] = pd.to_numeric(work[cut_col], errors='coerce')
    work['month'] = work['date'].dt.to_period('M').dt.to_timestamp()

    rows = []
    for month, grp in work.groupby('month', sort=True):
        known = grp['jobs_cut'].dropna()
        rows.append({
            'month': pd.Timestamp(month),
            'tech_layoffs': float(known.sum()) if len(known) > 0 else np.nan,
            'tech_layoff_events': int(len(grp)),
        })

    return pd.DataFrame(rows).sort_values('month').reset_index(drop=True)


def main(
    raw_path: Path | str = RAW_TECH_CSV,
    out_path: Path | str = OUT_TECH_MONTHLY,
) -> pd.DataFrame:
    src = Path(raw_path)
    if not src.exists():
        raise FileNotFoundError(f'Raw tech layoffs CSV not found at {src}')

    raw_df = pd.read_csv(src)
    monthly = clean_tech_layoffs_df(raw_df)

    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    monthly.to_parquet(dst, index=False)

    print(
        f'[clean_tech_layoffs] Saved {len(monthly)} months '
        f'({monthly["month"].min().date()} to {monthly["month"].max().date()}) '
        f'from {len(raw_df)} events -> {dst}'
    )
    return monthly


if __name__ == '__main__':
    main()
