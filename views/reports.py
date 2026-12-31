"""History of analyses: search, reopen, export and delete."""

import streamlit as st

from reporting.common import STATUS_LABELS, coverage_text
from ui.components import analysis_table, escape_markdown, export_buttons, page_header
from ui.state import open_analysis, repository


@st.dialog("Delete this analysis?")
def confirm_delete(analysis_id: str, name: str) -> None:
    st.write(f"{escape_markdown(name)}, its findings, notes and evidence images will be permanently deleted.")
    if st.button("Delete", type="primary", icon=":material/delete:"):
        repository().delete_analysis(analysis_id)
        st.rerun()


page_header("Reports", "Reopen, export or delete past analyses.")
analyses = repository().list_analyses()

if not analyses:
    st.info("Completed analyses will be listed here.")
else:
    search_column, status_column = st.columns([3, 1])
    query = search_column.text_input("Search", placeholder="Search by name", icon=":material/search:")
    present = {a.status for a in analyses}
    status = status_column.selectbox(
        "Status",
        [s for s in STATUS_LABELS if s in present],
        index=None,
        placeholder="All",
        format_func=STATUS_LABELS.get,
    )
    matches = [
        a
        for a in analyses
        if query.strip().lower() in a.name.lower() and (status is None or a.status == status)
    ]
    if not matches:
        st.info("No analyses match.")
    else:
        # The key changes with the rows so a selection cannot point at a different analysis.
        selected = analysis_table(matches, key=f"history_{hash(tuple(a.id for a in matches))}")
        if selected is None:
            st.caption("Select a row to open, export or delete it.")
        else:
            with st.container(border=True):
                st.markdown(f"**{escape_markdown(selected.name)}**")
                if selected.stats:
                    st.caption(coverage_text(selected.stats))
                running = selected.status == "running"
                with st.container(horizontal=True):
                    if st.button("Open", type="primary", icon=":material/open_in_new:"):
                        open_analysis(selected.id)
                    if not running:
                        export_buttons(selected, key="reports")
                    if st.button("Delete", icon=":material/delete:", disabled=running):
                        confirm_delete(selected.id, selected.name)
