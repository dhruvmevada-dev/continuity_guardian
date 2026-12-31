"""The few styles that Streamlit's theme settings cannot express."""

import streamlit as st

_CSS = """
<style>
.block-container {max-width: 1360px; padding-top: 5rem; padding-bottom: 4rem;}
[data-testid="stMetric"] {background: #121923; border-radius: 10px;}
[data-testid="stImage"] img {border-radius: 6px;}
/* Finding list: full-width, left-aligned rows instead of centred buttons. */
.st-key-finding_list button {justify-content: flex-start; text-align: left; padding: .6rem .8rem;}
.st-key-finding_list button > div {justify-content: flex-start; width: 100%;}
.st-key-finding_list button[kind="secondary"] {background: transparent; border-color: transparent;}
.st-key-finding_list button[kind="secondary"]:hover {background: #18212C;}
.st-key-finding_list button[kind="primary"] {background: #18212C; border-color: #5B8DEF; color: #E8EDF3;}
.st-key-finding_list p {overflow: hidden; text-overflow: ellipsis;}
</style>
"""


def apply_theme() -> None:
    st.html(_CSS)
