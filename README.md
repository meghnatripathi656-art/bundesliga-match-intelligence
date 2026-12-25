# Bundesliga Match Intelligence

**Live app:** https://bundesliga-match-intelligence-u2jgfvwunqrw96hvgzmjwp.streamlit.app/

Elo ratings, season simulations and home advantage for the 1. and 2. Bundesliga, built on
16 seasons (2010/11 to 2025/26) of data from the free OpenLigaDB API and stored in PostgreSQL.

## Objectives

1. Collect all matches and goals of bl1 and bl2 and store them in a clean PostgreSQL schema.
2. Rebuild the official league table from raw matches and compare it with the API table.
3. Build an Elo rating model, fitted on 2010-2018 and tested on 2019-2025 (no tuning on test seasons).
4. Simulate seasons with Monte Carlo (10,000 runs, Poisson goals) to get title, top 4 and relegation probabilities.
5. Show everything in a Streamlit app that reads SQL only.

## Project structure

```
src/extract/      download raw JSON from the API (data/raw/)
src/transform/    (reserved, parsing lives in src/load/load_data.py)
src/load/         parsers, upserts, table validation
src/quality/      data-quality rules (checks.py)
src/model/        Elo (elo.py), backtest, simulation, pipeline refresh steps
src/pipeline.py   one-command pipeline
sql/              01_schema.sql, 02_indexes.sql, 03_analysis_queries.sql (all SQL tasks)
app/              Streamlit app (Home.py and pages/)
tests/            pytest tests
docs/             ER diagram, data dictionary, backtest tables
data/raw/         raw API responses (git-ignored)
```

## Setup

Requirements: Python 3.12 and PostgreSQL 16.

1. Create the virtual environment and install packages:

   ```
   py -3.12 -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Create the database. With Docker: `docker compose up -d`.
   Without Docker, install PostgreSQL locally and create the user and database:

   ```sql
   CREATE USER analyst WITH PASSWORD 'change_me';
   CREATE DATABASE capstone OWNER analyst;
   ```

3. Copy `.env.example` to `.env` (the database URL is read from `.env`, which is git-ignored).

4. Create the tables, indexes and views, in this order:

   ```
   psql -U analyst -d capstone -h localhost -f sql/01_schema.sql
   psql -U analyst -d capstone -h localhost -f sql/02_indexes.sql
   psql -U analyst -d capstone -h localhost -f sql/03_analysis_queries.sql
   ```

   `03_analysis_queries.sql` also creates the views used by the quality rules and the app
   (`v_final_table`, `fact_team_match`, `v_bad_score_matches`, ...).

## Run the pipeline

```
python -m src.pipeline --mode full          # download missing raw files, load everything
python -m src.pipeline --mode incremental   # re-fetch only the latest season
```

Steps: extract, load, validate_table, quality_checks, update_elo, simulate_latest,
quality_checks_marts. Every step is written to `etl_run_log` and retried up to 3 times.
If an ERROR data-quality rule fails, the pipeline stops before the Elo and simulation tables
are refreshed. The raw files in `data/raw/` are enough to rebuild the database without calling the API.

Model steps that are run on their own:

```
python -m src.model.elo                          # fit K and home bonus on 2010-2018, rate all matches
python -m src.model.backtest                     # Brier score and calibration on 2019-2025
python -m src.model.save_backtest                # store the backtest tables in PostgreSQL
python -m src.model.simulate --season 2025       # simulate every matchday of one season
```

The fitted parameters are saved in `src/model/elo_params.json` and `src/model/sim_params.json`.

## Run the tests and the app

```
python -m pytest tests -q
streamlit run app\Home.py
```

## Demo walkthrough

1. **Home**: row counts straight from PostgreSQL.
2. **Time Machine**: pick league, season and a matchday; the table is rebuilt from `fact_match`.
3. **Title Race**: probabilities of title, top 4 and relegation after every matchday.
4. **Home Advantage**: home win rate per season, 2020/21 highlighted.
5. **Data Health**: pipeline log, data-quality results and the table-validation exceptions.
6. **Model Report Card**: Brier score and calibration chart on the test seasons.
7. **Team Profile**: Elo curve, home vs away points, last 10 results.
8. **Match Predictor**: win, draw and loss probabilities and scoreline heatmap for two teams.

## Key results

- 9,792 matches (32 complete league-seasons of 306 matches) and 27,888 goal rows loaded.
- Rebuilt points equal the official table in 31 of 32 league-seasons. The only exceptions are the
  18 teams of bl2 2010/11, where the API's official table shows 0 points for everyone.
- Elo model (K = 15, home bonus = 70, fitted on 2010-2018): test Brier score 0.5936 against 0.6504
  for the naive baseline. It is better in each of the 7 test seasons.
- Query 18: the rolling-form query went from 9.8 ms (sequential scan) to 3.6 ms (index scan) after
  adding indexes on `fact_match (home_team_id, kickoff_utc)` and `(away_team_id, kickoff_utc)`.
  These are single runs on a small table, so the exact milliseconds will vary.
- 16 data-quality rules (11 ERROR, 5 WARN) are stored in `dq_results` on every run, and 12 pytest tests pass.

## Where the model works and where it does not

- It beats the baseline in every test season, but it is overconfident at high probabilities
  (predicted 80-90%, actual about 77%).
- One fixed home bonus is used for all seasons; 2024/25 was its weakest season.
- Simulation probabilities come from this model only and were not backtested separately.
- Tested on bl1 only.

## Known data issues

- Volunteer-entered data: 282 matches (2.88%) have a different number of goal rows than goals in the
  final score (267 with fewer rows, 15 with more).
- 57 matches have an impossible goal sequence (a score goes down); they are excluded from the comeback
  and late-drama queries.
- 94 placeholder goal rows with score 0-0 are removed while loading.
- Attendance is missing for about 74% of matches, so fans vs no fans cannot be compared match by match.
- About 12% of goals have no minute.
- bl2 2010/11 stores all results with `resultTypeID` 0, so the parser also matches by result name.
- The same stadium can have several `venue_id`s.

## Documentation

- ER diagram: `docs/er_diagram.md`
- Data dictionary: `docs/data_dictionary.md`
- All SQL tasks: `sql/03_analysis_queries.sql`

Data source: OpenLigaDB (https://api.openligadb.de/).