"""Backtest: Elo model vs naive baseline on the test seasons (2019-2025)."""
import json
import os

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

from src.load.load_data import ROOT
from src.model.elo import PARAMS_FILE, load_matches, outcome_probs, run_elo

load_dotenv(ROOT / ".env")
TEST_FIRST = 2019
DOCS = ROOT / "docs"


def actual_outcomes(df):
    """One-hot matrix: home win, draw, away win."""
    return np.column_stack([
        df["home_goals_ft"] > df["away_goals_ft"],
        df["home_goals_ft"] == df["away_goals_ft"],
        df["home_goals_ft"] < df["away_goals_ft"]]).astype(float)


def brier_score(probs, actual):
    """Multi-class Brier score (lower is better)."""
    return float(((probs - actual) ** 2).sum(axis=1).mean())


def main():
    engine = create_engine(os.getenv("DATABASE_URL"))
    params = json.loads(PARAMS_FILE.read_text(encoding="utf-8"))
    rated = run_elo(load_matches(engine), params["k"], params["home_bonus"])
    bl1 = rated[rated["league_shortcut"] == "bl1"]
    train = bl1[bl1["season_start_year"] <= params["train_last_season"]]
    test = bl1[bl1["season_start_year"] >= TEST_FIRST].copy()

    # naive baseline: historical rates from the training seasons only
    base_rates = actual_outcomes(train).mean(axis=0)
    print("Baseline rates (home, draw, away) from training seasons:",
          np.round(base_rates, 3))

    p_home, p_draw, p_away = outcome_probs(test["diff"].to_numpy(), params["draw_width"])
    model_probs = np.column_stack([p_home, p_draw, p_away])
    base_probs = np.tile(base_rates, (len(test), 1))
    actual = actual_outcomes(test)

    print(f"\nTest matches (bl1, {TEST_FIRST}-2025): {len(test)}")
    print("Brier score  model   :", round(brier_score(model_probs, actual), 4))
    print("Brier score  baseline:", round(brier_score(base_probs, actual), 4))

    rows = []
    for season, idx in test.groupby("season_start_year").indices.items():
        rows.append((season, len(idx),
                     brier_score(model_probs[idx], actual[idx]),
                     brier_score(base_probs[idx], actual[idx])))
    per_season = pd.DataFrame(rows, columns=["season", "matches", "brier_model", "brier_baseline"])
    per_season["model_better"] = per_season["brier_model"] < per_season["brier_baseline"]
    print("\nPer season:")
    print(per_season.round(4).to_string(index=False))

    # calibration: pool the three outcome probabilities into 0.1-wide buckets
    pred, obs = model_probs.ravel(), actual.ravel()
    buckets = pd.cut(pred, bins=np.arange(0, 1.01, 0.1), include_lowest=True)
    calib = (pd.DataFrame({"bucket": buckets, "pred": pred, "obs": obs})
             .groupby("bucket", observed=True)
             .agg(n=("obs", "size"), avg_predicted=("pred", "mean"), actual_freq=("obs", "mean"))
             .reset_index())
    print("\nCalibration (all three outcomes pooled):")
    print(calib.round(3).to_string(index=False))

    # Q17: how often does the Elo favourite win?
    test["favourite_home"] = test["diff"] > 0
    home_won = test["home_goals_ft"] > test["away_goals_ft"]
    away_won = test["home_goals_ft"] < test["away_goals_ft"]
    fav_won = np.where(test["favourite_home"], home_won, away_won)
    no_draw = test["home_goals_ft"] != test["away_goals_ft"]
    print("\nElo favourite won (all matches):  ",
          round(100 * fav_won.mean(), 1), "%")
    print("Elo favourite won (draws excluded):",
          round(100 * fav_won[no_draw].mean(), 1), "%")

    DOCS.mkdir(exist_ok=True)
    per_season.to_csv(DOCS / "brier_by_season.csv", index=False)
    calib.to_csv(DOCS / "calibration.csv", index=False)
    print("\nSaved docs/brier_by_season.csv and docs/calibration.csv")


if __name__ == "__main__":
    main()