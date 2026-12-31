"""Ollama connection, analysis defaults and local storage."""

import streamlit as st
from pydantic import ValidationError

import config
from ai.ollama_client import is_model_installed
from ui.components import format_size, model_download, model_label, model_options, page_header
from ui.state import ollama_status, repository

settings = config.load_settings()
status = ollama_status(settings.ollama_host)

page_header("Settings", "Defaults for new analyses.")

with st.container(border=True):
    st.subheader("Ollama", anchor=False)
    message, action = st.columns([4, 1], vertical_alignment="center")
    if not status.connected:
        message.markdown(f":red[:material/error:] {status.message} Start Ollama, then check again.")
    elif not is_model_installed(settings.model_name, status):
        message.markdown(
            f":orange[:material/warning:] Connected, but {settings.model_name} is not installed. "
            f"Run `ollama pull {settings.model_name}`."
        )
    else:
        message.markdown(f":green[:material/check_circle:] Connected. {settings.model_name} is ready.")
    if action.button("Check again", icon=":material/refresh:", width="stretch"):
        ollama_status.clear()
        st.rerun()

    with st.form("settings", border=False):
        left, right = st.columns(2, gap="large")
        with left:
            host = st.text_input("Server address", settings.ollama_host)
            models = model_options(status, settings.model_name)
            model = st.selectbox(
                "Default model",
                models,
                index=models.index(settings.model_name),
                format_func=lambda m: model_label(m, status),
            )
            timeout = st.number_input("Give up on a frame pair after (seconds)", 15, 900, settings.timeout_sec, 15)
            retries = st.number_input(
                "Retries after an unusable reply", 0, 5, settings.max_retries, help="Timeouts are not retried."
            )
        with right:
            interval = st.slider("Check a frame every (seconds)", 0.5, 10.0, settings.interval_sec, 0.5)
            width = st.select_slider(
                "Image width sent to the model",
                sorted({384, 512, 640, 720, 960, 1280, settings.max_width}),
                settings.max_width,
                format_func=lambda v: f"{v} px",
                help="Smaller images are faster. Larger images show small details.",
            )
            skip = st.toggle("Skip frame pairs that look the same", settings.skip_unchanged)
            nearby = st.toggle("Double-check each finding on a nearby frame", settings.verify_nearby)
        if st.form_submit_button("Save settings", type="primary"):
            try:
                updated = config.AppSettings(
                    ollama_host=host,
                    model_name=model,
                    interval_sec=interval,
                    max_width=width,
                    timeout_sec=timeout,
                    max_retries=retries,
                    skip_unchanged=skip,
                    verify_nearby=nearby,
                )
            except ValidationError as exc:
                st.error(exc.errors()[0]["msg"].removeprefix("Value error, "))
            else:
                config.save_settings(updated)
                st.toast("Settings saved")
                st.rerun()
    model_download(settings.model_name, settings.ollama_host, status)
    if not settings.is_local_host:
        st.warning("This server is not on your computer. Frames from your footage will be sent to it.")

with st.container(border=True):
    st.subheader("Local data", anchor=False)
    repo = repository()
    st.markdown(f"{format_size(repo.storage_bytes())} stored in `{repo.data_dir}`")
    st.caption(
        "Uploaded videos are deleted when a scan ends. Findings and evidence images stay until you "
        "delete the analysis in Reports. Set CONTINUITY_DATA_DIR to use another folder."
    )
