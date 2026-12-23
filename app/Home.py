import streamlit as st

from db import query

st.set_page_config(page_title="Bundesliga Match Intelligence", layout="wide")
st.title("Bundesliga Match Intelligence")
st.write("Elo ratings, season simulations and home advantage, "
         "built on 16 seasons of OpenLigaDB data (2010/11 to 2025/26).")

counts = query("""
    SELECT (SELECT COUNT(*) FROM fact_match) AS matches,
           (SELECT COUNT(*) FROM fact_goal) AS goals,
           (SELECT COUNT(*) FROM dim_team) AS teams,
           (SELECT COUNT(DISTINCT season_start_year) FROM fact_match) AS seasons
""").iloc[0]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Matches", f"{counts['matches']:,}")
c2.metric("Goals", f"{counts['goals']:,}")
c3.metric("Teams", int(counts["teams"]))
c4.metric("Seasons", int(counts["seasons"]))
st.caption("Use the pages in the left sidebar. All numbers come from PostgreSQL.")