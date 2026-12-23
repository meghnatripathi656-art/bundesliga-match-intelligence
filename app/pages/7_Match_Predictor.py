import json
import math
from pathlib import Path

import numpy as np
import plotly.express as px
import streamlit as st

from db import query

ROOT = Path(__file__).resolve().parents[2]
elo_params = json.loads((ROOT / "src/model/elo_params.json").read_text(encoding="utf-8"))
sim_params = json.loads((ROOT / "src/model/sim_params.json").read_text(encoding="utf-8"))
LN10_400 = math.log(10) / 400

st.set_page_config(page_title="Match Predictor", layout="wide")
st.title("Match Predictor")

ratings = query("""
    SELECT t.team_name, x.rating
    FROM (SELECT DISTINCT ON (e.team_id) e.team_id, e.rating_after::float AS rating
          FROM elo_rating e JOIN fact_match m USING (match_id)
          ORDER BY e.team_id, m.kickoff_utc DESC, m.match_id DESC) x
    JOIN dim_team t USING (team_id)
    WHERE t.team_id IN (
        SELECT home_team_id FROM fact_match WHERE league_shortcut = 'bl1'
          AND season_start_year = (SELECT MAX(season_start_year) FROM fact_match
                                   WHERE league_shortcut = 'bl1'))
    ORDER BY t.team_name
""")
goal_means = query("""
    SELECT AVG(home_goals_ft)::float AS mu_home, AVG(away_goals_ft)::float AS mu_away
    FROM fact_match WHERE league_shortcut = 'bl1' AND season_start_year <= :s
      AND is_finished AND home_goals_ft IS NOT NULL
""", {"s": int(elo_params["train_last_season"])}).iloc[0]

names = ratings["team_name"].tolist()
home = st.sidebar.selectbox("Home team", names, index=0)
away = st.sidebar.selectbox("Away team", names, index=1)
if home == away:
    st.warning("Pick two different teams.")
    st.stop()

rh = float(ratings.loc[ratings["team_name"] == home, "rating"].iloc[0])
ra = float(ratings.loc[ratings["team_name"] == away, "rating"].iloc[0])

# win / draw / loss from the Elo gap (same formula as the backtest)
x = (rh + elo_params["home_bonus"] - ra) * LN10_400
w = elo_params["draw_width"]
p_home = 1 / (1 + math.exp(-(x - w)))
p_away = 1 / (1 + math.exp(-(-x - w)))
p_draw = 1 - p_home - p_away

st.subheader(f"{home} vs {away}")
c1, c2, c3 = st.columns(3)
c1.metric(f"{home} win", f"{p_home:.1%}")
c2.metric("Draw", f"{p_draw:.1%}")
c3.metric(f"{away} win", f"{p_away:.1%}")
st.caption(f"Elo ratings: {home} {rh:.0f}, {away} {ra:.0f} (latest in the database). "
           f"Home bonus: {elo_params['home_bonus']} points.")

# scoreline probabilities from independent Poisson goals (same goal model as the simulation)
x_goals = (rh - ra) * LN10_400
lam_h = goal_means["mu_home"] * math.exp(sim_params["c"] * x_goals)
lam_a = goal_means["mu_away"] * math.exp(-sim_params["c"] * x_goals)
n = 7
pmf = lambda lam, k: math.exp(-lam) * lam ** k / math.factorial(k)
grid = np.array([[pmf(lam_h, i) * pmf(lam_a, j) for j in range(n)] for i in range(n)])

st.subheader("Scoreline probabilities")
fig = px.imshow(grid, x=list(range(n)), y=list(range(n)), text_auto=".1%",
                labels={"x": f"{away} goals", "y": f"{home} goals", "color": "probability"})
st.plotly_chart(fig, use_container_width=True)
top = sorted(((grid[i, j], f"{i}-{j}") for i in range(n) for j in range(n)), reverse=True)[:3]
st.write("Most likely scorelines: " + ", ".join(f"{s} ({p:.1%})" for p, s in top))
st.caption("The scoreline grid uses a separate Poisson goal model, so its win/draw/loss "
           "split can differ a little from the Elo percentages above. Goals above 6 per side are cut off.")