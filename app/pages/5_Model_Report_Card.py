import plotly.graph_objects as go
import plotly.express as px
import streamlit as st

from db import query

st.set_page_config(page_title="Model Report Card", layout="wide")
st.title("Model Report Card")
st.write("Elo model vs a naive baseline on the test seasons 2019/20 to 2025/26 (bl1). "
         "Parameters were fitted on 2010/11 to 2018/19 only.")

brier = query("SELECT * FROM model_brier_by_season ORDER BY season")
calib = query("SELECT * FROM model_calibration ORDER BY avg_predicted")

model_score = brier["brier_model"].mean()
base_score = brier["brier_baseline"].mean()
c1, c2, c3 = st.columns(3)
c1.metric("Brier score, Elo model", f"{model_score:.4f}")
c2.metric("Brier score, baseline", f"{base_score:.4f}")
c3.metric("Improvement", f"{100 * (base_score - model_score) / base_score:.1f}%")
st.caption("Multi-class Brier score: lower is better. All test seasons have 306 matches, "
           "so the plain average over seasons equals the overall score.")

st.subheader("Brier score per test season")
long = brier.melt(id_vars="season", value_vars=["brier_model", "brier_baseline"],
                  var_name="model", value_name="brier")
st.plotly_chart(px.bar(long, x="season", y="brier", color="model", barmode="group"),
                use_container_width=True)

st.subheader("Calibration (all three outcomes pooled)")
fig = go.Figure()
fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="perfect calibration",
                         line=dict(dash="dash")))
fig.add_trace(go.Scatter(x=calib["avg_predicted"], y=calib["actual_freq"],
                         mode="lines+markers", name="Elo model",
                         text=calib["n"].map(lambda n: f"{n} predictions")))
fig.update_layout(xaxis_title="average predicted probability",
                  yaxis_title="actual frequency")
st.plotly_chart(fig, use_container_width=True)
st.dataframe(calib, hide_index=True, use_container_width=True)

st.subheader("Where the model works and where it does not")
st.markdown("""
- It beats the naive baseline in every one of the 7 test seasons.
- It is overconfident at high probabilities: when it says 80-90%, the real frequency was about 77%.
- The last bucket (0.9-1.0) has only 6 predictions, so it says nothing.
- One home bonus for all seasons: 2024/25 was the weakest season for the model.
""")