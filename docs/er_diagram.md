# ER diagram

```mermaid
erDiagram
    dim_league ||--o{ fact_match : "league_shortcut"
    dim_team ||--o{ fact_match : "home_team_id"
    dim_team ||--o{ fact_match : "away_team_id"
    dim_venue ||--o{ fact_match : "venue_id"
    fact_match ||--o{ fact_goal : "match_id"
    fact_match ||--o{ elo_rating : "match_id"
    dim_team ||--o{ elo_rating : "team_id"
    etl_run_log ||--o{ dq_results : "run_id"

    dim_league {
        varchar league_shortcut PK
        varchar league_name
        smallint tier
    }
    dim_team {
        int team_id PK
        varchar team_name
        varchar short_name
        varchar icon_url
    }
    dim_venue {
        int venue_id PK
        varchar city
        varchar stadium
    }
    fact_match {
        int match_id PK
        varchar league_shortcut FK
        smallint season_start_year
        smallint matchday
        timestamptz kickoff_utc
        int home_team_id FK
        int away_team_id FK
        smallint home_goals_ft
        smallint away_goals_ft
        boolean is_finished
        int attendance
        int venue_id FK
    }
    fact_goal {
        int goal_id PK
        int match_id FK
        smallint minute
        varchar scorer_name
        smallint score_home_after
        smallint score_away_after
        boolean is_penalty
    }
    elo_rating {
        int team_id PK
        int match_id PK
        numeric rating_before
        numeric rating_after
        numeric k_factor
    }
    table_validation {
        varchar league_shortcut PK
        smallint season_start_year PK
        int team_id PK
        int official_points
        int computed_points
        int points_diff
    }
    sim_results {
        varchar league_shortcut PK
        smallint season_start_year PK
        smallint as_of_matchday PK
        int team_id PK
        numeric p_title
        numeric p_top4
        numeric p_relegation
    }
    etl_run_log {
        bigint run_id PK
        varchar pipeline_step
        varchar status
        int rows_loaded
    }
    dq_results {
        bigint check_id PK
        bigint run_id FK
        varchar rule_name
        varchar severity
        boolean passed
        int failed_rows
    }
```

`table_validation` and `sim_results` hold a `team_id` and a league and season, but the schema
has no foreign keys on them (as in the project brief), so the diagram shows no lines for them.
Only the main columns are drawn. The full column list is in `data_dictionary.md`.