"""Database helper for the Streamlit app. The app reads SQL only, never the API."""
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


@st.cache_resource
def get_engine():
    return create_engine(os.getenv("DATABASE_URL"))


@st.cache_data(ttl=600)
def query(sql, params=None):
    """Run a SELECT and return a DataFrame (cached for 10 minutes)."""
    with get_engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})