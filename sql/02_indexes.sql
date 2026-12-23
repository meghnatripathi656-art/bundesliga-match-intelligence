-- 02_indexes.sql: indexes on the columns we join and filter on
CREATE INDEX IF NOT EXISTS idx_match_home_team_kickoff ON fact_match (home_team_id, kickoff_utc);
CREATE INDEX IF NOT EXISTS idx_match_away_team_kickoff ON fact_match (away_team_id, kickoff_utc);
CREATE INDEX IF NOT EXISTS idx_match_league_season_md ON fact_match (league_shortcut, season_start_year, matchday);
CREATE INDEX IF NOT EXISTS idx_goal_match ON fact_goal (match_id);