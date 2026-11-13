# Raw data (not committed)

Download each source into the folder shown, then run its pipeline module.
Processed outputs in `data/processed/` ARE committed, so teammates do not
need to download everything.

| Folder | Source | 
|---|---|
| `steam/` | Kaggle: [fronkongames/steam-games-dataset](https://www.kaggle.com/datasets/fronkongames/steam-games-dataset) (`games.json`) |
| `steam/` (backup) | Kaggle: [joebeachcapital/top-1000-steam-games](https://www.kaggle.com/datasets/joebeachcapital/top-1000-steam-games/data) | 
| `steam/` (cross-check) | Kaggle: [whigmalwhim/steam-releases](https://www.kaggle.com/datasets/whigmalwhim/steam-releases) |
| `layoffs/` | Amir Satvat tracker, ASGC tracker, [Wikipedia 2022-2026 layoffs](https://en.wikipedia.org/wiki/2022%E2%80%932026_video_game_industry_layoffs) |
| `indeed/` | [hiringlab/job_postings_tracker](https://github.com/hiringlab/job_postings_tracker) (CC BY 4.0) | 
| `bls/` | [BLS OEWS](https://www.bls.gov/oes/) state tables, occupation 15-1252 | 

Hand-curated layoff rows go in `data/manual/layoff_events_manual.csv`
(committed), not here.

Write down the download date of each file in the report: the Steam snapshot
and the trackers change over time.
