"""Unit tests for data cleaning scripts, joins, and lagged_corr on small fixtures."""

import numpy as np
import pandas as pd
import pytest

from src.data.build_tables import build_monthly_table, lagged_corr
from src.data.clean_layoffs import clean_layoffs_frames, parse_markdown_table
from src.data.clean_postings import clean_postings_df
from src.data.clean_salary import clean_bls_combined_df, salary_monthly
from src.data.clean_steam import clean_steam_df
from src.data.clean_tech_layoffs import clean_tech_layoffs_df


def test_clean_steam_supply_measures():
    raw = pd.DataFrame({
        'appID': ['1', '1', '2', '3', '4', '5'],
        'name': ['Game A', 'Game A Dup', 'Game B Demo', 'Game C', 'Game D', 'Trailing'],
        'release_date': ['Jan 5, 2022', 'Jan 5, 2022', 'Jan 10, 2022', 'Jan 20, 2022', 'Feb 4, 2022', 'invalid'],
        'developers': [['Dev1'], ['Dev1'], ['Dev2'], ['Dev1', 'Dev3'], ['Dev4'], ['Dev5']],
        'positive': [50, 50, 0, 2, 100, 0],
        'negative': [5, 5, 0, 1, 10, 0],
    })
    out = clean_steam_df(raw, drop_trailing_incomplete=False)
    assert len(out) == 2

    jan = out[out['month'] == pd.Timestamp('2022-01-01')].iloc[0]
    # Dup AppID 1 dropped, Demo dropped, invalid date dropped -> Game A + Game C = 2 releases
    assert jan['releases'] == 2
    # Dev1 and Dev3 appear for the first time in Jan -> 2 new developers
    assert jan['new_developers'] == 2
    assert np.isclose(jan['releases_per_developer'], 1.0)
    # Game A has 55 reviews, Game C has 3 (<10) -> 50% low engagement
    assert np.isclose(jan['low_engagement_share'], 0.5)


def test_clean_layoffs_markdown_and_missing():
    md_2024 = """
| Studio | Date | Number Affected | Parent Company | Type | Sources |
| --- | --- | --- | --- | --- | --- |
| **Studio Alpha** | 01/15/2024 | 150~ | Sony Entertainment | Csonsole | url |
| Studio Beta | 02/10/2024 | ? | | Indie | url |
| Curve Games | 02/09/2024 | 5~ | | Catalis Group | Direct |
"""
    raw_frame = parse_markdown_table(md_2024, page_year=2024)
    events, monthly = clean_layoffs_frames([raw_frame])

    assert len(events) == 3
    alpha = events[events['studio'] == 'Studio Alpha'].iloc[0]
    assert alpha['jobs_cut'] == 150.0
    assert alpha['parent'] == 'Sony'
    assert alpha['segment'] == 'Console'

    beta = events[events['studio'] == 'Studio Beta'].iloc[0]
    assert pd.isna(beta['jobs_cut'])  # '?' stays NaN, never 0

    curve = events[events['studio'] == 'Curve Games'].iloc[0]
    assert curve['parent'] == 'Catalis Group'
    assert curve['segment'] == 'Publishing'

    # Feb 2024 sum: only Curve Games (5) is known -> sum = 5.0
    feb = monthly[monthly['month'] == pd.Timestamp('2024-02-01')].iloc[0]
    assert feb['game_layoffs'] == 5.0
    assert feb['game_layoff_events'] == 2


def test_clean_tech_layoffs():
    raw = pd.DataFrame({
        'Company': ['TechA', 'TechB', 'TechC'],
        'Date': ['2023-01-10', '2023-01-20', '2023-02-05'],
        '# Laid Off': [100, np.nan, 50],
    })
    out = clean_tech_layoffs_df(raw)
    assert len(out) == 2
    assert out.iloc[0]['tech_layoffs'] == 100.0
    assert out.iloc[0]['tech_layoff_events'] == 2
    assert out.iloc[1]['tech_layoffs'] == 50.0


def test_clean_postings():
    raw = pd.DataFrame({
        'date': ['2020-02-01', '2020-02-15', '2020-03-01'],
        'variable': ['total postings', 'total postings', 'new postings'],
        'indeed_job_postings_index': [100.0, 102.0, 95.0],
    })
    out = clean_postings_df(raw)
    feb = out[out['month'] == pd.Timestamp('2020-02-01')].iloc[0]
    assert np.isclose(feb['postings_index'], 101.0)
    assert pd.isna(feb['new_postings_index'])


def test_clean_salary_and_step_expansion():
    raw = pd.DataFrame({
        'OCC_CODE': [151252, 151252, 151252],
        'OCC_TITLE': [np.nan, 'Software Developers', 'Software Developers'],
        'YEAR': [2020, 2021, 2022],
        'employment': [np.nan, 1364180.0, 1534790.0],
        'annual_mean_wage': [np.nan, 120990.0, 132930.0],
        'annual_median_wage': [np.nan, 120730.0, 127260.0],
    })
    cleaned = clean_bls_combined_df(raw)
    assert len(cleaned) == 2
    assert set(cleaned['occ_code']) == {'15-1252'}

    months = pd.date_range('2021-01-01', '2022-06-01', freq='MS')
    s_m = salary_monthly(cleaned, months, soc='15-1252')
    assert s_m.loc['2021-01-01':'2021-04-01'].isna().all()
    assert (s_m.loc['2021-05-01':'2022-04-01'] == 120730.0).all()
    assert (s_m.loc['2022-05-01':'2022-06-01'] == 127260.0).all()


def test_build_monthly_preserves_nans():
    s = pd.DataFrame({
        'month': [pd.Timestamp('2020-01-01')],
        'releases': [500],
        'new_developers': [300],
        'releases_per_developer': [1.1],
        'low_engagement_share': [0.4],
    })
    l = pd.DataFrame({'month': [pd.Timestamp('2022-01-01')], 'game_layoffs': [100.0], 'game_layoff_events': [1]})
    t = pd.DataFrame({'month': [pd.Timestamp('2020-03-01')], 'tech_layoffs': [200.0], 'tech_layoff_events': [1]})
    p = pd.DataFrame({'month': [pd.Timestamp('2020-02-01')], 'postings_index': [100.0], 'new_postings_index': [100.0]})

    m = build_monthly_table(s, l, t, p, start=pd.Timestamp('2020-01-01'), end=pd.Timestamp('2022-02-01'))
    assert len(m) == 26
    # Pre-2022 game_layoffs must stay NaN (not 0)
    assert pd.isna(m.loc[m['month'] == pd.Timestamp('2020-01-01'), 'game_layoffs'].iloc[0])


def test_lagged_corr_known_shift():
    idx = pd.date_range('2020-01-01', periods=36, freq='MS')
    b = pd.Series(np.sin(np.linspace(0, 4 * np.pi, 36)), index=idx)
    # b leads a by 4 months -> a_t = b_(t-4)
    a = b.shift(4)
    lc = lagged_corr(a, b, max_lag=6)
    assert int(lc.idxmax()) == 4
    assert np.isclose(lc.loc[4], 1.0)
