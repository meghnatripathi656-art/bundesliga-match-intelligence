-- View: points in the last 5 matches per team (window frame)
CREATE OR REPLACE VIEW v_rolling_form AS
SELECT team_id, match_id, kickoff_utc, points,
       SUM(points) OVER (
           PARTITION BY team_id
           ORDER BY kickoff_utc, match_id
           ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
       ) AS points_last_5
FROM fact_team_match;

-- Q14: Bayern's most recent matches with rolling form
SELECT t.team_name, f.kickoff_utc::date AS match_date, f.points, f.points_last_5
FROM v_rolling_form f JOIN dim_team t USING (team_id)
WHERE t.team_name ILIKE 'FC Bayern M%nchen'
ORDER BY f.kickoff_utc DESC
LIMIT 8;