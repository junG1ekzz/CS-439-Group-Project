"""Build unified `monthly.parquet` and `annual.parquet` analysis tables.

Joins:
- `steam_monthly.parquet` (releases, new_developers, releases_per_developer, low_engagement_share)
- `layoffs_monthly.parquet` (game_layoffs, game_layoff_events)
- `tech_layoffs_monthly.parquet` (tech_layoffs, tech_layoff_events)
- `postings_monthly.parquet` (postings_index, new_postings_index)
- `salary_annual.parquet` (BLS 15-1252 annual median/mean wage & employment)
- `ibisworld_annual.parquet` (IBISWorld US Video Games revenue, employment, average wage)

Also provides `lagged_corr(a, b, max_lag=24)` and Section 5.3 quality checks.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.data import (
    clean_industry,
    clean_layoffs,
    clean_postings,
    clean_salary,
    clean_steam,
    clean_tech_layoffs,
)

PROCESSED_DIR = Path('data/processed')
OUT_MONTHLY = PROCESSED_DIR / 'monthly.parquet'
OUT_ANNUAL = PROCESSED_DIR / 'annual.parquet'

MONTH_START = pd.Timestamp('2020-01-01')
MONTH_END = pd.Timestamp('2026-10-01')


def lagged_corr(a: pd.Series, b: pd.Series, max_lag: int = 24) -> pd.Series:
    """Compute Pearson correlation corr(a_t, b_(t-k)) for k in [-max_lag, +max_lag].

    Positive k means series `b` leads series `a` by k months.
    """
    return pd.Series(
        {k: a.corr(b.shift(k)) for k in range(-max_lag, max_lag + 1)},
        dtype=float,
    )


def build_monthly_table(
    steam_monthly: pd.DataFrame,
    layoffs_monthly: pd.DataFrame,
    tech_layoffs_monthly: pd.DataFrame,
    postings_monthly: pd.DataFrame,
    start: pd.Timestamp = MONTH_START,
    end: pd.Timestamp = MONTH_END,
) -> pd.DataFrame:
    """Outer-join all monthly series onto a shared calendar index, preserving NaNs."""
    months = pd.date_range(start, end, freq='MS')

    s_df = steam_monthly.set_index('month')[[
        'releases', 'new_developers', 'releases_per_developer', 'low_engagement_share'
    ]]
    l_df = layoffs_monthly.set_index('month')[['game_layoffs', 'game_layoff_events']]
    t_df = tech_layoffs_monthly.set_index('month')[['tech_layoffs', 'tech_layoff_events']]
    p_df = postings_monthly.set_index('month')[['postings_index', 'new_postings_index']]

    monthly = (
        s_df.join([l_df, t_df, p_df], how='outer')
        .reindex(months)
    )
    monthly.index.name = 'month'
    return monthly.reset_index()


def build_annual_table(
    monthly: pd.DataFrame,
    salary_annual: pd.DataFrame,
    ibis_annual: pd.DataFrame,
) -> pd.DataFrame:
    """Aggregate monthly indicators to annual resolution and join BLS & IBISWorld."""
    m = monthly.copy()
    m['year'] = pd.to_datetime(m['month']).dt.year

    ann_m = m.groupby('year').agg(
        releases=('releases', lambda s: s.sum(min_count=1)),
        new_developers=('new_developers', lambda s: s.sum(min_count=1)),
        releases_per_developer=('releases_per_developer', 'mean'),
        low_engagement_share=('low_engagement_share', 'mean'),
        game_layoffs=('game_layoffs', lambda s: s.sum(min_count=1)),
        game_layoff_events=('game_layoff_events', lambda s: s.sum(min_count=1)),
        tech_layoffs=('tech_layoffs', lambda s: s.sum(min_count=1)),
        postings_index=('postings_index', 'mean'),
        steam_months=('releases', 'count'),
        game_layoff_months=('game_layoffs', 'count'),
        postings_months=('postings_index', 'count'),
    ).reset_index()

    sw_sal = (
        salary_annual[salary_annual['occ_code'] == '15-1252']
        [['year', 'median_wage', 'mean_wage', 'employment']]
        .rename(columns={'employment': 'sw_employment'})
    )

    ibis_cols = [
        'year', 'ibis_revenue_m', 'ibis_iva_m', 'ibis_employment',
        'ibis_wages_m', 'ibis_avg_wage_usd', 'ibis_rev_per_employee_usd', 'is_forecast',
    ]
    ibis_sub = ibis_annual[ibis_cols]

    annual = ann_m.merge(sw_sal, on='year', how='left').merge(ibis_sub, on='year', how='left')
    return annual.sort_values('year').reset_index(drop=True)


def run_quality_checks(monthly: pd.DataFrame, annual: pd.DataFrame) -> None:
    """Print Section 5.3 coverage and consistency checks."""
    print('\n=== Quality Checks (Section 5.3) ===')
    series_cols = [
        'releases', 'new_developers', 'releases_per_developer',
        'low_engagement_share', 'game_layoffs', 'tech_layoffs', 'postings_index',
    ]
    for col in series_cols:
        valid = monthly[monthly[col].notna()]
        first_m = valid['month'].min().strftime('%Y-%m') if not valid.empty else 'N/A'
        last_m = valid['month'].max().strftime('%Y-%m') if not valid.empty else 'N/A'
        print(f'  {col:24s}: {len(valid):2d}/{len(monthly)} non-null months ({first_m} .. {last_m})')

    print('\n=== Annual Summary ===')
    disp_cols = [
        'year', 'releases', 'low_engagement_share', 'game_layoffs',
        'tech_layoffs', 'postings_index', 'median_wage', 'ibis_revenue_m',
    ]
    print(annual[disp_cols].to_string(index=False))

    # Lagged correlation snapshot (2022+ for game layoffs, 2020+ for postings vs releases)
    idx_m = monthly.set_index('month')
    lc_post_layoff = lagged_corr(idx_m['game_layoffs'], idx_m['postings_index'], max_lag=24).dropna()
    if not lc_post_layoff.empty:
        best_k = int(lc_post_layoff.abs().idxmax())
        best_min_k = int(lc_post_layoff.idxmin())
        print(
            f'\n[H2 check] postings -> game_layoffs: '
            f'strongest |r| at lag={best_k:+d}m (r={lc_post_layoff.loc[best_k]:.3f}); '
            f'most negative at lag={best_min_k:+d}m (r={lc_post_layoff.loc[best_min_k]:.3f})'
        )
    lc_post_rel = lagged_corr(idx_m['releases'], idx_m['postings_index'], max_lag=24).dropna()
    if not lc_post_rel.empty:
        best_k = int(lc_post_rel.abs().idxmax())
        print(f'[H1 check] postings -> releases: strongest |r| at lag={best_k:+d}m (r={lc_post_rel.loc[best_k]:.3f})')


def main(run_cleaners: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    if run_cleaners:
        clean_steam.main()
        clean_layoffs.main()
        clean_tech_layoffs.main()
        clean_postings.main()
        clean_salary.main()
        clean_industry.main()

    steam_m = pd.read_parquet(PROCESSED_DIR / 'steam_monthly.parquet')
    layoffs_m = pd.read_parquet(PROCESSED_DIR / 'layoffs_monthly.parquet')
    tech_m = pd.read_parquet(PROCESSED_DIR / 'tech_layoffs_monthly.parquet')
    postings_m = pd.read_parquet(PROCESSED_DIR / 'postings_monthly.parquet')
    salary_a = pd.read_parquet(PROCESSED_DIR / 'salary_annual.parquet')
    ibis_a = pd.read_parquet(PROCESSED_DIR / 'ibisworld_annual.parquet')

    monthly = build_monthly_table(steam_m, layoffs_m, tech_m, postings_m)
    annual = build_annual_table(monthly, salary_a, ibis_a)

    monthly.to_parquet(OUT_MONTHLY, index=False)
    annual.to_parquet(OUT_ANNUAL, index=False)
    print(f'\n[build_tables] Wrote {OUT_MONTHLY} ({len(monthly)} rows) and {OUT_ANNUAL} ({len(annual)} rows)')

    run_quality_checks(monthly, annual)
    return monthly, annual


if __name__ == '__main__':
    main(run_cleaners=True)
