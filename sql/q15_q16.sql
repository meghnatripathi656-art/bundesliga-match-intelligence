-- Q16: top 10 highest Elo ratings ever reached (each team's own peak), with date
SELECT team_name, peak_rating, peak_date
FROM (
    SELECT DISTINCT ON (e.team_id)
           t.team_name, ROUND(e.rating_after, 1) AS peak_rating,
           m.kickoff_utc::date AS peak_date
    FROM elo_rating e
    JOIN fact_match m USING (match_id)
    JOIN dim_team t ON t.team_id = e.team_id
    ORDER BY e.team_id, e.rating_after DESC
) x
ORDER BY peak_rating DESC
LIMIT 10;

-- Q15: teams promoted from bl2: Elo before promotion vs points in their first bl1 season
CREATE OR REPLACE VIEW v_promoted_teams AS
WITH promoted AS (
    SELECT b2.team_id, b2.season_start_year AS bl2_season,
           b1.season_start_year AS bl1_season, b1.points AS bl1_points
    FROM v_final_table b2
    JOIN v_final_table b1
      ON b1.team_id = b2.team_id AND b1.league_shortcut = 'bl1'
     AND b1.season_start_year = b2.season_start_year + 1
    WHERE b2.league_shortcut = 'bl2'
), last_bl2 AS (
    SELECT DISTINCT ON (p.team_id, p.bl2_season)
           p.team_id, p.bl2_season, e.rating_after
    FROM promoted p
    JOIN fact_match m ON m.league_shortcut = 'bl2'
     AND m.season_start_year = p.bl2_season
     AND p.team_id IN (m.home_team_id, m.away_team_id)
    JOIN elo_rating e ON e.match_id = m.match_id AND e.team_id = p.team_id
    ORDER BY p.team_id, p.bl2_season, m.kickoff_utc DESC, m.match_id DESC
)
SELECT t.team_name, p.bl2_season, ROUND(l.rating_after) AS elo_before_promotion,
       p.bl1_season, p.bl1_points
FROM promoted p
JOIN last_bl2 l USING (team_id, bl2_season)
JOIN dim_team t USING (team_id);

SELECT COUNT(*) AS promoted_teams,
       ROUND(CORR(elo_before_promotion::float, bl1_points::float)::numeric, 3) AS correlation
FROM v_promoted_teams;

SELECT team_name, bl2_season, elo_before_promotion, bl1_season, bl1_points
FROM v_promoted_teams
ORDER BY bl1_season DESC, bl1_points DESC
LIMIT 8;