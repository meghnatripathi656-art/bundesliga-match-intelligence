"""Data-quality rules. Each rule counts bad rows; results go to dq_results."""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from src.load.load_data import ROOT

load_dotenv(ROOT / ".env")

TEAM_MATCHES = """
SELECT league_shortcut, season_start_year, home_team_id AS team_id FROM fact_match
UNION ALL
SELECT league_shortcut, season_start_year, away_team_id FROM fact_match
"""

# (rule_name, table_name, severity, SQL that returns the number of bad rows)
RULES = [
    ("season_has_306_matches", "fact_match", "ERROR",
     "SELECT COUNT(*) FROM (SELECT 1 FROM fact_match "
     "GROUP BY league_shortcut, season_start_year HAVING COUNT(*) <> 306) x"),
    ("team_plays_34_matches_per_season", "fact_match", "ERROR",
     f"SELECT COUNT(*) FROM (SELECT 1 FROM ({TEAM_MATCHES}) t "
     "GROUP BY league_shortcut, season_start_year, team_id HAVING COUNT(*) <> 34) x"),
    ("all_matches_finished", "fact_match", "ERROR",
     "SELECT COUNT(*) FROM fact_match WHERE NOT is_finished"),
    ("finished_match_has_final_score", "fact_match", "ERROR",
     "SELECT COUNT(*) FROM fact_match WHERE is_finished "
     "AND (home_goals_ft IS NULL OR away_goals_ft IS NULL)"),
    ("home_team_differs_from_away_team", "fact_match", "ERROR",
     "SELECT COUNT(*) FROM fact_match WHERE home_team_id = away_team_id"),
    ("no_negative_scores", "fact_match", "ERROR",
     "SELECT COUNT(*) FROM fact_match WHERE home_goals_ft < 0 OR away_goals_ft < 0 "
     "OR home_goals_ht < 0 OR away_goals_ht < 0"),
    ("kickoff_inside_season_window", "fact_match", "ERROR",
     "SELECT COUNT(*) FROM fact_match "
     "WHERE kickoff_utc < make_timestamptz(season_start_year, 7, 1, 0, 0, 0, 'UTC') "
     "OR kickoff_utc >= make_timestamptz(season_start_year + 1, 8, 1, 0, 0, 0, 'UTC')"),
    ("goal_belongs_to_existing_match", "fact_goal", "ERROR",
     "SELECT COUNT(*) FROM fact_goal g LEFT JOIN fact_match m USING (match_id) "
     "WHERE m.match_id IS NULL"),
    ("points_diff_zero_except_documented", "table_validation", "ERROR",
     "SELECT COUNT(*) FROM table_validation WHERE points_diff <> 0 "
     "AND NOT (league_shortcut = 'bl2' AND season_start_year = 2010)"),
    ("elo_rating_between_1000_and_2200", "elo_rating", "ERROR",
     "SELECT COUNT(*) FROM elo_rating WHERE rating_before IS NULL OR rating_after IS NULL "
     "OR rating_before NOT BETWEEN 1000 AND 2200 OR rating_after NOT BETWEEN 1000 AND 2200"),
    ("p_title_sums_to_one_per_simulation", "sim_results", "ERROR",
     "SELECT COUNT(*) FROM (SELECT 1 FROM sim_results "
     "GROUP BY league_shortcut, season_start_year, as_of_matchday "
     "HAVING ABS(SUM(p_title) - 1) > 0.001) x"),
    ("halftime_goals_not_above_final", "fact_match", "WARN",
     "SELECT COUNT(*) FROM fact_match WHERE home_goals_ht > home_goals_ft "
     "OR away_goals_ht > away_goals_ft"),
    ("goal_rows_match_final_score", "fact_match", "WARN",
     "SELECT COUNT(*) FROM fact_match m LEFT JOIN "
     "(SELECT match_id, COUNT(*) AS n FROM fact_goal GROUP BY match_id) g USING (match_id) "
     "WHERE m.is_finished AND COALESCE(g.n, 0) <> m.home_goals_ft + m.away_goals_ft"),
    ("goal_scores_never_decrease", "fact_goal", "WARN",
     "SELECT COUNT(*) FROM v_bad_score_matches"),
    ("attendance_known", "fact_match", "WARN",
     "SELECT COUNT(*) FROM fact_match WHERE is_finished AND COALESCE(attendance, 0) = 0"),
    ("goal_minute_known", "fact_goal", "WARN",
     "SELECT COUNT(*) FROM fact_goal WHERE minute IS NULL"),
]


def run_checks(engine, run_id=None):
    """Run every rule, store results in dq_results, return the number of failed ERROR rules."""
    failed_errors = 0
    insert = text(
        "INSERT INTO dq_results (run_id, rule_name, table_name, severity, passed, failed_rows) "
        "VALUES (:run_id, :rule, :tbl, :sev, :passed, :bad)")
    with engine.begin() as conn:
        for rule, table, severity, sql in RULES:
            bad = int(conn.execute(text(sql)).scalar() or 0)
            passed = bad == 0
            if not passed and severity == "ERROR":
                failed_errors += 1
            conn.execute(insert, {"run_id": run_id, "rule": rule, "tbl": table,
                                  "sev": severity, "passed": passed, "bad": bad})
            print(f"{'PASS' if passed else 'FAIL'}  {severity:5}  {rule}  (bad rows: {bad})")
    return failed_errors


if __name__ == "__main__":
    engine = create_engine(os.getenv("DATABASE_URL"))
    errors = run_checks(engine)
    print("failed ERROR rules:", errors)