"""Elo ratings: fit K and home bonus on 2010-2018, then rate every match."""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

from src.load.load_data import ROOT, upsert

load_dotenv(ROOT / ".env")
PARAMS_FILE = Path(__file__).with_name("elo_params.json")
TRAIN_LAST_SEASON = 2018
START_RATING = 1500.0
K_GRID = [10, 15, 20, 25, 30, 40, 50]
HOME_GRID = [30, 50, 70, 90, 110]
DRAW_GRID = [round(x, 2) for x in np.arange(0.20, 0.70, 0.05)]


def goal_multiplier(goal_diff):
    """Bigger wins move the rating more."""
    gd = abs(goal_diff)
    if gd <= 1:
        return 1.0
    if gd == 2:
        return 1.5
    return (11 + gd) / 8


def expected_home(diff):
    """Expected score of the home team from the rating difference."""
    return 1.0 / (1.0 + 10 ** (-diff / 400.0))


def outcome_probs(diff, draw_width):
    """Ordered-logit style probabilities (home win, draw, away win)."""
    x = np.asarray(diff, dtype=float) * np.log(10) / 400.0
    p_home = 1.0 / (1.0 + np.exp(-(x - draw_width)))
    p_away = 1.0 / (1.0 + np.exp(-(-x - draw_width)))
    return p_home, 1.0 - p_home - p_away, p_away


def load_matches(engine, last_season=None):
    """Finished matches in kickoff order (ties broken by match_id)."""
    sql = ("SELECT match_id, league_shortcut, season_start_year, kickoff_utc, "
           "home_team_id, away_team_id, home_goals_ft, away_goals_ft "
           "FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL")
    if last_season:
        sql += f" AND season_start_year <= {int(last_season)}"
    sql += " ORDER BY kickoff_utc, match_id"
    return pd.read_sql(sql, engine)


def run_elo(matches, k, home_bonus):
    """Rate matches in kickoff order. rating_before only uses earlier matches."""
    ratings, team_league, out = {}, {}, []
    for m in matches.itertuples(index=False):
        for team in (m.home_team_id, m.away_team_id):
            if team not in ratings:
                peers = [r for t, r in ratings.items()
                         if team_league[t] == m.league_shortcut]
                ratings[team] = float(np.mean(peers)) if peers else START_RATING
            team_league[team] = m.league_shortcut
        rh, ra = ratings[m.home_team_id], ratings[m.away_team_id]
        diff = rh + home_bonus - ra
        goal_diff = m.home_goals_ft - m.away_goals_ft
        score = 1.0 if goal_diff > 0 else 0.5 if goal_diff == 0 else 0.0
        k_eff = k * goal_multiplier(goal_diff)
        delta = k_eff * (score - expected_home(diff))
        ratings[m.home_team_id] = rh + delta
        ratings[m.away_team_id] = ra - delta
        out.append((m.match_id, rh, ra, rh + delta, ra - delta, k_eff, diff))
    cols = ["match_id", "home_before", "away_before", "home_after",
            "away_after", "k_eff", "diff"]
    return matches.merge(pd.DataFrame(out, columns=cols), on="match_id")


def brier(df, draw_width):
    """Multi-class Brier score."""
    p_home, p_draw, p_away = outcome_probs(df["diff"].to_numpy(), draw_width)
    probs = np.column_stack([p_home, p_draw, p_away])
    actual = np.column_stack([
        df["home_goals_ft"] > df["away_goals_ft"],
        df["home_goals_ft"] == df["away_goals_ft"],
        df["home_goals_ft"] < df["away_goals_ft"]]).astype(float)
    return float(((probs - actual) ** 2).sum(axis=1).mean())


def fit(train):
    """Grid search on the training seasons only."""
    rows = []
    for k in K_GRID:
        for home_bonus in HOME_GRID:
            rated = run_elo(train, k, home_bonus)
            scored = rated[(rated["league_shortcut"] == "bl1")
                           & (rated["season_start_year"] >= 2011)]
            for width in DRAW_GRID:
                rows.append((k, home_bonus, width, brier(scored, width)))
    table = pd.DataFrame(rows, columns=["k", "home_bonus", "draw_width", "brier"])
    return table.sort_values("brier").reset_index(drop=True)


def write_elo_table(engine, rated):
    """Two rows per match (home and away) into elo_rating."""
    home = pd.DataFrame({"team_id": rated["home_team_id"], "match_id": rated["match_id"],
                         "rating_before": rated["home_before"],
                         "rating_after": rated["home_after"], "k_factor": rated["k_eff"]})
    away = pd.DataFrame({"team_id": rated["away_team_id"], "match_id": rated["match_id"],
                         "rating_before": rated["away_before"],
                         "rating_after": rated["away_after"], "k_factor": rated["k_eff"]})
    table = pd.concat([home, away], ignore_index=True).round(2)
    upsert(engine, table, "elo_rating", ["team_id", "match_id"])
    return len(table)


def main():
    engine = create_engine(os.getenv("DATABASE_URL"))
    train = load_matches(engine, TRAIN_LAST_SEASON)
    results = fit(train)
    print("Top 5 parameter sets (training seasons only):")
    print(results.head(5).to_string(index=False))
    best = results.iloc[0]
    params = {"k": int(best["k"]), "home_bonus": int(best["home_bonus"]),
              "draw_width": float(best["draw_width"]),
              "train_last_season": TRAIN_LAST_SEASON}
    PARAMS_FILE.write_text(json.dumps(params, indent=2), encoding="utf-8")
    print("Saved:", params)

    rated = run_elo(load_matches(engine), params["k"], params["home_bonus"])
    rows = write_elo_table(engine, rated)
    print("elo_rating rows written:", rows)
    print("rating min/max:", round(min(rated["home_before"].min(), rated["away_before"].min()), 1),
          round(max(rated["home_before"].max(), rated["away_before"].max()), 1))


if __name__ == "__main__":
    main()