"""Shared colors, metric metadata, segment palette, and required caveats."""

COLORS = {
    'releases': '#2563eb',               # Blue
    'new_developers': '#0284c7',         # Sky blue
    'releases_per_developer': '#4f46e5', # Indigo
    'low_engagement_share': '#7c3aed',   # Violet
    'game_layoffs': '#dc2626',           # Red
    'tech_layoffs': '#ea580c',           # Orange
    'postings_index': '#059669',         # Emerald
    'median_wage': '#d97706',            # Amber
}

SEGMENT_COLORS = {
    'Console': '#2563eb',
    'Mobile': '#059669',
    'Online': '#0891b2',
    'Publishing': '#7c3aed',
    'Indie': '#f59e0b',
    'AR/VR': '#db2777',
    'Tech': '#64748b',
    'Unknown': '#94a3b8',
}

METRIC_LABELS = {
    'releases': 'Steam Releases (monthly)',
    'new_developers': 'New Steam Developers (monthly)',
    'releases_per_developer': 'Releases per Active Developer',
    'low_engagement_share': 'Low-Engagement Share (<10 reviews)',
    'game_layoffs': 'Game-Industry Layoffs (jobs cut)',
    'tech_layoffs': 'Tech Layoffs Baseline (layoffs.fyi)',
    'postings_index': 'Software Job Postings Index (Feb 2020=100)',
    'median_wage': 'Software Developer Median Wage (BLS 15-1252)',
}

ACT_BANDS = {
    'Boom': ('2020-01-01', '2022-05-01', '#dcfce7'),
    'Bust': ('2022-05-01', '2024-12-01', '#fee2e2'),
    'Aftermath': ('2025-01-01', '2026-10-01', '#e0e7ff'),
}

CAVEATS_TEXT = (
    "Scope & Limitations:  "
    "(1) Wages are annual (BLS 15-1252) & postings (Indeed) cover all U.S. software dev, not games alone.  "
    "(2) Game layoff tracking starts in 2022 (updated to 07/2026); unknown '?' counts stay missing, never zero.  "
    "(3) Steam reflects PC open-publishing supply (mostly indie/small titles), not console/mobile output.  "
    "(4) ~5 years of monthly data: correlations are descriptive only, not causal."
)
