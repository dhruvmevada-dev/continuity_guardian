"""CSV export."""

from __future__ import annotations

import csv
import io
from typing import Sequence

from core.video_loader import format_timestamp
from storage.repository import AnalysisRecord, FindingRecord

COLUMNS = (
    "Analysis", "Clip", "Timestamp", "Last seen", "Reference timestamp", "Category", "Severity",
    "What changed", "Recommended fix", "Samples", "Review status", "Note", "Model", "Prompt version",
)  # fmt: skip


def _safe(value: object) -> str:
    """Stop spreadsheet apps from running model- or user-written text as a formula."""
    text = str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def build_csv(analysis: AnalysisRecord, findings: Sequence[FindingRecord]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(COLUMNS)
    for f in findings:
        row = (
            analysis.name, f.clip_name, format_timestamp(f.comp_sec), format_timestamp(f.last_comp_sec),
            format_timestamp(f.ref_sec), f.category, f.severity, f.description, f.recommended_fix,
            f.occurrences, f.review_status, f.note, analysis.model_name, analysis.prompt_version,
        )  # fmt: skip
        writer.writerow([_safe(value) for value in row])
    return buffer.getvalue().encode("utf-8-sig")  # The BOM makes Excel read accents correctly.
