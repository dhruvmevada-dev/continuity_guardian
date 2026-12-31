"""Shared app objects and navigation helpers."""

from __future__ import annotations

import streamlit as st

import config
from ai.ollama_client import OllamaStatus, check_ollama
from core.jobs import JobManager
from storage.repository import AnalysisRecord, Repository

PAGE_NEW = "views/new_analysis.py"
PAGE_WORKSPACE = "views/workspace.py"
PAGE_REPORTS = "views/reports.py"
PAGE_SETTINGS = "views/settings.py"


@st.cache_resource(show_spinner=False)
def _services(data_dir: str) -> tuple[Repository, JobManager]:
    repository = Repository(config.data_dir())
    repository.recover_interrupted()
    return repository, JobManager(repository)


def repository() -> Repository:
    return _services(str(config.data_dir()))[0]


def jobs() -> JobManager:
    return _services(str(config.data_dir()))[1]


@st.cache_data(ttl=20, show_spinner=False)
def ollama_status(host: str) -> OllamaStatus:
    return check_ollama(host)


def open_analysis(analysis_id: str) -> None:
    st.session_state["analysis_id"] = analysis_id
    st.switch_page(PAGE_WORKSPACE)


def current_analysis() -> AnalysisRecord | None:
    """The analysis chosen in this session or in the URL, otherwise the most recent one."""
    repo = repository()
    for analysis_id in (st.session_state.get("analysis_id"), st.query_params.get("analysis")):
        if analysis_id and (record := repo.get_analysis(analysis_id)):
            break
    else:
        record = next(iter(repo.list_analyses()), None)
    if record:
        st.session_state["analysis_id"] = record.id
        st.query_params["analysis"] = record.id
    return record
