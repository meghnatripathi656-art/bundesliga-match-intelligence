"""Compare points rebuilt from fact_match with the official OpenLigaDB table."""
import json
import os

import pandas as pd
from sqlalchemy import create_engine

from src.load.load_data import RAW_DIR, upsert

COMPUTED_SQL = """
SELECT league_shortcut, season_start_year, team_id, SUM(pts)::int AS computed_points
FROM (
    SELECT league_shortcut, season_start_year, home_team_id AS team_id,
           CASE WHEN home_goals_ft > away_goals_ft THEN 3
                WHEN home_goals_ft = away_goals_ft THEN 1 ELSE 0 END AS pts
    FROM fact_match
    WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
    UNION ALL
    SELECT league_shortcut, season_start_year, away_team_id,
           CASE WHEN away_goals_ft > home_goals_ft THEN 3
                WHEN away_goals_ft = home_goals_ft THEN 1 ELSE 0 END
    FROM fact_match
    WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
) t
GROUP BY 1, 2, 3
"""


def load_official():
    """Read the 32 official table files into one DataFrame."""
    rows = []
    for path in sorted(RAW_DIR.glob("table_*.json")):
        _, league, season = path.stem.split("_")
        for row in json.loads(path.read_text(encoding="utf-8")):
            rows.append({
                "league_shortcut": league,
                "season_start_year": int(season),
                "team_id": row["teamId"],
                "official_points": row["points"],
            })
    return pd.DataFrame(rows)


def load_validation():
    engine = create_engine(os.getenv("DATABASE_URL"))
    official = load_official()
    computed = pd.read_sql(COMPUTED_SQL, engine)
    keys = ["league_shortcut", "season_start_year", "team_id"]
    merged = official.merge(computed, on=keys, how="left")
    merged["computed_points"] = merged["computed_points"].fillna(0).astype(int)
    merged["points_diff"] = merged["computed_points"] - merged["official_points"]
    upsert(engine, merged, "table_validation", keys)
    print("table_validation rows:", len(merged))
    bad = merged[merged["points_diff"] != 0]
    print("Exceptions (points_diff <> 0):", len(bad))
    if len(bad):
        names = pd.read_sql("SELECT team_id, team_name FROM dim_team", engine)
        print(bad.merge(names, on="team_id", how="left").to_string(index=False))


if __name__ == "__main__":
    load_validation()
