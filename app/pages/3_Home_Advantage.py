import plotly.express as px
import streamlit as st

from db import query

st.set_page_config(page_title="Home Advantage Lab", layout="wide")
st.title("Home Advantage Lab")

league = st.sidebar.selectbox("League", ["bl1", "bl2"])
df = query("""
    SELECT season_start_year AS season,
           ROUND(100.0 * AVG((home_goals_ft > away_goals_ft)::int), 1) AS home_win_pct,
           ROUND(100.0 * AVG((home_goals_ft = away_goals_ft)::int), 1) AS draw_pct,
           ROUND(100.0 * AVG((home_goals_ft < away_goals_ft)::int), 1) AS away_win_pct
    FROM fact_match
    WHERE league_shortcut = :lg AND is_finished AND home_goals_ft IS NOT NULL
    GROUP BY 1 ORDER BY 1
""", {"lg": league})
df["period"] = df["season"].map(lambda s: "2020/21 (mostly empty stadiums)" if s == 2020 else "other seasons")

fig = px.bar(df, x="season", y="home_win_pct", color="period",
             color_discrete_map={"other seasons": "#4c78a8",
                                 "2020/21 (mostly empty stadiums)": "#e45756"},
             labels={"home_win_pct": "home win %"})
st.plotly_chart(fig, use_container_width=True)
st.dataframe(df.drop(columns="period"), hide_index=True, use_container_width=True)
st.caption("Attendance is missing for about 74% of matches in the source data, so fans vs "
           "no fans cannot be split reliably per match. The comparison is by season.")