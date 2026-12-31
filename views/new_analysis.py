"""Upload takes, choose settings and start a scan."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

import streamlit as st

import config
from ai.ollama_client import InferenceError, OllamaComparer, is_model_installed
from ai.prompts import PROMPT_VERSION
from ai.schemas import COMMON_FOCUS, clean_labels
from core.analyzer import AnalysisOptions, ClipInput
from core.frame_alignment import align_timestamps
from core.jobs import ScanInProgressError
from core.video_loader import VideoMetadata, VideoReader, VideoValidationError, encode_jpeg, format_timestamp
from storage.repository import ClipRecord
from ui.components import (
    escape_markdown,
    format_size,
    model_download,
    model_label,
    model_options,
    page_header,
)
from ui.state import jobs, ollama_status, open_analysis, repository

LARGE_SCAN_PAIRS = 100


def write_upload(upload, path: Path) -> None:
    upload.seek(0)
    with path.open("wb") as target:
        shutil.copyfileobj(upload, target)
    upload.seek(0)


def _middle_frame(reader: VideoReader):
    """More telling than the first frame, which is often black or a slate."""
    frame = reader.read_at(reader.metadata.duration_sec / 2)
    return frame if frame is not None else reader.read_at(0)


def inspect(upload) -> tuple[VideoMetadata | None, object, str]:
    """Metadata, thumbnail and error for an upload. Decoded once per uploaded file."""
    cache = st.session_state.setdefault("inspected", {})
    if upload.file_id not in cache:
        with tempfile.TemporaryDirectory(prefix="continuity_") as folder:
            path = Path(folder) / f"clip{Path(upload.name).suffix.lower()}"
            write_upload(upload, path)
            try:
                with VideoReader(path, upload.name, max_width=640) as reader:
                    cache[upload.file_id] = (reader.metadata, _middle_frame(reader), "")
            except VideoValidationError as exc:
                cache[upload.file_id] = (None, None, str(exc))
    return cache[upload.file_id]


def show_clip(upload, with_offset: bool) -> float:
    metadata, thumbnail, error = inspect(upload)
    if error:
        st.error(escape_markdown(error), icon=":material/error:")
        return 0.0
    offset = 0.0
    with st.container(border=True):
        picture, details = st.columns([1, 2], vertical_alignment="center")
        if thumbnail is not None:
            picture.image(thumbnail, channels="BGR", width="stretch")
        with details:
            st.markdown(f"**{escape_markdown(upload.name)}**")
            st.caption(
                f"{format_timestamp(metadata.duration_sec)} · {metadata.width}×{metadata.height} · "
                f"{metadata.fps:.4g} fps · {format_size(metadata.size_bytes)}"
            )
            if with_offset:
                offset = st.number_input(
                    "Sync offset (seconds)",
                    value=0.0,
                    step=0.1,
                    format="%.1f",
                    key=f"offset_{upload.file_id}",
                    help="How much later the action starts in this take than in the reference. "
                    "Use a negative number if it starts earlier.",
                )
        if Path(upload.name).suffix.lower() in (".mp4", ".mov"):
            with st.expander("Play clip"):
                st.video(upload)
    return offset


def choose_focus(reference, model: str, model_ready: bool, settings) -> list[str]:
    """Optional list of things to look for: typed, picked, or suggested from the reference take."""
    thumbnail = inspect(reference)[1] if reference else None
    clip_id = reference.file_id if reference else "none"
    key = f"focus_{clip_id}"
    suggestions = st.session_state.setdefault("suggestions", {})

    field, action = st.columns([3, 1], vertical_alignment="bottom")
    # The button runs before the field is drawn, because a drawn field cannot be changed.
    if action.button(
        "Suggest from video",
        icon=":material/auto_awesome:",
        width="stretch",
        disabled=thumbnail is None or not model_ready or jobs().active is not None,
        help="The model looks at the reference take and lists things that could change.",
    ):
        comparer = OllamaComparer(settings.ollama_host, model, settings.timeout_sec, settings.max_retries)
        try:
            with st.spinner("Looking at the reference take. This can take a minute."):
                found = comparer.suggest_focus(encode_jpeg(thumbnail))
        except InferenceError as exc:
            st.error(escape_markdown(str(exc)))
        else:
            suggestions[clip_id] = found
            st.session_state[key] = found
            if not found:
                st.info("The model had no suggestions for this take.")
    chosen = field.multiselect(
        "Look for (optional)",
        clean_labels([*suggestions.get(clip_id, []), *COMMON_FOCUS]),
        key=key,
        accept_new_options=True,
        placeholder="Anything that changes. Type to add your own, such as red mug",
        help="Leave this empty to check for any change. Add items to report only those.",
    )
    return clean_labels(chosen)


def unique_names(names: list[str]) -> list[str]:
    """Number repeated file names so every finding points to one take."""
    result: list[str] = []
    for name in names:
        path, number, candidate = Path(name), 2, name
        while candidate in result:
            candidate = f"{path.stem} ({number}){path.suffix}"
            number += 1
        result.append(candidate)
    return result


def start_scan(name, reference, comparisons, offsets, options, model, settings) -> str:
    repo = repository()
    names = unique_names([reference.name] + [c.name for c in comparisons])
    uploads = [reference, *comparisons]
    all_offsets = [0.0, *offsets]
    analysis_id = repo.create_analysis(
        name=name,
        model_name=model,
        prompt_version=PROMPT_VERSION,
        options=asdict(options) | {"timeout_sec": settings.timeout_sec, "max_retries": settings.max_retries},
        clips=[
            ClipRecord("comparison" if i else "reference", names[i], all_offsets[i], inspect(u)[0].to_dict())
            for i, u in enumerate(uploads)
        ],
    )
    try:
        folder = repo.upload_dir(analysis_id)
        folder.mkdir(parents=True)
        clips = []
        for i, upload in enumerate(uploads):
            path = folder / f"{i}{Path(upload.name).suffix.lower()}"
            write_upload(upload, path)
            clips.append(ClipInput(names[i], path, all_offsets[i]))
        comparer = OllamaComparer(settings.ollama_host, model, settings.timeout_sec, settings.max_retries)
        jobs().start(analysis_id, clips[0], clips[1:], options, comparer)
    except (OSError, ScanInProgressError):
        repo.delete_analysis(analysis_id)
        raise
    return analysis_id


settings = config.load_settings()
status = ollama_status(settings.ollama_host)

page_header("New analysis", "Add the takes, check the settings, then start.")

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Reference take", anchor=False)
    reference = st.file_uploader(
        "The take the others should match", type=list(config.SUPPORTED_EXTENSIONS), key="reference"
    )
    if reference:
        show_clip(reference, with_offset=False)
with right:
    st.subheader("Comparison takes", anchor=False)
    comparisons = st.file_uploader(
        "One or more takes to check",
        type=list(config.SUPPORTED_EXTENSIONS),
        accept_multiple_files=True,
        key="comparisons",
    )
    offsets = [show_clip(clip, with_offset=True) for clip in comparisons]

st.subheader("Settings", anchor=False)
with st.container(border=True):
    first, second, third = st.columns(3, gap="medium")
    name = first.text_input("Analysis name", placeholder="Scene 12, kitchen", max_chars=80)
    models = model_options(status, settings.model_name)
    model = second.selectbox(
        "Vision model",
        models,
        index=models.index(settings.model_name),
        format_func=lambda m: model_label(m, status),
    )
    model_ready = is_model_installed(model, status)
    with second:
        model_download(model, settings.ollama_host, status)
    interval = third.slider(
        "Check a frame every (seconds)",
        0.5,
        10.0,
        settings.interval_sec,
        0.5,
        help="Shorter intervals catch brief errors but take longer.",
    )
    focus = choose_focus(reference, model, model_ready, settings)
    with st.expander("Advanced"):
        skip_unchanged = st.toggle(
            "Skip frame pairs that look the same",
            settings.skip_unchanged,
            help="Saves time. Turn it off to send every pair to the model.",
        )
        verify_nearby = st.toggle(
            "Double-check each finding on a nearby frame",
            settings.verify_nearby,
            help="Adds one model request per new finding and shows whether the issue was seen again.",
        )

# Pre-flight checks: say exactly what is missing instead of failing after the click.
problems = []
if not reference:
    problems.append("Add a reference take.")
if not comparisons:
    problems.append("Add at least one comparison take.")
uploads_ok = all(inspect(u)[0] for u in [reference, *comparisons] if u)
if not uploads_ok:
    problems.append("Remove or replace the files that could not be read.")
if not status.connected:
    problems.append(f"{status.message} Start Ollama, then check the connection again.")
elif not model_ready:
    problems.append(f"Download {model} or choose an installed model.")
if jobs().active:
    problems.append("Another analysis is running. Wait for it to finish or stop it in the Workspace.")

pair_count = 0
if reference and comparisons and uploads_ok:
    ref_duration = inspect(reference)[0].duration_sec
    alignments = [
        align_timestamps(ref_duration, inspect(clip)[0].duration_sec, interval, offset)
        for clip, offset in zip(comparisons, offsets)
    ]
    pair_count = sum(len(a.pairs) for a in alignments)
    for clip, alignment in zip(comparisons, alignments):
        if not alignment.pairs:
            problems.append(f"{clip.name} does not overlap the reference with this sync offset.")
    needed = sum(u.size for u in [reference, *comparisons])
    if shutil.disk_usage(repository().data_dir).free < needed * 1.2:
        problems.append("There is not enough free disk space for a temporary copy of these clips.")

button_column, info_column = st.columns([1, 4], vertical_alignment="center")
start = button_column.button(
    "Start analysis", type="primary", icon=":material/play_arrow:", disabled=bool(problems), width="stretch"
)
with info_column:
    if problems:
        st.caption("  \n".join(escape_markdown(p) for p in problems))
        if not status.connected and st.button("Check again", icon=":material/refresh:", type="tertiary"):
            ollama_status.clear()
            st.rerun()
    elif pair_count > LARGE_SCAN_PAIRS:
        st.caption(f"Up to {pair_count} frame pairs. This may take a long time: a longer interval is faster.")
    else:
        st.caption(f"Up to {pair_count} frame pair{'s' if pair_count != 1 else ''} to compare.")

if start:
    options = AnalysisOptions(interval, settings.max_width, tuple(focus), skip_unchanged, verify_nearby)
    try:
        new_id = start_scan(
            name.strip() or Path(reference.name).stem, reference, comparisons, offsets, options, model, settings
        )
    except ScanInProgressError as exc:
        st.error(str(exc))
    except OSError as exc:
        st.error(f"The clips could not be saved for scanning: {exc}")
    else:
        open_analysis(new_id)
