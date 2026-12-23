import streamlit as st

from db import query

st.set_page_config(page_title="Time Machine Table", layout="wide")
st.title("Time Machine Table")

league = st.sidebar.selectbox("League", ["bl1", "bl2"])
seasons = query("SELECT DISTINCT season_start_year FROM fact_match "
                "WHERE league_shortcut = :lg ORDER BY 1 DESC", {"lg": league})
season = st.sidebar.selectbox("Season (start year)", seasons["season_start_year"].tolist())
matchday = st.slider("Table as of matchday", 1, 34, 34)

table = query("""
    SELECT t.team_name AS team, COUNT(*) AS played,
           SUM((f.points = 3)::int) AS won, SUM((f.points = 1)::int) AS drawn,
           SUM((f.points = 0)::int) AS lost, SUM(f.gf) AS gf, SUM(f.ga) AS ga,
           SUM(f.gf - f.ga) AS gd, SUM(f.points) AS points
    FROM fact_team_match f JOIN dim_team t USING (team_id)
    WHERE f.league_shortcut = :lg AND f.season_start_year = :s AND f.matchday <= :md
    GROUP BY t.team_name
    ORDER BY points DESC, gd DESC, gf DESC
""", {"lg": league, "s": int(season), "md": int(matchday)})
table.insert(0, "pos", range(1, len(table) + 1))

st.subheader(f"{league.upper()} {season}/{str(int(season) + 1)[-2:]} after matchday {matchday}")
st.dataframe(table, hide_index=True, use_container_width=True)
st.caption("Rebuilt from fact_match only: 3 points for a win, 1 for a draw. "
           "Ranked by points, goal difference, goals scored. "
           "Rescheduled matches count under their official matchday.")