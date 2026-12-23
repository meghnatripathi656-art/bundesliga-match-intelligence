"""Tests for the Elo model, including the no-leakage proof."""
import numpy as np
import pandas as pd

from src.model.elo import expected_home, goal_multiplier, outcome_probs, run_elo

COLUMNS = ["match_id", "league_shortcut", "season_start_year", "kickoff_utc",
           "home_team_id", "away_team_id", "home_goals_ft", "away_goals_ft"]


def make_matches():
    rows = [
        (1, "bl1", 2020, "2020-09-01", 1, 2, 2, 0),
        (2, "bl1", 2020, "2020-09-08", 3, 1, 1, 1),
        (3, "bl1", 2020, "2020-09-15", 2, 3, 0, 3),
        (4, "bl1", 2020, "2020-09-22", 1, 3, 4, 1),
        (5, "bl1", 2020, "2020-09-29", 2, 1, 1, 2),
    ]
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["kickoff_utc"] = pd.to_datetime(df["kickoff_utc"], utc=True)
    return df


def test_rating_before_ignores_all_future_matches():
    """Leakage proof: dropping every later match must not change rating_before."""
    matches = make_matches()
    full = run_elo(matches, k=20, home_bonus=70)
    for i in range(len(matches)):
        partial = run_elo(matches.iloc[: i + 1], k=20, home_bonus=70)
        assert np.isclose(full.loc[i, "home_before"], partial.loc[i, "home_before"])
        assert np.isclose(full.loc[i, "away_before"], partial.loc[i, "away_before"])


def test_changing_a_future_result_does_not_change_earlier_ratings():
    """Leakage proof: rewriting the last match leaves earlier ratings identical."""
    matches = make_matches()
    changed = matches.copy()
    changed.loc[4, ["home_goals_ft", "away_goals_ft"]] = [9, 0]
    a = run_elo(matches, k=20, home_bonus=70)
    b = run_elo(changed, k=20, home_bonus=70)
    cols = ["home_before", "away_before"]
    assert np.allclose(a.loc[:4, cols].to_numpy(), b.loc[:4, cols].to_numpy())


def test_own_result_does_not_change_own_rating_before():
    """A match's own score must not leak into the rating used to predict it."""
    matches = make_matches()
    changed = matches.copy()
    changed.loc[2, ["home_goals_ft", "away_goals_ft"]] = [7, 0]
    a = run_elo(matches, k=20, home_bonus=70)
    b = run_elo(changed, k=20, home_bonus=70)
    assert np.isclose(a.loc[2, "home_before"], b.loc[2, "home_before"])
    assert np.isclose(a.loc[2, "away_before"], b.loc[2, "away_before"])


def test_new_teams_start_at_1500_and_ratings_are_zero_sum():
    rated = run_elo(make_matches(), k=20, home_bonus=70)
    assert rated.loc[0, "home_before"] == 1500.0
    assert rated.loc[0, "away_before"] == 1500.0
    home_change = rated["home_after"] - rated["home_before"]
    away_change = rated["away_after"] - rated["away_before"]
    assert np.allclose(home_change, -away_change)


def test_goal_multiplier_values():
    assert goal_multiplier(0) == 1.0
    assert goal_multiplier(1) == 1.0
    assert goal_multiplier(-2) == 1.5
    assert goal_multiplier(3) == 1.75


def test_probabilities_sum_to_one_and_follow_rating_gap():
    diffs = np.array([-300.0, 0.0, 300.0])
    p_home, p_draw, p_away = outcome_probs(diffs, 0.6)
    assert np.allclose(p_home + p_draw + p_away, 1.0)
    assert (p_draw > 0).all()
    assert p_home[0] < p_home[1] < p_home[2]
    assert np.isclose(expected_home(0.0), 0.5)