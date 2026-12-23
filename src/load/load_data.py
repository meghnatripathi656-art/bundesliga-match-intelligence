"""Parse raw OpenLigaDB JSON and load dims, matches and goals into PostgreSQL."""
import json
import os
import re
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
load_dotenv(ROOT / ".env")


def upsert(engine, df, table, key_cols):
    """Load a DataFrame into `table` without creating duplicates."""
    stage = f"stg_{table}"
    df.to_sql(stage, engine, if_exists="replace", index=False,
              method="multi", chunksize=2000)
    cols = list(df.columns)
    update_cols = [c for c in cols if c not in key_cols]
    if update_cols:
        action = "DO UPDATE SET " + ", ".join(f"{c} = EXCLUDED.{c}" for c in update_cols)
    else:
        action = "DO NOTHING"
    sql = f"""
        INSERT INTO {table} ({", ".join(cols)})
        SELECT {", ".join(cols)} FROM {stage}
        ON CONFLICT ({", ".join(key_cols)}) {action};
    """
    with engine.begin() as conn:
        conn.execute(text(sql))
        conn.execute(text(f"DROP TABLE {stage}"))


def get_result(match, type_id):
    """Return (team1_points, team2_points) for a result type, or (None, None)."""
    for result in match.get("matchResults") or []:
        if result.get("resultTypeID") == type_id:
            return result.get("pointsTeam1"), result.get("pointsTeam2")
    names = {1: ("Halbzeitergebnis", "Halbzeit"), 2: ("Endergebnis",)}[type_id]
    for result in match.get("matchResults") or []:
        if result.get("resultName") in names:
            return result.get("pointsTeam1"), result.get("pointsTeam2")
    return None, None


def kickoff_utc(match):
    """Kickoff as a UTC timestamp (NaT if missing)."""
    utc = match.get("matchDateTimeUTC")
    if utc:
        return pd.to_datetime(utc, utc=True)
    local = match.get("matchDateTime")
    if local:
        return (pd.to_datetime(local)
                .tz_localize("Europe/Berlin", ambiguous=True, nonexistent="shift_forward")
                .tz_convert("UTC"))
    return pd.NaT


def last_update_utc(match):
    """lastUpdateDateTime comes in local German time, convert to UTC."""
    value = match.get("lastUpdateDateTime")
    if not value:
        return pd.NaT
    return (pd.to_datetime(value)
            .tz_localize("Europe/Berlin", ambiguous=True, nonexistent="shift_forward")
            .tz_convert("UTC"))


def parse_all():
    """Read every raw match file and return DataFrames for each table."""
    leagues, teams, venues, matches, goals = {}, {}, {}, [], []
    for path in sorted(RAW_DIR.glob("bl[12]_*.json")):
        league, season = path.stem.split("_")
        season = int(season)
        data = json.loads(path.read_text(encoding="utf-8"))
        for m in data:
            name = re.sub(r"\s*\d{4}/\d{4}$", "", m.get("leagueName") or league)
            leagues[league] = (league, name, 1 if league == "bl1" else 2)
            for key in ("team1", "team2"):
                t = m[key]
                teams[t["teamId"]] = (t["teamId"], t["teamName"],
                                      t.get("shortName"), t.get("teamIconUrl"))
            loc = m.get("location")
            venue_id = None
            if loc and loc.get("locationID") is not None:
                venue_id = loc["locationID"]
                venues[venue_id] = (venue_id, loc.get("locationCity"),
                                    loc.get("locationStadium"))
            ht1, ht2 = get_result(m, 1)
            ft1, ft2 = get_result(m, 2)
            matches.append({
                "match_id": m["matchID"],
                "league_shortcut": league,
                "season_start_year": season,
                "matchday": (m.get("group") or {}).get("groupOrderID"),
                "kickoff_utc": kickoff_utc(m),
                "home_team_id": m["team1"]["teamId"],
                "away_team_id": m["team2"]["teamId"],
                "home_goals_ht": ht1, "away_goals_ht": ht2,
                "home_goals_ft": ft1, "away_goals_ft": ft2,
                "is_finished": bool(m.get("matchIsFinished")),
                "attendance": m.get("numberOfViewers"),
                "venue_id": venue_id,
                "last_update_utc": last_update_utc(m),
            })
            for g in m.get("goals") or []:
                if g.get("scoreTeam1") is None or g.get("scoreTeam2") is None:
                    continue
                if g["scoreTeam1"] == 0 and g["scoreTeam2"] == 0:
                    continue  # placeholder row: a goal cannot leave the score 0-0
                goals.append({
                    "goal_id": g["goalID"],
                    "match_id": m["matchID"],
                    "minute": g.get("matchMinute"),
                    "scorer_id": g.get("goalGetterID"),
                    "scorer_name": g.get("goalGetterName"),
                    "score_home_after": g["scoreTeam1"],
                    "score_away_after": g["scoreTeam2"],
                    "is_penalty": bool(g.get("isPenalty")),
                    "is_own_goal": bool(g.get("isOwnGoal")),
                    "is_overtime": bool(g.get("isOvertime")),
                })

    dim_league = pd.DataFrame(leagues.values(), columns=["league_shortcut", "league_name", "tier"])
    dim_team = pd.DataFrame(teams.values(), columns=["team_id", "team_name", "short_name", "icon_url"])
    dim_venue = pd.DataFrame(venues.values(), columns=["venue_id", "city", "stadium"])
    fact_match = pd.DataFrame(matches).drop_duplicates("match_id", keep="last")
    fact_goal = pd.DataFrame(goals).drop_duplicates("goal_id", keep="last")

    int_cols = ["matchday", "home_goals_ht", "away_goals_ht", "home_goals_ft",
                "away_goals_ft", "attendance", "venue_id"]
    for col in int_cols:
        fact_match[col] = pd.to_numeric(fact_match[col]).astype("Int64")
    for col in ["minute", "scorer_id"]:
        fact_goal[col] = pd.to_numeric(fact_goal[col]).astype("Int64")

    bad = fact_match["kickoff_utc"].isna() | fact_match["matchday"].isna()
    if bad.any():
        print("WARNING: dropping matches without kickoff/matchday:", int(bad.sum()))
        fact_match = fact_match[~bad]
    return dim_league, dim_team, dim_venue, fact_match, fact_goal


def load_all():
    engine = create_engine(os.getenv("DATABASE_URL"))
    dim_league, dim_team, dim_venue, fact_match, fact_goal = parse_all()

    upsert(engine, dim_league, "dim_league", ["league_shortcut"])
    upsert(engine, dim_team, "dim_team", ["team_id"])
    upsert(engine, dim_venue, "dim_venue", ["venue_id"])
    upsert(engine, fact_match, "fact_match", ["match_id"])

    # goals are replaced as a set per match, inside one transaction
    fact_goal = fact_goal[fact_goal["match_id"].isin(fact_match["match_id"])]
    match_ids = [int(x) for x in fact_match["match_id"]]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM fact_goal WHERE match_id = ANY(:ids)"),
                     {"ids": match_ids})
        fact_goal.to_sql("fact_goal", conn, if_exists="append", index=False,
                         method="multi", chunksize=2000)

    with engine.connect() as conn:
        for table in ["dim_league", "dim_team", "dim_venue", "fact_match", "fact_goal"]:
            count = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            print(f"{table}: {count} rows")


if __name__ == "__main__":
    load_all()
