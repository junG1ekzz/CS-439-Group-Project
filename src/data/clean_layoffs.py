"""Game Industry Layoffs cleaning script (Obsidian Publish vg-layoffs 2022-2026).

Parses raw markdown tables (`vg_layoffs_{year}.md`), strips bold markers and
approximate tildes (`~`), treats `?` and blanks as NaN (never silently zero),
repairs known date typos while flagging year mismatches, normalizes segment and
parent-company labels, and cross-checks annual totals against Wikipedia.

Produces:
- `data/processed/layoff_events.parquet`
- `data/processed/layoffs_monthly.parquet`
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

RAW_LAYOFFS_DIR = Path('data/raw/layoffs')
OUT_EVENTS = Path('data/processed/layoff_events.parquet')
OUT_MONTHLY = Path('data/processed/layoffs_monthly.parquet')

WIKIPEDIA_YEARLY_TOTALS = {
    2022: 8500,
    2023: 10500,
    2024: 15650,
    2025: 9200,
}

# Explicit date repairs for documented typos in the raw markdown archive
_DATE_REPAIRS = {
    '06/27/022': '06/27/2022',
    '12/5/203': '12/05/2023',
    '9/31/2023': '09/30/2023',
    '10/09/2024?': '10/09/2024',
}

_SEGMENT_MAP = {
    'console': 'Console',
    'csonsole': 'Console',
    'mobile': 'Mobile',
    'mobiel': 'Mobile',
    'online': 'Online',
    'indie': 'Indie',
    'publisher': 'Publishing',
    'publsiher': 'Publishing',
    'publishing': 'Publishing',
    'ar/vr': 'AR/VR',
    'ar': 'AR/VR',
    'vr': 'AR/VR',
    'tech': 'Tech',
}

_PARENT_MAP = {
    'embracer': 'Embracer Group',
    'embracer group': 'Embracer Group',
    'sony entertainment': 'Sony',
    'sony interactive entertainment': 'Sony',
    'sony': 'Sony',
    'netease': 'NetEase',
    'netease games': 'NetEase',
    'taketwo interactive': 'Take-Two Interactive',
    'take-two interactive': 'Take-Two Interactive',
    'app lovin': 'AppLovin',
    'applovin': 'AppLovin',
    'warner brothers': 'Warner Bros.',
    'warner bros': 'Warner Bros.',
    'warner bros.': 'Warner Bros.',
    'electronic arts': 'Electronic Arts',
    'ea': 'Electronic Arts',
}


def parse_markdown_table(md_text: str, page_year: int) -> pd.DataFrame:
    """Extract the markdown layoff table from a vg-layoffs Obsidian page."""
    lines = [ln for ln in md_text.splitlines() if ln.strip().startswith('|')]
    if len(lines) < 3:
        return pd.DataFrame(columns=['Studio', 'Date', 'Number Affected', 'Parent Company', 'Type', 'Sources', 'page_year'])

    raw_headers = [c.strip() for c in lines[0].strip().strip('|').split('|')]
    # Drop trailing empty header cell if present (e.g., 2023 table)
    keep_idx = [i for i, h in enumerate(raw_headers) if h]
    headers = [raw_headers[i] for i in keep_idx]

    rows = []
    for ln in lines[2:]:
        parts = [c.strip() for c in ln.strip().strip('|').split('|')]
        if len(parts) < len(raw_headers):
            parts += [''] * (len(raw_headers) - len(parts))
        row = [parts[i] for i in keep_idx]
        if any(cell for cell in row):
            rows.append(row)

    df = pd.DataFrame(rows, columns=headers)
    df['page_year'] = int(page_year)
    return df


def _clean_studio(val: object) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ''
    # Remove markdown bold/italic markers and extra whitespace
    text = re.sub(r'[*_`]', '', str(val)).strip()
    return re.sub(r'\s+', ' ', text)


def _clean_jobs_cut(val: object) -> float:
    """Parse Number Affected; remove trailing '~' or '+', convert '?'/blank to NaN."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return np.nan
    s = str(val).strip()
    if not s or s in ('?', '-', 'N/A', 'unknown', 'Unknown'):
        return np.nan
    # Strip trailing approximate markers and commas
    s = s.replace(',', '').rstrip('~+').strip()
    if re.fullmatch(r'\d+', s):
        return float(int(s))
    return np.nan


def _clean_date(val: object) -> tuple[pd.Timestamp | pd.NaT, bool]:
    """Parse date string after applying known raw-archive repairs."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return pd.NaT, False
    s = str(val).strip()
    repaired = False
    if s in _DATE_REPAIRS:
        s = _DATE_REPAIRS[s]
        repaired = True
    s_clean = s.rstrip('?').strip()
    if s_clean != s:
        repaired = True
    dt = pd.to_datetime(s_clean, errors='coerce')
    return dt, repaired


def _clean_segment(val: object, parent_val: object) -> tuple[str, str]:
    """Normalize segment label and fix shifted parent-company entry ('Catalis Group')."""
    seg_raw = '' if val is None or (isinstance(val, float) and pd.isna(val)) else str(val).strip()
    par_raw = '' if parent_val is None or (isinstance(parent_val, float) and pd.isna(parent_val)) else str(parent_val).strip()

    if seg_raw.lower() == 'catalis group':
        if not par_raw:
            par_raw = 'Catalis Group'
        seg_raw = 'Publishing'

    seg = _SEGMENT_MAP.get(seg_raw.lower(), seg_raw if seg_raw else 'Unknown')
    par = _PARENT_MAP.get(par_raw.lower(), par_raw if par_raw else 'Independent')
    return seg, par


def clean_layoffs_frames(raw_frames: Iterable[pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Clean parsed raw frames into (events_df, monthly_df)."""
    df = pd.concat(list(raw_frames), ignore_index=True)

    studios = []
    dates = []
    jobs = []
    parents = []
    segments = []
    sources = []
    page_years = []
    date_flags = []

    for _, row in df.iterrows():
        studio = _clean_studio(row.get('Studio'))
        if not studio:
            continue

        dt, repaired = _clean_date(row.get('Date'))
        if pd.isna(dt):
            continue

        pg_yr = int(row.get('page_year', dt.year))
        year_mismatch = (dt.year != pg_yr)
        flag = 'year_mismatch' if year_mismatch else ('date_repaired' if repaired else '')

        seg, par = _clean_segment(row.get('Type'), row.get('Parent Company'))
        cut = _clean_jobs_cut(row.get('Number Affected'))
        src = '' if pd.isna(row.get('Sources')) else str(row.get('Sources')).strip()

        studios.append(studio)
        dates.append(pd.Timestamp(dt))
        jobs.append(cut)
        parents.append(par)
        segments.append(seg)
        sources.append(src)
        page_years.append(pg_yr)
        date_flags.append(flag)

    events = pd.DataFrame({
        'studio': studios,
        'date': dates,
        'jobs_cut': jobs,
        'parent': parents,
        'segment': segments,
        'source': sources,
        'page_year': page_years,
        'date_flag': date_flags,
    })

    # Deduplicate exact studio + date pairs while keeping the record with known jobs_cut
    events = (
        events.sort_values(['date', 'studio', 'jobs_cut'], na_position='last')
        .drop_duplicates(subset=['studio', 'date'], keep='first')
        .reset_index(drop=True)
    )
    events['month'] = events['date'].dt.to_period('M').dt.to_timestamp()

    # Monthly aggregation (months from 2022 onward only; preserve NaN if all events in a month are unknown)
    events_2022 = events[events['month'] >= pd.Timestamp('2022-01-01')].copy()
    monthly_rows = []
    for month, grp in events_2022.groupby('month', sort=True):
        known = grp['jobs_cut'].dropna()
        total_cut = float(known.sum()) if len(known) > 0 else np.nan
        monthly_rows.append({
            'month': pd.Timestamp(month),
            'game_layoffs': total_cut,
            'game_layoff_events': int(len(grp)),
            'game_layoff_known_events': int(len(known)),
        })

    monthly = pd.DataFrame(monthly_rows).sort_values('month').reset_index(drop=True)
    return events, monthly


def load_raw_layoffs_dir(raw_dir: Path | str = RAW_LAYOFFS_DIR) -> list[pd.DataFrame]:
    """Load vg_layoffs_2022..2026 markdown (or CSV fallback) from raw_dir."""
    d = Path(raw_dir)
    frames = []
    for yr in range(2022, 2027):
        md_path = d / f'vg_layoffs_{yr}.md'
        csv_path = d / f'vg_layoffs_{yr}.csv'
        if md_path.exists():
            frames.append(parse_markdown_table(md_path.read_text(encoding='utf-8'), yr))
        elif csv_path.exists():
            df = pd.read_csv(csv_path)
            df['page_year'] = yr
            frames.append(df)
    if not frames:
        raise FileNotFoundError(f'No vg_layoffs_*.md or .csv files found in {d}')
    return frames


def main(
    raw_dir: Path | str = RAW_LAYOFFS_DIR,
    out_events: Path | str = OUT_EVENTS,
    out_monthly: Path | str = OUT_MONTHLY,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run game layoff cleaning pipeline and print Wikipedia cross-check."""
    frames = load_raw_layoffs_dir(raw_dir)
    events, monthly = clean_layoffs_frames(frames)

    p_ev = Path(out_events)
    p_mo = Path(out_monthly)
    p_ev.parent.mkdir(parents=True, exist_ok=True)
    events.to_parquet(p_ev, index=False)
    monthly.to_parquet(p_mo, index=False)

    print(f'[clean_layoffs] Saved {len(events)} events -> {p_ev}')
    print(f'[clean_layoffs] Saved {len(monthly)} months ({monthly["month"].min().date()} to {monthly["month"].max().date()}) -> {p_mo}')

    flagged = events[events['date_flag'] != '']
    if not flagged.empty:
        print(f'[clean_layoffs] Flagged/repaired date rows ({len(flagged)}):')
        for _, r in flagged.iterrows():
            print(f'   - {r["studio"]} ({r["date"].date()}, page_year={r["page_year"]}, flag={r["date_flag"]})')

    # Cross-check against Wikipedia yearly totals
    events_yr = events.assign(year=events['date'].dt.year).groupby('year')['jobs_cut'].sum(min_count=1)
    print('[clean_layoffs] Yearly sum vs Wikipedia cross-check:')
    for yr, wiki_tot in WIKIPEDIA_YEARLY_TOTALS.items():
        obs = events_yr.get(yr, np.nan)
        diff = obs - wiki_tot if pd.notna(obs) else np.nan
        print(f'   {yr}: tracker={obs:,.0f} vs Wikipedia={wiki_tot:,} (diff={diff:+,.0f})')

    return events, monthly


if __name__ == '__main__':
    main()
