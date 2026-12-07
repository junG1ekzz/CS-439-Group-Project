"""Industry Macro Context Cleaner (IBISWorld Feb 2026 Video Games in the US).

Reads `data/raw/industry_data/february_2026_key_statistics.xlsx` and produces
a tidy annual context table `data/processed/ibisworld_annual.parquet` with an
explicit `source` column and `is_forecast` flag (actuals through 2025; forecasts
2026+).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

RAW_IBIS_XLSX = Path('data/raw/industry_data/february_2026_key_statistics.xlsx')
OUT_IBIS_ANNUAL = Path('data/processed/ibisworld_annual.parquet')


def clean_ibisworld_xlsx(path: Path | str = RAW_IBIS_XLSX) -> pd.DataFrame:
    """Load IBISWorld Feb 2026 Video Games in the US tables into a tidy annual table."""
    df = pd.read_excel(path, sheet_name='Industry Values')
    df = df.rename(columns={
        'Year': 'year',
        'Revenue ($ million)': 'ibis_revenue_m',
        'IVA ($ million)': 'ibis_iva_m',
        'Establishments (units)': 'ibis_establishments',
        'Enterprises (units)': 'ibis_enterprises',
        'Employment (units)': 'ibis_employment',
        'Exports ($ million)': 'ibis_exports_m',
        'Imports ($ million)': 'ibis_imports_m',
        'Wages ($ million)': 'ibis_wages_m',
    })
    df['year'] = pd.to_numeric(df['year'], errors='coerce').astype(int)
    df['ibis_avg_wage_usd'] = (df['ibis_wages_m'] * 1_000_000.0) / df['ibis_employment']
    df['ibis_rev_per_employee_usd'] = (df['ibis_revenue_m'] * 1_000_000.0) / df['ibis_employment']
    df['is_forecast'] = df['year'] >= 2026
    df['source'] = 'IBISWorld Feb 2026 (OD6589, 2026 USD)'
    return df.sort_values('year').reset_index(drop=True)


def main(
    raw_path: Path | str = RAW_IBIS_XLSX,
    out_path: Path | str = OUT_IBIS_ANNUAL,
) -> pd.DataFrame:
    src = Path(raw_path)
    if not src.exists():
        raise FileNotFoundError(f'IBISWorld workbook not found at {src}')

    df = clean_ibisworld_xlsx(src)
    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(dst, index=False)

    print(
        f'[clean_industry] Saved {len(df)} years ({df["year"].min()}-{df["year"].max()}, '
        f'actuals <=2025) -> {dst}'
    )
    return df


if __name__ == '__main__':
    main()
