-- Q18: EXPLAIN ANALYZE of the rolling-form query, before and after indexes
DROP INDEX IF EXISTS idx_match_home_team_kickoff;
DROP INDEX IF EXISTS idx_match_away_team_kickoff;
ANALYZE fact_match;

\echo ===== BEFORE INDEX =====
EXPLAIN ANALYZE
SELECT team_id, kickoff_utc, points, points_last_5
FROM v_rolling_form
WHERE team_id = (SELECT team_id FROM dim_team WHERE team_name ILIKE 'FC Bayern M%nchen' LIMIT 1)
ORDER BY kickoff_utc DESC
LIMIT 8;

CREATE INDEX idx_match_home_team_kickoff ON fact_match (home_team_id, kickoff_utc);
CREATE INDEX idx_match_away_team_kickoff ON fact_match (away_team_id, kickoff_utc);
ANALYZE fact_match;

\echo ===== AFTER INDEX =====
EXPLAIN ANALYZE
SELECT team_id, kickoff_utc, points, points_last_5
FROM v_rolling_form
WHERE team_id = (SELECT team_id FROM dim_team WHERE team_name ILIKE 'FC Bayern M%nchen' LIMIT 1)
ORDER BY kickoff_utc DESC
LIMIT 8;