-- View: two rows per finished match, one from each team's point of view
CREATE OR REPLACE VIEW fact_team_match AS
SELECT match_id, league_shortcut, season_start_year, matchday, kickoff_utc,
       home_team_id AS team_id, away_team_id AS opponent_id, TRUE AS is_home,
       home_goals_ft AS gf, away_goals_ft AS ga,
       CASE WHEN home_goals_ft > away_goals_ft THEN 3
            WHEN home_goals_ft = away_goals_ft THEN 1 ELSE 0 END AS points
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL
UNION ALL
SELECT match_id, league_shortcut, season_start_year, matchday, kickoff_utc,
       away_team_id, home_team_id, FALSE,
       away_goals_ft, home_goals_ft,
       CASE WHEN away_goals_ft > home_goals_ft THEN 3
            WHEN away_goals_ft = home_goals_ft THEN 1 ELSE 0 END
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL;

-- Q13: longest unbeaten streak per team across seasons (gaps and islands)
WITH x AS (
    SELECT team_id, kickoff_utc, points,
           ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY kickoff_utc) AS rn_all,
           ROW_NUMBER() OVER (PARTITION BY team_id, (points > 0) ORDER BY kickoff_utc) AS rn_grp
    FROM fact_team_match
), islands AS (
    SELECT team_id, COUNT(*) AS streak,
           MIN(kickoff_utc)::date AS start_date, MAX(kickoff_utc)::date AS end_date
    FROM x
    WHERE points > 0
    GROUP BY team_id, rn_all - rn_grp
)
SELECT t.team_name, i.streak, i.start_date, i.end_date
FROM islands i JOIN dim_team t USING (team_id)
ORDER BY i.streak DESC
LIMIT 10;