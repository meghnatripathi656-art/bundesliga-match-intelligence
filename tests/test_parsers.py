"""Tests for the raw-JSON parsers and one SQL result checked by hand."""
import os

import pandas as pd
import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from src.load.load_data import ROOT, get_result, kickoff_utc

load_dotenv(ROOT / ".env")


def test_get_result_uses_result_type_id():
    match = {"matchResults": [
        {"resultTypeID": 1, "resultName": "Halbzeitergebnis", "pointsTeam1": 0, "pointsTeam2": 2},
        {"resultTypeID": 2, "resultName": "Endergebnis", "pointsTeam1": 2, "pointsTeam2": 3},
    ]}
    assert get_result(match, 2) == (2, 3)
    assert get_result(match, 1) == (0, 2)


def test_get_result_falls_back_to_result_name():
    """Old bl2 seasons have resultTypeID 0 for every result."""
    match = {"matchResults": [
        {"resultTypeID": 0, "resultName": "Endergebnis", "pointsTeam1": 3, "pointsTeam2": 2},
        {"resultTypeID": 0, "resultName": "Halbzeit", "pointsTeam1": 1, "pointsTeam2": 1},
    ]}
    assert get_result(match, 2) == (3, 2)
    assert get_result(match, 1) == (1, 1)


def test_get_result_handles_missing_results():
    assert get_result({"matchResults": []}, 2) == (None, None)
    assert get_result({"matchResults": None}, 1) == (None, None)
    assert get_result({}, 2) == (None, None)


def test_kickoff_utc_prefers_the_utc_field():
    match = {"matchDateTimeUTC": "2024-08-23T18:30:00Z", "matchDateTime": "2024-08-23T20:30:00"}
    assert kickoff_utc(match) == pd.Timestamp("2024-08-23 18:30", tz="UTC")


def test_kickoff_utc_converts_german_summer_time():
    """Without a UTC field, 20:30 in Germany in August is 18:30 UTC."""
    match = {"matchDateTime": "2024-08-23T20:30:00"}
    assert kickoff_utc(match) == pd.Timestamp("2024-08-23 18:30", tz="UTC")


def test_bayern_2012_points_match_hand_calculation():
    """Bayern 2012/13: 29 wins, 4 draws, 1 loss = 29*3 + 4 = 91 points in 34 matches."""
    try:
        engine = create_engine(os.getenv("DATABASE_URL"))
        with engine.connect() as conn:
            row = conn.execute(text(
                "SELECT f.points, f.played FROM v_final_table f JOIN dim_team t USING (team_id) "
                "WHERE f.league_shortcut = 'bl1' AND f.season_start_year = 2012 "
                "AND t.team_name ILIKE 'FC Bayern M%nchen'")).one()
    except Exception as error:  # noqa: BLE001
        pytest.skip(f"database not available: {error}")
    assert row.points == 29 * 3 + 4 * 1
    assert row.played == 34