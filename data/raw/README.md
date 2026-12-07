# Raw data setup

The generated tables in `data/processed/` are tracked in this repository, so
you do not need the raw files just to launch the dashboard. Download the raw
data only if you want to rebuild those tables with
`python -m src.data.build_tables`.

## Download the project data

Download the project's raw-data archive from Google Drive:

[Download `raw-data.zip`](https://drive.google.com/file/d/1UwLGxjHMus70fu_fp3qW-6RHppJD33dZ/view?usp=drive_link)

The archive contains `industry_data/`, `layoffs/`, and `steam/` at its top
level. Extract it into the repository's `data/raw/` folder so the files land
at the paths shown below. Do not extract it at the repository root, or it will
not match the paths expected by the data cleaners.

On macOS or Linux, for example:

```bash
mkdir -p data/raw
unzip raw-data.zip -d data/raw
```

On Windows, create `data/raw/` if it does not exist, then extract the archive
into that folder using File Explorer.

## Files required to rebuild the processed tables

The cleaners currently expect these files:

```text
data/raw/
├── industry_data/
│   ├── Indeed Hiring Lab - Job Postings Tracker - software_development_postings_US.csv
│   ├── bls_combined_data.csv
│   └── february_2026_key_statistics.xlsx
├── layoffs/
│   ├── layoffs_fyi.csv
│   ├── vg_layoffs_2022.md
│   ├── vg_layoffs_2023.md
│   ├── vg_layoffs_2024.md
│   ├── vg_layoffs_2025.md
│   └── vg_layoffs_2026.md
└── steam/
    └── steam_games.parquet
```

For each year from 2022 through 2026, the cleaner can use a matching
`vg_layoffs_<year>.csv` instead of the `.md` file. The CSV and Markdown files
are alternate formats; one format per year is enough. Other files in the raw
data archive may be useful source material, but are not read by the current
build pipeline.

After extracting the data, install dependencies and rebuild:

```bash
pip install -r requirements.txt
python -m src.data.build_tables
```

Run these commands from the repository root. The build runs all cleaners and
rewrites the derived tables in `data/processed/`.