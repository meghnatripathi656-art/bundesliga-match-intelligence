"""Write docs/data_dictionary.md from the live PostgreSQL schema."""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

TABLE_NOTES = {
    "dim_league": "The two leagues (bl1 = 1. Bundesliga, bl2 = 2. Bundesliga).",
    "dim_team": "One row per club, with its latest name.",
    "dim_venue": "Stadiums. The same stadium can appear under several venue_ids (spelling variants in the API).",
    "fact_match": "One row per match, 2010/11 to 2025/26. Scores are final (90 minutes) and halftime results.",
    "fact_goal": "One row per goal. Goals with score 0-0 (placeholder rows) are removed during loading.",
    "elo_rating": "Two rows per match (home and away team): Elo rating before and after the match.",
    "table_validation": "Points rebuilt from fact_match compared with the official OpenLigaDB table.",
    "sim_results": "Monte Carlo season simulation: expected points and title, top 4, relegation probabilities.",
    "etl_run_log": "One row per pipeline step and run: start, end, status, rows, error.",
    "dq_results": "Result of every data-quality rule for every run (ERROR or WARN).",
    "model_brier_by_season": "Backtest: Brier score of the Elo model and the baseline per test season.",
    "model_calibration": "Backtest: predicted probability buckets against actual frequency.",
}
COLUMN_NOTES = {
    "fact_match.season_start_year": "2024 means season 2024/25.",
    "fact_match.kickoff_utc": "Kickoff time in UTC.",
    "fact_match.home_goals_ft": "Home goals at full time (NULL if the result is missing).",
    "fact_match.attendance": "Spectators. Missing (NULL or 0) for about 74% of matches in the source.",
    "fact_goal.minute": "Match minute. NULL for about 12% of goals.",
    "fact_goal.score_home_after": "Home goals after this goal.",
    "elo_rating.k_factor": "K used for this match, including the goal-difference multiplier.",
    "table_validation.points_diff": "Computed points minus official points.",
    "sim_results.as_of_matchday": "Last matchday played before the simulation.",
    "sim_results.p_title": "Share of the 10,000 simulations in which the team finished first.",
    "sim_results.p_relegation": "Share of simulations finishing in the bottom 3.",
    "dq_results.severity": "ERROR rules stop the load of the mart tables, WARN rules are only reported.",
}

COLUMNS = """
SELECT c.table_name, c.column_name, c.data_type, c.character_maximum_length,
       c.numeric_precision, c.numeric_scale, c.is_nullable
FROM information_schema.columns c
WHERE c.table_schema = 'public'
  AND c.table_name IN (SELECT table_name FROM information_schema.tables
                       WHERE table_schema = 'public' AND table_type = 'BASE TABLE')
  AND c.table_name NOT LIKE 'stg_%'
ORDER BY c.table_name, c.ordinal_position
"""
PKS = """
SELECT tc.table_name, k.column_name
FROM information_schema.table_constraints tc
JOIN information_schema.key_column_usage k
  ON tc.constraint_name = k.constraint_name AND tc.table_schema = k.table_schema
WHERE tc.constraint_type = 'PRIMARY KEY' AND tc.table_schema = 'public'
"""
FKS = """
SELECT tc.table_name, kcu.column_name, ccu.table_name AS ref_table, ccu.column_name AS ref_column
FROM information_schema.table_constraints tc
JOIN information_schema.key_column_usage kcu
  ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
JOIN information_schema.constraint_column_usage ccu
  ON ccu.constraint_name = tc.constraint_name AND ccu.table_schema = tc.table_schema
WHERE tc.constraint_type = 'FOREIGN KEY' AND tc.table_schema = 'public'
"""


def type_name(row):
    if row["data_type"] == "character varying":
        return f"VARCHAR({row['character_maximum_length']})"
    if row["data_type"] == "numeric" and row["numeric_precision"]:
        return f"NUMERIC({row['numeric_precision']},{row['numeric_scale']})"
    return row["data_type"].upper()


def main():
    engine = create_engine(os.getenv("DATABASE_URL"))
    with engine.connect() as conn:
        columns = [dict(r) for r in conn.execute(text(COLUMNS)).mappings()]
        pks = {(r["table_name"], r["column_name"]) for r in conn.execute(text(PKS)).mappings()}
        fks = {(r["table_name"], r["column_name"]): f"{r['ref_table']}.{r['ref_column']}"
               for r in conn.execute(text(FKS)).mappings()}

    lines = ["# Data dictionary", "",
             "Generated from the live PostgreSQL schema by `make_dictionary.py`.", ""]
    current = None
    for col in columns:
        table = col["table_name"]
        if table != current:
            current = table
            lines += ["", f"## {table}", "", TABLE_NOTES.get(table, ""), "",
                      "| Column | Type | Null | Key | Notes |", "|---|---|---|---|---|"]
        key = "PK" if (table, col["column_name"]) in pks else ""
        if (table, col["column_name"]) in fks:
            key = (key + " " if key else "") + "FK -> " + fks[(table, col["column_name"])]
        note = COLUMN_NOTES.get(f"{table}.{col['column_name']}", "")
        lines.append(f"| {col['column_name']} | {type_name(col)} | "
                     f"{'yes' if col['is_nullable'] == 'YES' else 'no'} | {key} | {note} |")

    out = ROOT / "docs" / "data_dictionary.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("tables:", sum(1 for line in lines if line.startswith("## ")), "| written:", out)


if __name__ == "__main__":
    main()