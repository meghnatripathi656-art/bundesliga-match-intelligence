-- Q11: every team-season where the rebuilt points differ from the official table
SELECT v.league_shortcut, v.season_start_year, t.team_name,
       v.official_points, v.computed_points, v.points_diff
FROM table_validation v JOIN dim_team t USING (team_id)
WHERE v.points_diff <> 0
ORDER BY 1, 2, 3;
-- Finding: all 18 exceptions are bl2 2010/11. The API's official table shows 0 points
-- for every team that season, while the 306 matches are complete.

-- Q12: do the goal rows per match equal home_goals_ft + away_goals_ft?
SELECT COUNT(*) AS finished_matches,
       SUM((COALESCE(g.n, 0) <> m.home_goals_ft + m.away_goals_ft)::int) AS mismatches,
       ROUND(100.0 * AVG((COALESCE(g.n, 0) <> m.home_goals_ft + m.away_goals_ft)::int), 2) AS mismatch_pct,
       SUM((COALESCE(g.n, 0) < m.home_goals_ft + m.away_goals_ft)::int) AS fewer_goal_rows,
       SUM((COALESCE(g.n, 0) > m.home_goals_ft + m.away_goals_ft)::int) AS more_goal_rows
FROM fact_match m
LEFT JOIN (SELECT match_id, COUNT(*) AS n FROM fact_goal GROUP BY match_id) g USING (match_id)
WHERE m.is_finished AND m.home_goals_ft IS NOT NULL;
-- Finding: most mismatches are matches with fewer goal rows than goals (volunteers did not enter every goal).

-- Q17: share of test-season matches (bl1, 2019-2025) won by the Elo favourite
-- The home bonus 70 is the value fitted on the training seasons (src/model/elo_params.json).
WITH m AS (
    SELECT fm.home_goals_ft AS hg, fm.away_goals_ft AS ag,
           eh.rating_before + 70 AS rh, ea.rating_before AS ra
    FROM fact_match fm
    JOIN elo_rating eh ON eh.match_id = fm.match_id AND eh.team_id = fm.home_team_id
    JOIN elo_rating ea ON ea.match_id = fm.match_id AND ea.team_id = fm.away_team_id
    WHERE fm.league_shortcut = 'bl1' AND fm.season_start_year >= 2019 AND fm.is_finished
), w AS (
    SELECT hg, ag,
           CASE WHEN rh > ra THEN hg > ag ELSE ag > hg END AS favourite_won
    FROM m
)
SELECT COUNT(*) AS matches,
       ROUND(100.0 * AVG(favourite_won::int), 1) AS favourite_won_pct_all,
       ROUND(100.0 * AVG(favourite_won::int) FILTER (WHERE hg <> ag), 1) AS favourite_won_pct_no_draws
FROM w;