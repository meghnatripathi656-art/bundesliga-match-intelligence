-- 03_analysis_queries.sql

-- View: final table of every league-season, rebuilt from fact_match only
CREATE OR REPLACE VIEW v_final_table AS
WITH t AS (
    SELECT league_shortcut, season_start_year, home_team_id AS team_id,
           home_goals_ft AS gf, away_goals_ft AS ga
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL
    UNION ALL
    SELECT league_shortcut, season_start_year, away_team_id,
           away_goals_ft, home_goals_ft
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL
), agg AS (
    SELECT league_shortcut, season_start_year, team_id,
           COUNT(*) AS played,
           SUM(CASE WHEN gf > ga THEN 3 WHEN gf = ga THEN 1 ELSE 0 END) AS points,
           SUM(gf) - SUM(ga) AS goal_diff,
           SUM(gf) AS goals_for
    FROM t GROUP BY 1, 2, 3
)
SELECT *, RANK() OVER (PARTITION BY league_shortcut, season_start_year
                       ORDER BY points DESC, goal_diff DESC, goals_for DESC) AS pos
FROM agg;

-- Q1: champion of every league-season
SELECT f.league_shortcut, f.season_start_year, d.team_name AS champion,
       f.points, f.goal_diff, f.goals_for
FROM v_final_table f JOIN dim_team d USING (team_id)
WHERE f.pos = 1
ORDER BY f.league_shortcut, f.season_start_year;

-- Q2: home win %, draw % and away win % per season
SELECT league_shortcut, season_start_year,
       ROUND(100.0 * AVG((home_goals_ft > away_goals_ft)::int), 1) AS home_win_pct,
       ROUND(100.0 * AVG((home_goals_ft = away_goals_ft)::int), 1) AS draw_pct,
       ROUND(100.0 * AVG((home_goals_ft < away_goals_ft)::int), 1) AS away_win_pct
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL
GROUP BY 1, 2
ORDER BY 1, 2;

-- Q3: home win rate with fans vs behind closed doors / unknown attendance (bl1, 2019-2021)
SELECT season_start_year,
       CASE WHEN COALESCE(attendance, 0) = 0 THEN 'no fans / unknown' ELSE 'with fans' END AS crowd,
       COUNT(*) AS matches,
       ROUND(100.0 * AVG((home_goals_ft > away_goals_ft)::int), 1) AS home_win_pct
FROM fact_match
WHERE league_shortcut = 'bl1' AND season_start_year BETWEEN 2019 AND 2021 AND is_finished
GROUP BY 1, 2
ORDER BY 1, 2;

-- Q4a: goals per match per season
SELECT league_shortcut, season_start_year,
       ROUND(AVG(home_goals_ft + away_goals_ft), 2) AS goals_per_match
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL
GROUP BY 1, 2
ORDER BY 1, 2;

-- Q4b: goals by 15-minute bucket
SELECT CASE WHEN minute BETWEEN 1 AND 15 THEN '01-15'
            WHEN minute BETWEEN 16 AND 30 THEN '16-30'
            WHEN minute BETWEEN 31 AND 45 THEN '31-45'
            WHEN minute BETWEEN 46 AND 60 THEN '46-60'
            WHEN minute BETWEEN 61 AND 75 THEN '61-75'
            WHEN minute BETWEEN 76 AND 90 THEN '76-90'
            WHEN minute > 90 THEN '91+' WHEN minute IS NULL THEN 'unknown' ELSE 'other' END AS bucket,
       COUNT(*) AS goals
FROM fact_goal
GROUP BY 1
ORDER BY 1;

-- Q5: halftime leader: how often does the leading team win, and how often does the trailing team win?
WITH h AS (
    SELECT CASE WHEN home_goals_ht > away_goals_ht THEN home_goals_ft ELSE away_goals_ft END AS lead_ft,
           CASE WHEN home_goals_ht > away_goals_ht THEN away_goals_ft ELSE home_goals_ft END AS trail_ft
    FROM fact_match
    WHERE is_finished AND home_goals_ht IS NOT NULL AND home_goals_ft IS NOT NULL
      AND home_goals_ht <> away_goals_ht
)
SELECT COUNT(*) AS ht_leader_matches,
       SUM((lead_ft > trail_ft)::int) AS leader_won,
       SUM((lead_ft = trail_ft)::int) AS drawn,
       SUM((lead_ft < trail_ft)::int) AS trailing_team_won,
       ROUND(100.0 * AVG((lead_ft > trail_ft)::int), 1) AS p_win_when_leading_pct
FROM h;

-- View: matches whose goal rows have an impossible score sequence (a score goes down)
CREATE OR REPLACE VIEW v_bad_score_matches AS
SELECT DISTINCT match_id FROM (
    SELECT match_id, score_home_after AS h, score_away_after AS a,
           LAG(score_home_after) OVER w AS ph, LAG(score_away_after) OVER w AS pa
    FROM fact_goal
    WINDOW w AS (PARTITION BY match_id ORDER BY goal_id)
) s
WHERE h < ph OR a < pa;

-- Q6: biggest comebacks: the winner trailed by 2 or more goals at some point (from fact_goal)
SELECT m.match_id, m.season_start_year AS season, th.team_name AS home, ta.team_name AS away,
       m.home_goals_ft || '-' || m.away_goals_ft AS final_score, d.max_deficit
FROM fact_match m
JOIN (
    SELECT m2.match_id,
           MAX(CASE WHEN m2.home_goals_ft > m2.away_goals_ft THEN g.score_away_after - g.score_home_after
                    WHEN m2.away_goals_ft > m2.home_goals_ft THEN g.score_home_after - g.score_away_after END) AS max_deficit
    FROM fact_match m2 JOIN fact_goal g USING (match_id)
    WHERE m2.is_finished AND m2.match_id NOT IN (SELECT match_id FROM v_bad_score_matches)
    GROUP BY m2.match_id
) d USING (match_id)
JOIN dim_team th ON th.team_id = m.home_team_id
JOIN dim_team ta ON ta.team_id = m.away_team_id
WHERE d.max_deficit >= 2
ORDER BY d.max_deficit DESC, m.kickoff_utc DESC
LIMIT 10;

-- Q7: late drama: goals after minute 85 that changed the match result
WITH s AS (
    SELECT g.match_id, g.minute,
           g.score_home_after AS h, g.score_away_after AS a,
           COALESCE(LAG(g.score_home_after) OVER w, 0) AS ph,
           COALESCE(LAG(g.score_away_after) OVER w, 0) AS pa
    FROM fact_goal g
    WHERE g.match_id NOT IN (SELECT match_id FROM v_bad_score_matches)
    WINDOW w AS (PARTITION BY g.match_id ORDER BY g.goal_id)
)
SELECT CASE WHEN ph = pa THEN 'draw -> lead'
            WHEN h = a THEN 'lead -> draw'
            ELSE 'lead changed' END AS change_type,
       COUNT(*) AS late_goals
FROM s
WHERE minute > 85 AND SIGN(h - a) <> SIGN(ph - pa)
GROUP BY 1
ORDER BY 2 DESC;

-- Q8b: share of penalties among all goals, per league
SELECT m.league_shortcut, COUNT(*) AS goals, SUM(g.is_penalty::int) AS penalties,
       ROUND(100.0 * AVG(g.is_penalty::int), 1) AS penalty_pct
FROM fact_goal g JOIN fact_match m USING (match_id)
GROUP BY 1
ORDER BY 1;

-- Q10: matchdays with the most goals in history (only full matchdays of 9 matches)
SELECT league_shortcut, season_start_year, matchday, COUNT(*) AS matches,
       SUM(home_goals_ft + away_goals_ft) AS goals
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL
GROUP BY 1, 2, 3
HAVING COUNT(*) = 9
ORDER BY goals DESC, season_start_year DESC
LIMIT 5;

-- View: goals per scorer per league-season (own goals excluded), ranked
CREATE OR REPLACE VIEW v_top_scorers AS
WITH s AS (
    SELECT m.league_shortcut, m.season_start_year, g.scorer_id,
           MAX(g.scorer_name) AS scorer_name,
           COUNT(*) AS goals, SUM(g.is_penalty::int) AS penalties
    FROM fact_goal g JOIN fact_match m USING (match_id)
    WHERE g.scorer_id IS NOT NULL AND g.scorer_id <> 0 AND NOT g.is_own_goal
    GROUP BY 1, 2, 3
)
SELECT *, ROW_NUMBER() OVER (PARTITION BY league_shortcut, season_start_year
                             ORDER BY goals DESC, penalties ASC) AS rnk
FROM s;
-- Q8a: top 10 scorers per league-season, with share of penalties
SELECT league_shortcut, season_start_year, rnk, scorer_name, goals, penalties,
       ROUND(100.0 * penalties / goals, 1) AS penalty_pct
FROM v_top_scorers
WHERE rnk <= 10
ORDER BY league_shortcut, season_start_year, rnk;
-- Q9a: average attendance per stadium (only matches with attendance > 0)
SELECT v.stadium, ROUND(AVG(m.attendance)) AS avg_attendance, COUNT(*) AS matches_with_attendance
FROM fact_match m JOIN dim_venue v USING (venue_id)
WHERE m.attendance > 0
GROUP BY v.venue_id, v.stadium
ORDER BY 2 DESC
LIMIT 10;

-- Q9b: correlation between attendance and home points
SELECT ROUND(CORR(attendance, CASE WHEN home_goals_ft > away_goals_ft THEN 3
                                   WHEN home_goals_ft = away_goals_ft THEN 1 ELSE 0 END)::numeric, 3) AS correlation,
       COUNT(*) AS matches_used
FROM fact_match
WHERE is_finished AND attendance > 0 AND home_goals_ft IS NOT NULL;

-- ===== Q11, Q12, Q17 =====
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

-- ===== Q13 =====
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

-- ===== Q14 =====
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

-- ===== Q15, Q16 =====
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

-- ===== Q18 =====
-- Q18: EXPLAIN ANALYZE of the rolling-form query, before and after indexes
DROP INDEX IF EXISTS idx_match_home_team_kickoff;
DROP INDEX IF EXISTS idx_match_away_team_kickoff;
ANALYZE fact_match;

-- \echo ===== BEFORE INDEX =====
EXPLAIN ANALYZE
SELECT team_id, kickoff_utc, points, points_last_5
FROM v_rolling_form
WHERE team_id = (SELECT team_id FROM dim_team WHERE team_name ILIKE 'FC Bayern M%nchen' LIMIT 1)
ORDER BY kickoff_utc DESC
LIMIT 8;

CREATE INDEX idx_match_home_team_kickoff ON fact_match (home_team_id, kickoff_utc);
CREATE INDEX idx_match_away_team_kickoff ON fact_match (away_team_id, kickoff_utc);
ANALYZE fact_match;

-- \echo ===== AFTER INDEX =====
EXPLAIN ANALYZE
SELECT team_id, kickoff_utc, points, points_last_5
FROM v_rolling_form
WHERE team_id = (SELECT team_id FROM dim_team WHERE team_name ILIKE 'FC Bayern M%nchen' LIMIT 1)
ORDER BY kickoff_utc DESC
LIMIT 8;
