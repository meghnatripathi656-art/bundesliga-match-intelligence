"""One-command pipeline.

Usage:
    python -m src.pipeline --mode full
    python -m src.pipeline --mode incremental
"""
import argparse
import os
import sys
import time

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from src.extract.fetch_raw import LAST_SEASON, fetch_all
from src.load.load_data import ROOT, load_all
from src.load.load_validation import load_validation
from src.model.refresh import simulate_latest, update_elo
from src.quality.checks import run_checks

load_dotenv(ROOT / ".env")
RETRIES = 3


class DataQualityError(Exception):
    """Raised when an ERROR rule fails. Not retried: the data itself is bad."""


def count_rows(engine, table):
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()


def log_start(engine, step):
    sql = text("INSERT INTO etl_run_log (pipeline_step, status) "
               "VALUES (:step, 'RUNNING') RETURNING run_id")
    with engine.begin() as conn:
        return conn.execute(sql, {"step": step}).scalar()


def log_end(engine, run_id, status, rows_loaded=None, error=None):
    sql = text("UPDATE etl_run_log SET finished_at = now(), status = :status, "
               "rows_loaded = :rows, error_message = :error WHERE run_id = :id")
    with engine.begin() as conn:
        conn.execute(sql, {"status": status, "rows": rows_loaded,
                           "error": error, "id": run_id})


def run_step(engine, name, func):
    """Run one step with up to RETRIES attempts and write it to etl_run_log.

    func receives the run_id of this step so it can link its own results to it.
    """
    run_id = log_start(engine, name)
    last_error = None
    for attempt in range(1, RETRIES + 1):
        try:
            rows = func(run_id)
            log_end(engine, run_id, "SUCCESS", rows_loaded=rows)
            print(f"[OK] {name} (rows: {rows})")
            return rows
        except DataQualityError as error:
            log_end(engine, run_id, "FAILED", error=str(error))
            raise RuntimeError(f"Step '{name}' failed: {error}")
        except Exception as error:  # noqa: BLE001 - we log every failure
            last_error = f"{type(error).__name__}: {error}"
            print(f"[retry {attempt}/{RETRIES}] {name} failed: {last_error}")
            time.sleep(2 * attempt)
    log_end(engine, run_id, "FAILED", error=last_error)
    raise RuntimeError(f"Step '{name}' failed after {RETRIES} attempts: {last_error}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["full", "incremental"], default="full")
    args = parser.parse_args()

    engine = create_engine(os.getenv("DATABASE_URL"))

    def step_extract(run_id):
        if args.mode == "incremental":
            # re-fetch only the latest season; finished history is skipped
            return fetch_all(seasons=[LAST_SEASON], force=True)
        return fetch_all()  # full: download only files that are missing

    def step_load(run_id):
        load_all()
        return count_rows(engine, "fact_match")

    def step_validate(run_id):
        load_validation()
        return count_rows(engine, "table_validation")

    def step_quality(run_id):
        failed_errors = run_checks(engine, run_id)
        if failed_errors:
            raise DataQualityError(f"{failed_errors} ERROR rule(s) failed")
        return count_rows(engine, "dq_results")

    def step_elo(run_id):
        return update_elo(engine)

    def step_simulate(run_id):
        return simulate_latest(engine)

    # The mart tables (Elo, simulation) are only refreshed if every ERROR rule passed.
    # The quality rules run once more at the end to check the fresh mart tables.
    steps = [("extract", step_extract), ("load", step_load),
             ("validate_table", step_validate), ("quality_checks", step_quality),
             ("update_elo", step_elo), ("simulate_latest", step_simulate),
             ("quality_checks_marts", step_quality)]
    try:
        for name, func in steps:
            run_step(engine, name, func)
    except RuntimeError as error:
        print("PIPELINE STOPPED:", error)
        sys.exit(1)
    print("PIPELINE FINISHED")


if __name__ == "__main__":
    main()