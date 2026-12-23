"""Pipeline steps that refresh the Elo table and the latest simulation."""
import json

from src.load.load_data import upsert
from src.model.elo import PARAMS_FILE, load_matches, run_elo, write_elo_table
from src.model.simulate import fit_goal_model, load_finished, simulate

SIM_KEYS = ["league_shortcut", "season_start_year", "as_of_matchday", "team_id"]


def update_elo(engine):
    """Re-rate every match with the saved (training-fitted) parameters."""
    params = json.loads(PARAMS_FILE.read_text(encoding="utf-8"))
    rated = run_elo(load_matches(engine), params["k"], params["home_bonus"])
    return write_elo_table(engine, rated)


def simulate_latest(engine, league="bl1"):
    """Simulate the latest season after its latest finished matchday."""
    params = json.loads(PARAMS_FILE.read_text(encoding="utf-8"))
    rated = run_elo(load_finished(engine), params["k"], params["home_bonus"])
    c, mu = fit_goal_model(rated, params["train_last_season"])
    in_league = rated[rated["league_shortcut"] == league]
    season = int(in_league["season_start_year"].max())
    as_of = int(in_league[in_league["season_start_year"] == season]["matchday"].max())
    result = simulate(rated, league, season, as_of, c, mu)
    upsert(engine, result, "sim_results", SIM_KEYS)
    return len(result)