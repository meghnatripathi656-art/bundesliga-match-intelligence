"""Monte Carlo season simulation with Poisson goals driven by Elo ratings."""
import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

from src.load.load_data import ROOT, upsert
from src.model.elo import PARAMS_FILE, run_elo

load_dotenv(ROOT / ".env")
SIM_PARAMS_FILE = Path(__file__).with_name("sim_params.json")
N_SIMS = 10_000
C_GRID = np.arange(0.05, 0.61, 0.05)
LN10_400 = np.log(10) / 400.0


def load_finished(engine):
    """All finished matches with matchday, in kickoff order."""
    sql = ("SELECT match_id, league_shortcut, season_start_year, matchday, kickoff_utc, "
           "home_team_id, away_team_id, home_goals_ft, away_goals_ft "
           "FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL "
           "ORDER BY kickoff_utc, match_id")
    return pd.read_sql(sql, engine)


def fit_goal_model(rated, last_train_season):
    """Fit league goal averages and the rating-to-goals slope c on training seasons only."""
    train = rated[rated["season_start_year"] <= last_train_season]
    mu = train.groupby("league_shortcut").agg(
        mu_home=("home_goals_ft", "mean"), mu_away=("away_goals_ft", "mean"))
    x = ((train["home_before"] - train["away_before"]) * LN10_400).to_numpy()
    mu_h = train["league_shortcut"].map(mu["mu_home"]).to_numpy()
    mu_a = train["league_shortcut"].map(mu["mu_away"]).to_numpy()
    gh = train["home_goals_ft"].to_numpy()
    ga = train["away_goals_ft"].to_numpy()
    best_c, best_ll = None, -np.inf
    for c in C_GRID:
        lam_h, lam_a = mu_h * np.exp(c * x), mu_a * np.exp(-c * x)
        loglik = (gh * np.log(lam_h) - lam_h + ga * np.log(lam_a) - lam_a).sum()
        if loglik > best_ll:
            best_c, best_ll = float(c), float(loglik)
    return best_c, mu


def team_ratings(rated, played):
    """Latest rating of every team at the time of the last played match."""
    cutoff = played["kickoff_utc"].max()
    past = rated[rated["kickoff_utc"] <= cutoff]
    cols = ["kickoff_utc", "match_id", "team_id", "rating"]
    home = past[["kickoff_utc", "match_id", "home_team_id", "home_after"]].set_axis(cols, axis=1)
    away = past[["kickoff_utc", "match_id", "away_team_id", "away_after"]].set_axis(cols, axis=1)
    both = pd.concat([home, away]).sort_values(["kickoff_utc", "match_id"])
    return both.groupby("team_id")["rating"].last()


def simulate(rated, league, season, as_of, c, mu, n_sims=N_SIMS, seed=42):
    """Simulate all fixtures after `as_of` and return one row per team."""
    s = rated[(rated["league_shortcut"] == league) & (rated["season_start_year"] == season)]
    played, remaining = s[s["matchday"] <= as_of], s[s["matchday"] > as_of]
    teams = sorted(set(s["home_team_id"]) | set(s["away_team_id"]))
    idx = {t: i for i, t in enumerate(teams)}
    n_teams = len(teams)

    pts, gd, gf = np.zeros(n_teams), np.zeros(n_teams), np.zeros(n_teams)
    for r in played.itertuples():
        h, a = idx[r.home_team_id], idx[r.away_team_id]
        pts[h] += 3 if r.home_goals_ft > r.away_goals_ft else 1 if r.home_goals_ft == r.away_goals_ft else 0
        pts[a] += 3 if r.away_goals_ft > r.home_goals_ft else 1 if r.home_goals_ft == r.away_goals_ft else 0
        gd[h] += r.home_goals_ft - r.away_goals_ft
        gd[a] += r.away_goals_ft - r.home_goals_ft
        gf[h] += r.home_goals_ft
        gf[a] += r.away_goals_ft

    rng = np.random.default_rng(seed)
    n_fix = len(remaining)
    if n_fix:
        ratings = team_ratings(rated, played)
        hi = np.array([idx[t] for t in remaining["home_team_id"]])
        ai = np.array([idx[t] for t in remaining["away_team_id"]])
        x = np.array([(ratings[remaining["home_team_id"].iloc[i]]
                       - ratings[remaining["away_team_id"].iloc[i]]) * LN10_400
                      for i in range(n_fix)])
        lam_h = mu.loc[league, "mu_home"] * np.exp(c * x)
        lam_a = mu.loc[league, "mu_away"] * np.exp(-c * x)
        goals_h = rng.poisson(lam_h, size=(n_sims, n_fix))   # vectorised: no Python loop
        goals_a = rng.poisson(lam_a, size=(n_sims, n_fix))
        home_onehot = np.zeros((n_fix, n_teams))
        away_onehot = np.zeros((n_fix, n_teams))
        home_onehot[np.arange(n_fix), hi] = 1
        away_onehot[np.arange(n_fix), ai] = 1
        pts_h = 3 * (goals_h > goals_a) + (goals_h == goals_a)
        pts_a = 3 * (goals_a > goals_h) + (goals_h == goals_a)
        tot_pts = pts + pts_h @ home_onehot + pts_a @ away_onehot
        tot_gd = gd + (goals_h - goals_a) @ home_onehot + (goals_a - goals_h) @ away_onehot
        tot_gf = gf + goals_h @ home_onehot + goals_a @ away_onehot
    else:
        tot_pts = np.tile(pts, (n_sims, 1))
        tot_gd = np.tile(gd, (n_sims, 1))
        tot_gf = np.tile(gf, (n_sims, 1))

    # rank: points, goal difference, goals scored, then a random tie-break
    score = tot_pts * 1e6 + tot_gd * 1e3 + tot_gf + rng.random((n_sims, n_teams)) * 0.5
    rank = np.argsort(np.argsort(-score, axis=1), axis=1)   # 0 = champion
    return pd.DataFrame({
        "league_shortcut": league,
        "season_start_year": int(season),
        "as_of_matchday": int(as_of),
        "team_id": teams,
        "expected_points": tot_pts.mean(axis=0).round(1),
        "p_title": (rank == 0).mean(axis=0).round(4),
        "p_top4": (rank < 4).mean(axis=0).round(4),
        "p_relegation": (rank >= n_teams - 3).mean(axis=0).round(4),
        "n_sims": n_sims,
        "run_at": pd.Timestamp.now(tz="UTC"),
    })


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--league", default="bl1")
    parser.add_argument("--season", type=int, default=2025)
    parser.add_argument("--matchday", type=int, default=None,
                        help="simulate after this matchday (default: every matchday 1-33)")
    args = parser.parse_args()

    engine = create_engine(os.getenv("DATABASE_URL"))
    params = json.loads(PARAMS_FILE.read_text(encoding="utf-8"))
    rated = run_elo(load_finished(engine), params["k"], params["home_bonus"])
    c, mu = fit_goal_model(rated, params["train_last_season"])
    SIM_PARAMS_FILE.write_text(json.dumps({"c": c}, indent=2), encoding="utf-8")
    print("Goal model fitted on training seasons: c =", round(c, 2))
    print(mu.round(3).to_string())

    matchdays = [args.matchday] if args.matchday else range(1, 34)
    keys = ["league_shortcut", "season_start_year", "as_of_matchday", "team_id"]
    names = pd.read_sql("SELECT team_id, team_name FROM dim_team", engine)
    for md in matchdays:
        result = simulate(rated, args.league, args.season, md, c, mu)
        upsert(engine, result, "sim_results", keys)
        if args.matchday:
            shown = result.merge(names, on="team_id").sort_values("p_title", ascending=False)
            print(f"\nAfter matchday {md} ({args.league} {args.season}), {N_SIMS} simulations:")
            print(shown[["team_name", "expected_points", "p_title", "p_top4",
                         "p_relegation"]].to_string(index=False))
            print("sum of p_title:", round(result["p_title"].sum(), 4))
        else:
            print("matchday", md, "saved")


if __name__ == "__main__":
    main()