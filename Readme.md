# Boom and Bust in the Game Industry (CS 43900)

An interactive PyQt6 + Matplotlib desktop dashboard comparing Steam game release volumes, game-industry layoffs, tech layoffs, software development job postings, and software developer wages from 2020 through 2026.

## Panels

1. **Panel A (`src/views/timeline.py`)**: Master timeline showing Steam releases (area, above 0) vs. scaled-up game-industry layoffs (bars, below 0), year-range quick buttons (`2020–2021`, `2022–2023`, `2024–2026`, `2020–2026`), and `SpanSelector` dragging to brush any time window.
2. **Panel B (`src/views/heatmap.py`)**: Year × Month calendar heatmap with a metric selector and click-to-highlight month readout.
3. **Panel C (`src/views/segments.py`)**: Quarterly stacked bar chart by studio segment (`Console`, `Mobile`, `Online`, `Publishing`, `Indie`, `AR/VR`, `Tech`, `Unknown`); click a bar or legend item to filter Panel A.
4. **Panel D (`src/views/compare.py`)**: Square-balanced connected scatterplot comparing any two selectable metrics on the X and Y axes, colored chronologically by year with directional arrows and brushed-period highlighting.

## Setup & Usage

To rebuild the processed tables from raw data, first follow the
[raw data setup instructions](data/raw/README.md). The processed tables are
already included, so this is not required just to launch the dashboard.

Install with pip:

```bash
pip install -r requirements.txt
```

Or create and activate the Conda environment:

```bash
conda env create -f Environment.yml
conda activate CS-439-GP
```

Then, from the repository root:

```bash
# 1. Run data cleaners and build monthly.parquet & annual.parquet
python -m src.data.build_tables

# 2. Launch the 4-panel PyQt6 dashboard
python -m src.app
# or
python app/main.py

# 3. Run unit tests
pytest -v
```
