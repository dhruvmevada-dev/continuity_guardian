"""Streamlit entry point: page setup and navigation. Run with ``streamlit run app.py``."""

import streamlit as st

import config
from ui.theme import apply_theme

st.set_page_config(page_title=config.APP_NAME, page_icon="assets/logo.svg", layout="wide")
config.setup_logging()
apply_theme()
st.logo(str(config.ROOT_DIR / "assets" / "logo.svg"), size="large")

st.navigation(
    [
        st.Page("views/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
        st.Page("views/new_analysis.py", title="New analysis", icon=":material/add_circle:"),
        st.Page("views/workspace.py", title="Workspace", icon=":material/compare:"),
        st.Page("views/reports.py", title="Reports", icon=":material/description:"),
        st.Page("views/settings.py", title="Settings", icon=":material/settings:"),
    ],
    position="top",
).run()
