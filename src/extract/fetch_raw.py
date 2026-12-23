"""Download raw match data and official tables from OpenLigaDB."""
import json
import time
from pathlib import Path

import requests

BASE_URL = "https://api.openligadb.de"
ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)
FIRST_SEASON, LAST_SEASON = 2010, 2025


def get_data(path):
    """Call one OpenLigaDB endpoint. Errors are raised so the pipeline can retry."""
    try:
        response = requests.get(f"{BASE_URL}/{path}", timeout=30)
        response.raise_for_status()
        return response.json()
    finally:
        time.sleep(1)  # be polite to a volunteer-run API


def fetch_all(seasons=None, force=False):
    """Download match files and official tables.

    seasons: list of start years (default: all seasons).
    force: download again even if the raw file already exists.
    Returns the number of files written.
    """
    written = 0
    for league in ["bl1", "bl2"]:
        for season in seasons or range(FIRST_SEASON, LAST_SEASON + 1):
            jobs = [
                (f"{league}_{season}.json", f"getmatchdata/{league}/{season}"),
                (f"table_{league}_{season}.json", f"getbltable/{league}/{season}"),
            ]
            for filename, path in jobs:
                target = RAW_DIR / filename
                if target.exists() and not force:
                    continue
                data = get_data(path)
                if data:
                    target.write_text(json.dumps(data), encoding="utf-8")
                    written += 1
                    print("saved", filename)
    return written


if __name__ == "__main__":
    print("files written:", fetch_all())