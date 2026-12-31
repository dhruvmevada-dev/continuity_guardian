"""Overview and recent analyses."""

import streamlit as st

from ui.components import analysis_table, local_time, page_header
from ui.state import PAGE_NEW, PAGE_REPORTS, open_analysis, repository

analyses = repository().list_analyses()

title, action = st.columns([4, 1], vertical_alignment="center")
with title:
    page_header("Dashboard", "Compare takes and catch continuity errors on your own computer.")
if action.button("New analysis", type="primary", icon=":material/add:", width="stretch"):
    st.switch_page(PAGE_NEW)

if not analyses:
    with st.container(border=True):
        st.subheader("No analyses yet", anchor=False)
        st.markdown(
            "1. Upload a **reference take**: the version the others should match.\n"
            "2. Add one or more **comparison takes** of the same scene.\n"
            "3. Review each possible continuity error side by side, then export a report."
        )
else:
    columns = st.columns(4)
    columns[0].metric("Analyses", len(analyses), border=True)
    columns[1].metric("Takes checked", sum(a.clip_count for a in analyses), border=True)
    columns[2].metric("Issues found", sum(a.issue_count for a in analyses), border=True)
    columns[3].metric("Latest scan", local_time(analyses[0].created_at).split(",")[0], border=True)

    st.subheader("Recent analyses", anchor=False)
    st.caption("Select a row to open it.")
    if selected := analysis_table(analyses[:8], key="recent"):
        open_analysis(selected.id)
    if len(analyses) > 8 and st.button("See all reports", type="tertiary"):
        st.switch_page(PAGE_REPORTS)
