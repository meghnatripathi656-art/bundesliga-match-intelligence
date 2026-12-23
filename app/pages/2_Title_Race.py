import plotly.express as px
import streamlit as st

from db import query

st.set_page_config(page_title="Title Race", layout="wide")
st.title("Title and Relegation Race")

seasons = query("SELECT DISTINCT season_start_year FROM sim_results "
                "WHERE league_shortcut = 'bl1' ORDER BY 1 DESC")
if seasons.empty:
    st.warning("No simulations stored yet. Run: python -m src.model.simulate --season 2023")
    st.stop()

season = st.sidebar.selectbox("Season (start year)", seasons["season_start_year"].tolist())
metric = st.sidebar.radio("Probability", ["p_title", "p_top4", "p_relegation"])

data = query("""
    SELECT r.as_of_matchday AS matchday, t.team_name AS team,
           r.p_title, r.p_top4, r.p_relegation, r.expected_points
    FROM sim_results r JOIN dim_team t USING (team_id)
    WHERE r.league_shortcut = 'bl1' AND r.season_start_year = :s
    ORDER BY 1
""", {"s": int(season)})

top = data.groupby("team")[metric].max().sort_values(ascending=False).head(6).index.tolist()
chosen = st.sidebar.multiselect("Teams", sorted(data["team"].unique()), default=top)

fig = px.line(data[data["team"].isin(chosen)], x="matchday", y=metric, color="team",
              markers=True, labels={metric: "probability"})
fig.update_yaxes(range=[0, 1])
st.plotly_chart(fig, use_container_width=True)

md = st.slider("Show table after matchday", int(data["matchday"].min()),
               int(data["matchday"].max()), int(data["matchday"].max()))
latest = data[data["matchday"] == md].sort_values("expected_points", ascending=False)
st.dataframe(latest[["team", "expected_points", "p_title", "p_top4", "p_relegation"]],
             hide_index=True, use_container_width=True)
st.caption("10,000 Monte Carlo simulations per matchday. Poisson goals, means from the Elo model.")