"""Store the backtest tables in PostgreSQL so the Streamlit app can read them with SQL."""
import os

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

from src.load.load_data import ROOT

load_dotenv(ROOT / ".env")
engine = create_engine(os.getenv("DATABASE_URL"))
docs = ROOT / "docs"

for csv_name, table in [("brier_by_season.csv", "model_brier_by_season"),
                        ("calibration.csv", "model_calibration")]:
    df = pd.read_csv(docs / csv_name)
    df.to_sql(table, engine, if_exists="replace", index=False)
    print(table, len(df), "rows")