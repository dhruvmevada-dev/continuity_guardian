"""Small UI pieces used by more than one page."""

from __future__ import annotations

from datetime import datetime
from typing import Sequence

import streamlit as st

import config
from ai.ollama_client import InferenceError, OllamaStatus, is_model_installed, pull_model
from reporting.common import STATUS_LABELS, report_filename
from reporting.csv_report import build_csv
from reporting.html_report import build_html
from storage.repository import AnalysisRecord
from ui.state import ollama_status, repository

STATUS_COLORS = {
    "running": "blue",
    "completed": "green",
    "partial": "orange",
    "failed": "red",
    "cancelled": "gray",
    "interrupted": "orange",
}
SEVERITY_BADGE = {"Critical": "red", "Minor": "orange"}


def page_header(title: str, caption: str = "") -> None:
    st.title(title, anchor=False)
    if caption:
        st.caption(caption)


def local_time(value: datetime) -> str:
    return value.astimezone().strftime("%d %b %Y, %H:%M")


def format_duration(seconds: float) -> str:
    seconds = round(seconds)
    if seconds < 60:
        return f"{seconds} s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} min {seconds} s"
    return f"{minutes // 60} h {minutes % 60} min"


def format_size(size: float) -> str:
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def escape_markdown(text: str) -> str:
    """Show file names and model text literally, not as Markdown."""
    for char in r"\`*_[]<>#$:~|":
        text = text.replace(char, f"\\{char}")
    return text


def analysis_table(analyses: Sequence[AnalysisRecord], key: str) -> AnalysisRecord | None:
    """Selectable history table. Returns the selected analysis."""
    event = st.dataframe(
        [
            {
                "Analysis": a.name,
                "Date": local_time(a.created_at),
                "Status": STATUS_LABELS.get(a.status, a.status),
                "Takes": a.clip_count,
                "Issues": a.issue_count,
                "Model": a.model_name,
            }
            for a in analyses
        ],
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key=key,
        column_config={
            "Analysis": st.column_config.TextColumn(width="large"),
            "Takes": st.column_config.NumberColumn(width="small"),
            "Issues": st.column_config.NumberColumn(width="small"),
        },
    )
    rows = event.selection.rows
    return analyses[rows[0]] if rows and rows[0] < len(analyses) else None


def export_buttons(analysis: AnalysisRecord, key: str, align: str = "left") -> None:
    repo = repository()
    findings = repo.list_findings(analysis.id)
    with st.container(horizontal=True, horizontal_alignment=align):
        st.download_button(
            "CSV",
            build_csv(analysis, findings),
            report_filename(analysis, "csv"),
            "text/csv",
            icon=":material/download:",
            key=f"{key}_csv",
        )
        st.download_button(
            "HTML report",
            build_html(analysis, repo.get_clips(analysis.id), findings),
            report_filename(analysis, "html"),
            "text/html",
            icon=":material/description:",
            help="Opens in any browser. Print it to save a PDF.",
            key=f"{key}_html",
        )


def model_options(status: OllamaStatus, preferred: str) -> list[str]:
    """Installed models first, then the suggested ones that can be downloaded."""
    missing = [m for m in config.SUGGESTED_MODELS if not is_model_installed(m, status)]
    return list(dict.fromkeys([*status.vision_models, preferred, *missing]))


def model_label(model: str, status: OllamaStatus) -> str:
    return model if is_model_installed(model, status) else f"{model} (not installed)"


def model_download(model: str, host: str, status: OllamaStatus) -> None:
    """Offer to download the chosen model when it is missing."""
    if not status.connected or is_model_installed(model, status):
        return
    size = config.SUGGESTED_MODELS.get(model)
    label = f"Download {model}" + (f" (about {size})" if size else "")
    if not st.button(label, icon=":material/download:", key="download_model"):
        return
    bar = st.progress(0.0, "Starting download. Stay on this page until it finishes.")
    try:
        for fraction, message in pull_model(host, model):
            text = "Downloading" if message.startswith("pulling") else message.capitalize()
            bar.progress(min(1.0, fraction), f"{text} · {fraction:.0%}. Stay on this page until it finishes.")
    except InferenceError as exc:
        bar.empty()
        st.error(escape_markdown(str(exc)))
        return
    ollama_status.clear()
    st.rerun()
