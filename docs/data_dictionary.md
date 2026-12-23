# Data dictionary

Generated from the live PostgreSQL schema by `make_dictionary.py`.


## dim_league

The two leagues (bl1 = 1. Bundesliga, bl2 = 2. Bundesliga).

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| league_shortcut | VARCHAR(10) | no | PK |  |
| league_name | VARCHAR(100) | no |  |  |
| tier | SMALLINT | no |  |  |

## dim_team

One row per club, with its latest name.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| team_id | INTEGER | no | PK |  |
| team_name | VARCHAR(100) | no |  |  |
| short_name | VARCHAR(50) | yes |  |  |
| icon_url | VARCHAR(300) | yes |  |  |

## dim_venue

Stadiums. The same stadium can appear under several venue_ids (spelling variants in the API).

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| venue_id | INTEGER | no | PK |  |
| city | VARCHAR(100) | yes |  |  |
| stadium | VARCHAR(150) | yes |  |  |

## dq_results

Result of every data-quality rule for every run (ERROR or WARN).

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| check_id | BIGINT | no | PK |  |
| run_id | BIGINT | yes | FK -> etl_run_log.run_id |  |
| rule_name | VARCHAR(150) | no |  |  |
| table_name | VARCHAR(100) | no |  |  |
| severity | VARCHAR(10) | no |  | ERROR rules stop the load of the mart tables, WARN rules are only reported. |
| passed | BOOLEAN | no |  |  |
| failed_rows | INTEGER | no |  |  |
| checked_at | TIMESTAMP WITH TIME ZONE | no |  |  |

## elo_rating

Two rows per match (home and away team): Elo rating before and after the match.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| team_id | INTEGER | no | PK FK -> dim_team.team_id |  |
| match_id | INTEGER | no | PK FK -> fact_match.match_id |  |
| rating_before | NUMERIC(8,2) | no |  |  |
| rating_after | NUMERIC(8,2) | no |  |  |
| k_factor | NUMERIC(6,2) | no |  | K used for this match, including the goal-difference multiplier. |

## etl_run_log

One row per pipeline step and run: start, end, status, rows, error.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| run_id | BIGINT | no | PK |  |
| pipeline_step | VARCHAR(100) | no |  |  |
| started_at | TIMESTAMP WITH TIME ZONE | no |  |  |
| finished_at | TIMESTAMP WITH TIME ZONE | yes |  |  |
| status | VARCHAR(20) | no |  |  |
| rows_extracted | INTEGER | yes |  |  |
| rows_loaded | INTEGER | yes |  |  |
| watermark | TEXT | yes |  |  |
| error_message | TEXT | yes |  |  |

## fact_goal

One row per goal. Goals with score 0-0 (placeholder rows) are removed during loading.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| goal_id | INTEGER | no | PK |  |
| match_id | INTEGER | no | FK -> fact_match.match_id |  |
| minute | SMALLINT | yes |  | Match minute. NULL for about 12% of goals. |
| scorer_id | INTEGER | yes |  |  |
| scorer_name | VARCHAR(100) | yes |  |  |
| score_home_after | SMALLINT | no |  | Home goals after this goal. |
| score_away_after | SMALLINT | no |  |  |
| is_penalty | BOOLEAN | no |  |  |
| is_own_goal | BOOLEAN | no |  |  |
| is_overtime | BOOLEAN | no |  |  |

## fact_match

One row per match, 2010/11 to 2025/26. Scores are final (90 minutes) and halftime results.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| match_id | INTEGER | no | PK |  |
| league_shortcut | VARCHAR(10) | no | FK -> dim_league.league_shortcut |  |
| season_start_year | SMALLINT | no |  | 2024 means season 2024/25. |
| matchday | SMALLINT | no |  |  |
| kickoff_utc | TIMESTAMP WITH TIME ZONE | no |  | Kickoff time in UTC. |
| home_team_id | INTEGER | no | FK -> dim_team.team_id |  |
| away_team_id | INTEGER | no | FK -> dim_team.team_id |  |
| home_goals_ht | SMALLINT | yes |  |  |
| away_goals_ht | SMALLINT | yes |  |  |
| home_goals_ft | SMALLINT | yes |  | Home goals at full time (NULL if the result is missing). |
| away_goals_ft | SMALLINT | yes |  |  |
| is_finished | BOOLEAN | no |  |  |
| attendance | INTEGER | yes |  | Spectators. Missing (NULL or 0) for about 74% of matches in the source. |
| venue_id | INTEGER | yes | FK -> dim_venue.venue_id |  |
| last_update_utc | TIMESTAMP WITH TIME ZONE | yes |  |  |

## model_brier_by_season

Backtest: Brier score of the Elo model and the baseline per test season.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| season | BIGINT | yes |  |  |
| matches | BIGINT | yes |  |  |
| brier_model | DOUBLE PRECISION | yes |  |  |
| brier_baseline | DOUBLE PRECISION | yes |  |  |
| model_better | BOOLEAN | yes |  |  |

## model_calibration

Backtest: predicted probability buckets against actual frequency.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| bucket | TEXT | yes |  |  |
| n | BIGINT | yes |  |  |
| avg_predicted | DOUBLE PRECISION | yes |  |  |
| actual_freq | DOUBLE PRECISION | yes |  |  |

## sim_results

Monte Carlo season simulation: expected points and title, top 4, relegation probabilities.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| league_shortcut | VARCHAR(10) | no | PK |  |
| season_start_year | SMALLINT | no | PK |  |
| as_of_matchday | SMALLINT | no | PK | Last matchday played before the simulation. |
| team_id | INTEGER | no | PK |  |
| expected_points | NUMERIC(5,1) | no |  |  |
| p_title | NUMERIC(5,4) | no |  | Share of the 10,000 simulations in which the team finished first. |
| p_top4 | NUMERIC(5,4) | no |  |  |
| p_relegation | NUMERIC(5,4) | no |  | Share of simulations finishing in the bottom 3. |
| n_sims | INTEGER | no |  |  |
| run_at | TIMESTAMP WITH TIME ZONE | no |  |  |

## table_validation

Points rebuilt from fact_match compared with the official OpenLigaDB table.

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| league_shortcut | VARCHAR(10) | no | PK |  |
| season_start_year | SMALLINT | no | PK |  |
| team_id | INTEGER | no | PK |  |
| official_points | INTEGER | no |  |  |
| computed_points | INTEGER | no |  |  |
| points_diff | INTEGER | no |  | Computed points minus official points. |
