import streamlit as st

from db import query

st.set_page_config(page_title="Data Health", layout="wide")
st.title("Data Health")

st.subheader("Pipeline runs (etl_run_log)")
st.dataframe(query("""
    SELECT run_id, pipeline_step, status, rows_loaded, started_at,
           finished_at - started_at AS took, error_message
    FROM etl_run_log ORDER BY run_id DESC LIMIT 20
"""), hide_index=True, use_container_width=True)

st.subheader("Latest data-quality results (dq_results)")
st.dataframe(query("""
    SELECT rule_name, table_name, severity, passed, failed_rows, checked_at
    FROM dq_results
    WHERE checked_at = (SELECT MAX(checked_at) FROM dq_results WHERE rule_name = 'season_has_306_matches')
       OR check_id IN (SELECT check_id FROM dq_results ORDER BY check_id DESC LIMIT 16)
    ORDER BY passed, severity, rule_name
"""), hide_index=True, use_container_width=True)

st.subheader("Official table vs rebuilt table: exceptions (table_validation)")
exceptions = query("""
    SELECT v.league_shortcut, v.season_start_year, t.team_name,
           v.official_points, v.computed_points, v.points_diff
    FROM table_validation v JOIN dim_team t USING (team_id)
    WHERE v.points_diff <> 0 ORDER BY 1, 2, 3
""")
st.dataframe(exceptions, hide_index=True, use_container_width=True)
st.caption("All exceptions are bl2 2010/11, where the API's official table is empty (0 points for every team).")