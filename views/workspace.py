"""Scan progress, then finding review with side-by-side evidence."""

from __future__ import annotations

import streamlit as st
from PIL import Image

from ai.schemas import SEVERITIES
from core.annotator import annotate
from core.video_loader import format_timestamp
from reporting.common import STATUS_LABELS, coverage_text, finding_time
from storage.repository import REVIEW_STATUSES, AnalysisRecord, FindingRecord
from ui.components import (
    SEVERITY_BADGE,
    STATUS_COLORS,
    escape_markdown,
    export_buttons,
    format_duration,
    local_time,
    page_header,
)
from ui.scan_view import found_html, frames_html, progress_html, stages_html, stats_html
from ui.state import PAGE_NEW, current_analysis, jobs, repository

REVIEW_ICONS = {
    "Open": ":material/radio_button_unchecked:",
    "Reviewed": ":material/visibility:",
    "Confirmed": ":material/check_circle:",
    "Dismissed": ":material/cancel:",
}


@st.fragment(run_every=1.0)
def show_progress(analysis_id: str) -> None:
    job = jobs().get(analysis_id)
    if job is None:
        st.rerun()  # The scan has ended: redraw the whole page with its results.
    findings = repository().list_findings(analysis_id)
    remaining = job.remaining_sec
    if remaining is None:
        time_left = "Estimating"
    elif remaining < 5:
        time_left = "Almost done"
    else:
        time_left = f"About {format_duration(max(5, round(remaining / 5) * 5))}"

    with st.container(border=True):
        st.html(stages_html(job.stage))
        st.html(frames_html(job.preview, job.message))
        st.html(progress_html(job.done, job.total))
        info, action = st.columns([4, 1], vertical_alignment="center")
        info.html(
            stats_html(
                [
                    ("Frame pairs checked", f"{job.done} of {job.total}" if job.total else "–"),
                    ("Issues so far", str(len(findings))),
                    ("Elapsed", format_duration(job.elapsed_sec)),
                    ("Time left", time_left),
                ]
            )
        )
        if job.cancel_event.is_set():
            action.caption("Stopping after this pair")
        elif action.button("Stop scan", icon=":material/stop_circle:", width="stretch"):
            jobs().cancel(analysis_id)
            st.rerun(scope="fragment")
    if findings:
        with st.container(border=True):
            st.markdown("**Latest findings**")
            st.html(found_html(findings))
    st.caption("You can leave this page. The scan keeps running while the app is open.")


def show_problems(analysis: AnalysisRecord) -> None:
    if analysis.error:
        show = st.error if analysis.status == "failed" else st.warning
        show(escape_markdown(analysis.error), icon=":material/error:")
    if analysis.warnings:
        count = len(analysis.warnings)
        with st.expander(f"{count} scan notice{'s' if count != 1 else ''}", icon=":material/warning:"):
            for warning in analysis.warnings:
                st.markdown(f"- {escape_markdown(warning)}")


def filter_findings(findings: list[FindingRecord], analysis_id: str) -> list[FindingRecord]:
    columns = st.columns([2, 1, 1, 1, 1])
    search = columns[0].text_input(
        "Search", placeholder="Search findings", key=f"search_{analysis_id}", icon=":material/search:"
    )
    clips = list(dict.fromkeys(f.clip_name for f in findings))
    fields = (
        ("Severity", "severity", [s for s in SEVERITIES if any(f.severity == s for f in findings)]),
        ("Category", "category", sorted({f.category for f in findings})),
        ("Take", "clip_name", clips),
        ("Review", "review_status", list(REVIEW_STATUSES)),
    )
    result = findings
    for column, (label, attribute, choices) in zip(columns[1:], fields):
        chosen = column.selectbox(
            label, choices, index=None, placeholder="All", key=f"{attribute}_{analysis_id}"
        )
        if chosen:
            result = [f for f in result if getattr(f, attribute) == chosen]
    if query := search.strip().lower():
        result = [
            f
            for f in result
            if query in " ".join((f.description, f.recommended_fix, f.clip_name, f.category, f.note)).lower()
        ]
    return result


def select(finding_id: int) -> None:
    st.session_state["finding_id"] = finding_id


def set_status(finding_id: int, status: str) -> None:
    repository().set_review_status(finding_id, status)


def save_note(finding_id: int) -> None:
    repository().set_note(finding_id, st.session_state[f"note_{finding_id}"])
    st.toast("Note saved")


def show_list(findings: list[FindingRecord], selected: FindingRecord) -> None:
    with st.container(key="finding_list", height=620 if len(findings) > 6 else "content", border=True, gap="xsmall"):
        for f in findings:
            summary = f.description if len(f.description) <= 60 else f.description[:59].rstrip() + "…"
            st.button(
                f"**{format_timestamp(f.comp_sec)}** · :{SEVERITY_BADGE[f.severity]}[{f.severity}] · "
                f"{escape_markdown(f.category)}  \n{escape_markdown(summary)}",
                key=f"finding_{f.id}",
                icon=REVIEW_ICONS[f.review_status],
                type="primary" if f.id == selected.id else "secondary",
                width="stretch",
                on_click=select,
                args=(f.id,),
            )


def show_evidence(finding: FindingRecord, findings: list[FindingRecord], reference_name: str) -> None:
    position = [f.id for f in findings].index(finding.id)
    heading, previous, following = st.columns([8, 1, 1], vertical_alignment="center")
    with heading.container(horizontal=True, vertical_alignment="center"):
        st.badge(finding.severity, color=SEVERITY_BADGE[finding.severity])
        st.markdown(
            f"**{escape_markdown(finding.category)}** · {escape_markdown(finding.clip_name)} · {escape_markdown(finding_time(finding))}"
        )
    previous.button(
        "",
        icon=":material/chevron_left:",
        help="Previous finding",
        key="previous",
        disabled=position == 0,
        on_click=select,
        args=(findings[max(0, position - 1)].id,),
        width="stretch",
    )
    following.button(
        "",
        icon=":material/chevron_right:",
        help="Next finding",
        key="next",
        disabled=position == len(findings) - 1,
        on_click=select,
        args=(findings[min(len(findings) - 1, position + 1)].id,),
        width="stretch",
    )

    highlight = finding.box_2d is not None and st.session_state.get("highlight", True)
    left, right = st.columns(2)
    frames = (
        (left, finding.ref_image, f"Reference · {reference_name} · {format_timestamp(finding.ref_sec)}", None),
        (
            right,
            finding.comp_image,
            f"Comparison · {finding.clip_name} · {format_timestamp(finding.comp_sec)}",
            finding.box_2d if highlight else None,
        ),
    )
    for column, path, caption, box in frames:
        try:
            with Image.open(path) as image:
                column.image(annotate(image, box, finding.severity), width="stretch")
        except OSError:
            column.warning("This evidence image is missing.")
        column.caption(escape_markdown(caption))
    if finding.box_2d:
        st.toggle("Highlight the change", value=True, key="highlight")

    st.markdown(escape_markdown(finding.description))
    if finding.recommended_fix:
        st.markdown(f"**Recommended fix:** {escape_markdown(finding.recommended_fix)}")
    notes = []
    if finding.occurrences > 1:
        notes.append(f"Seen in {finding.occurrences} samples; the first is shown.")
    if finding.nearby_check == "confirmed":
        notes.append("Also seen on a nearby frame.")
    elif finding.nearby_check == "not_confirmed":
        notes.append("Not seen again on a nearby frame, so check this one carefully.")
    notes += finding.warnings
    if notes:
        st.caption(escape_markdown(" ".join(notes)))

    with st.container(horizontal=True):
        for status, label in (("Confirmed", "Confirm issue"), ("Dismissed", "Dismiss"), ("Reviewed", "Mark reviewed")):
            active = finding.review_status == status
            st.button(
                label,
                key=f"review_{status}",
                icon=REVIEW_ICONS[status],
                type="primary" if active else "secondary",
                help="Click again to reopen" if active else None,
                on_click=set_status,
                args=(finding.id, "Open" if active else status),
            )
    st.text_area(
        "Note",
        value=finding.note,
        key=f"note_{finding.id}",
        placeholder="Add a note for the edit or the next setup",
        height=80,
        on_change=save_note,
        args=(finding.id,),
    )


def show_results(analysis: AnalysisRecord) -> None:
    findings = repository().list_findings(analysis.id)
    show_problems(analysis)
    if not findings:
        if analysis.status == "completed":
            st.success(
                "No continuity issues were found in the frames that were checked.",
                icon=":material/check_circle:",
            )
        elif analysis.status != "failed":
            st.info("No issues were found before the scan ended, but not every frame was checked.")
        return

    visible = filter_findings(findings, analysis.id)
    if not visible:
        st.info("No findings match these filters.")
        return
    selected = next((f for f in visible if f.id == st.session_state.get("finding_id")), visible[0])
    clips = repository().get_clips(analysis.id)
    reference_name = next((c.name for c in clips if c.role == "reference"), "")
    list_column, evidence_column = st.columns([1, 2.6], gap="medium")
    with list_column:
        st.caption(f"{len(visible)} of {len(findings)} findings")
        show_list(visible, selected)
    with evidence_column:
        show_evidence(selected, visible, reference_name)


def main() -> None:
    analysis = current_analysis()
    if analysis is None:
        page_header("Workspace", "Findings appear here after the first analysis.")
        if st.button("New analysis", type="primary", icon=":material/add:"):
            st.switch_page(PAGE_NEW)
        return

    title, actions = st.columns([3, 1.2], vertical_alignment="center")
    with title:
        st.title(escape_markdown(analysis.name), anchor=False)
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(STATUS_LABELS[analysis.status], color=STATUS_COLORS[analysis.status])
            st.caption(f"{local_time(analysis.created_at)} · {analysis.model_name}")
    if analysis.status == "running":
        if jobs().get(analysis.id):
            show_progress(analysis.id)
        elif (latest := repository().get_analysis(analysis.id)) and latest.status != "running":
            st.rerun()  # It finished between the two reads above.
        else:
            st.error("This scan stopped without saving its result. Run it again, and see the log for details.")
        return
    with actions:
        export_buttons(analysis, key="workspace", align="right")
    if analysis.stats:
        st.caption(
            f"{coverage_text(analysis.stats)} Took {format_duration(analysis.stats.get('total_sec', 0))}."
        )
    show_results(analysis)


main()
