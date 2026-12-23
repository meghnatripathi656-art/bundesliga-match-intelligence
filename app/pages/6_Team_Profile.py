import plotly.express as px
import streamlit as st

from db import query

st.set_page_config(page_title="Team Profile", layout="wide")
st.title("Team Profile")

teams = query("SELECT team_id, team_name FROM dim_team ORDER BY team_name")
names = teams["team_name"].tolist()
default = next((i for i, n in enumerate(names) if n.startswith("FC Bayern")), 0)
name = st.sidebar.selectbox("Team", names, index=default)
team_id = int(teams.loc[teams["team_name"] == name, "team_id"].iloc[0])

st.subheader(f"{name}: Elo rating over time")
elo = query("""
    SELECT m.kickoff_utc AS date, e.rating_after::float AS elo
    FROM elo_rating e JOIN fact_match m USING (match_id)
    WHERE e.team_id = :t ORDER BY m.kickoff_utc
""", {"t": team_id})
st.plotly_chart(px.line(elo, x="date", y="elo"), use_container_width=True)
st.caption("A team keeps one rating across bl1 and bl2. New teams start at the league average.")

st.subheader("Home vs away points")
split = query("""
    SELECT CASE WHEN is_home THEN 'home' ELSE 'away' END AS venue,
           COUNT(*) AS matches, SUM(points) AS points,
           ROUND(AVG(points)::numeric, 2)::float AS points_per_match
    FROM fact_team_match WHERE team_id = :t
    GROUP BY is_home ORDER BY is_home DESC
""", {"t": team_id})
st.dataframe(split, hide_index=True, use_container_width=True)

st.subheader("Last 10 results")
last10 = query("""
    SELECT f.kickoff_utc::date AS date, f.league_shortcut AS league,
           o.team_name AS opponent,
           CASE WHEN f.is_home THEN 'H' ELSE 'A' END AS venue,
           f.gf || '-' || f.ga AS score,
           CASE f.points WHEN 3 THEN 'W' WHEN 1 THEN 'D' ELSE 'L' END AS result
    FROM fact_team_match f JOIN dim_team o ON o.team_id = f.opponent_id
    WHERE f.team_id = :t
    ORDER BY f.kickoff_utc DESC, f.match_id DESC LIMIT 10
""", {"t": team_id})
st.dataframe(last10, hide_index=True, use_container_width=True)