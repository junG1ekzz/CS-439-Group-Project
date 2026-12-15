# Boom and Bust in the Game Industry (CS 43900)

An interactive PyQt6 + Matplotlib desktop dashboard that compares Steam game release volumes, game-industry layoffs, tech layoffs, software-development job postings, and software developer wages from 2020 through 2026.

![Dashboard](reports/dashboard_full.png)

The dashboard explores monthly trends in the game industry and compares them with the wider software job market. All four panels share one date-range selection, and selecting a month or a layoff segment highlights the related data in the other panels.

## Table of Contents

1. [Panels and Controls](#panels-and-controls)
2. [Quick Start](#quick-start)
3. [Dependencies](#dependencies)
4. [Running the Software](#running-the-software)
5. [Data Sources and Large Files](#data-sources-and-large-files)
6. [Project Structure](#project-structure)
7. [Notes and Limitations](#notes-and-limitations)

## Panels and Controls

**Time-range buttons (top).** Switch the whole dashboard to a preset period: `2020–2022`, `2022–2024`, `2025–2026`, or the full `2020–2026` range. The displayed period appears beside the buttons. **Reset Range** restores the full period, and **Clear Segment Filter** removes any segment selection.

| Panel | File | What it shows | Interactions |
|---|---|---|---|
| **A. Master Timeline** | `src/views/timeline.py` | Steam releases (area, above zero) against game-industry layoffs (bars, below zero). Layoff bars are scaled to fit, and their tick labels show the real counts. Callouts mark some peak layoff months and studios. | Drag across the timeline to brush a custom range (a shaded band marks it). Switches to one segment's layoffs when a segment is selected in Panel C. |
| **B. Calendar Heatmap** | `src/views/heatmap.py` | One cell per month, arranged by year and month. Metrics: Steam releases, new developers, releases per developer, low-engagement share, game layoffs, tech layoffs, and job postings. Missing data is shown as a dash, not as zero; months outside the selected range are dimmed. | Metric menu. Click a month to pin it and click again to unpin. A readout beside the menu shows the pinned month's value, and the month is marked in the other panels. |
| **C. Quarterly Layoffs by Segment** | `src/views/segments.py` | Stacked bars of reported game-industry job cuts by quarter and segment (`Console`, `Mobile`, `Online`, `Publishing`, `Indie`, `AR/VR`, `Tech`, `Unknown`) within the selected range. Events without a reported positive headcount are not included. | Click a bar segment or a legend entry to filter Panel A to that segment; other segments fade. Click it again, or use **Clear Segment Filter**, to show all. A pinned month highlights its quarter. |
| **D. Connected Scatter** | `src/views/compare.py` | Two selectable monthly metrics on the X and Y axes (postings, Steam releases, game and tech layoffs, new developers, releases per developer, low-engagement share, median wage). Points are connected in time order, colored by year, with directional arrows. Points in the selected range are emphasized and the rest are faded. A correlation statistic is shown for the selected window (and for the full series when applicable). | Hover near a point for its date and values. A month pinned in Panel B is highlighted here when both metrics have a value for it. |

The correlation shown in Panel D is descriptive and does not establish causation.

**Suggested way to explore.** Choose a period with the top buttons or by brushing Panel A, inspect a metric in the heatmap, click a notable month, then compare two metrics in Panel D. To focus on layoffs, click a segment in Panel C to filter the timeline.

The shared selection (date range, pinned month, segment, chosen metrics) is managed by the application state in `src/state.py`. The window, controls, and signal wiring are in `src/app.py`.

## Quick Start

The processed data tables are already included in the repository, so the raw data is not needed to launch the dashboard.

```bash
git clone <repository-url>
cd CS-439-Group-Project
pip install -r requirements.txt
python -m src.app
```

## Dependencies

The dashboard is implemented in **Python 3.12** and uses the packages declared in `requirements.txt` and `Environment.yml`.

| Package | Version | Purpose |
|---|---|---|
| PyQt6 | 6.5 or later | Desktop window, controls, signal and slot wiring, and redraw debouncing (`src/app.py`) |
| Matplotlib | 3.8 or later | All four views, embedded in PyQt6 through `FigureCanvasQTAgg`; `SpanSelector` provides the date-range brush |
| pandas | 2.0 or later | Data cleaning, date alignment, and monthly and quarterly aggregation |
| NumPy | 1.26 or later | Numerical operations and descriptive statistics |
| pyarrow | 15.0 or later | Reading and writing the Parquet tables in `data/processed/` |
| openpyxl | 3.1 or later | Reading the IBISWorld Excel workbook |
| pytest | 8.0 or later | Automated tests (`tests/test_cleaners.py`, `tests/test_views.py`) |

**Install with pip** (Python 3.12):

```bash
pip install -r requirements.txt
```

**Or create and activate the Conda environment** (`conda-forge`, environment name `CS-439-GP`):

```bash
conda env create -f Environment.yml
conda activate CS-439-GP
```

## Running the Software

Run all commands from the repository root.

```bash
# Launch the 4-panel PyQt6 dashboard
python -m src.app
# or
python app/main.py

# Export a full-window PNG to reports/dashboard_full.png and exit
python -m src.app --snapshot

# Quick startup smoke check
python -m src.app --test

# Rebuild all processed tables from the raw data (optional; see Data Sources below)
python -m src.data.build_tables

# Run a single view alone on synthetic data (optional)
python -m src.views.timeline
python -m src.views.heatmap
python -m src.views.segments
python -m src.views.compare

# Run the automated tests
pytest -v
```

`python -m src.data.build_tables` runs the six cleaning scripts in sequence (`clean_steam.py`, `clean_layoffs.py`, `clean_tech_layoffs.py`, `clean_postings.py`, `clean_salary.py`, and `clean_industry.py`), regenerates `data/processed/monthly.parquet` and `data/processed/annual.parquet`, and prints coverage checks and a comparison against Wikipedia's yearly layoff totals.

## Data Sources and Large Files

| Data | Source | Raw file (under `data/raw/`) |
|---|---|---|
| Steam game catalog | [Steam Games Dataset](https://huggingface.co/datasets/FronkonGames/steam-games-dataset) (FronkonGames, Hugging Face) | `steam/steam_games.parquet` (about 183 MB) |
| Game-industry layoffs | [Game Industry Layoffs tracker](https://publish.obsidian.md/vg-layoffs), cross-checked against [Wikipedia](https://en.wikipedia.org/wiki/2022%E2%80%932026_video_game_industry_layoffs) | `layoffs/vg_layoffs_2022` through `vg_layoffs_2026` (`.md` or `.csv`) |
| Tech-industry layoffs | [layoffs.fyi](https://layoffs.fyi) | `layoffs/layoffs_fyi.csv` |
| Software job postings | [Indeed Hiring Lab](https://github.com/hiring-lab/job_postings_tracker), software development postings, United States (CC BY 4.0) | `industry_data/Indeed Hiring Lab - Job Postings Tracker - software_development_postings_US.csv` |
| Software developer wages | [U.S. Bureau of Labor Statistics](https://www.bls.gov/oes/), Occupational Employment and Wage Statistics | `industry_data/bls_combined_data.csv` |
| Industry statistics | IBISWorld, February 2026 report (OD6589) | `industry_data/february_2026_key_statistics.xlsx` |

The raw Steam catalog is too large for standard Git tracking, so `data/raw/` is excluded through `.gitignore`. All processed tables (about 296 KB in total) are committed to `data/processed/`, so the application works immediately after cloning. The committed tables are: `monthly.parquet`, `annual.parquet`, `layoff_events.parquet`, `salary_annual.parquet`, `ibisworld_annual.parquet`, `steam_monthly.parquet`, `layoffs_monthly.parquet`, `tech_layoffs_monthly.parquet`, and `postings_monthly.parquet`.

### Downloading the raw data (optional)

Only needed to regenerate `data/processed/` from scratch. See also [data/raw/README.md](data/raw/README.md).

1. Download `raw-data.zip` from [Google Drive](https://drive.google.com/file/d/1UwLGxjHMus70fu_fp3qW-6RHppJD33dZ/view?usp=drive_link).
2. Extract it into `data/raw/` (not into the repository root), so that the folders `industry_data/`, `layoffs/`, and `steam/` sit directly inside `data/raw/`:

   ```bash
   mkdir -p data/raw
   unzip raw-data.zip -d data/raw
   ```

   On Windows, create the `data/raw/` folder if it does not exist and extract the archive into it with File Explorer.

3. Regenerate the processed tables:

   ```bash
   python -m src.data.build_tables
   ```

Expected layout:

```text
data/raw/
├── industry_data/
│   ├── Indeed Hiring Lab - Job Postings Tracker - software_development_postings_US.csv
│   ├── bls_combined_data.csv
│   └── february_2026_key_statistics.xlsx
├── layoffs/
│   ├── layoffs_fyi.csv
│   ├── vg_layoffs_2022.md   (or .csv)
│   ├── vg_layoffs_2023.md   (or .csv)
│   ├── vg_layoffs_2024.md   (or .csv)
│   ├── vg_layoffs_2025.md   (or .csv)
│   └── vg_layoffs_2026.md   (or .csv)
└── steam/
    └── steam_games.parquet
```

## Project Structure

```text
.
├── Readme.md
├── requirements.txt
├── Environment.yml
├── app/main.py              # alternative entry point
├── src/
│   ├── app.py               # window, controls, signal wiring
│   ├── state.py             # shared selection state
│   ├── views/               # timeline.py, heatmap.py, segments.py, compare.py
│   └── data/                # cleaning scripts and build_tables.py
├── data/
│   ├── raw/                 # not tracked by Git (see above)
│   └── processed/           # cleaned Parquet tables (committed)
├── reports/                 # exported dashboard snapshots
└── tests/                   # test_cleaners.py, test_views.py
```

## Notes and Limitations

- Game-industry layoff tracking starts in 2022, so earlier months are missing and are shown as missing (a dash), not as zero.
- Layoff events without a reported positive headcount are excluded from the bars in Panel C.
- Steam covers one platform (PC), so release counts measure market supply, not industry employment.
- Software job postings and wages describe software development across all industries, not only games. Wages are annual.
- The correlations in Panel D are descriptive and do not establish causation.
- Please credit Indeed Hiring Lab (CC BY 4.0) and layoffs.fyi when reusing their data.