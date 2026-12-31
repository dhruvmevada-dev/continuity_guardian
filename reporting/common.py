"""Wording and naming shared by the reports and the UI."""

from __future__ import annotations

import re

from core.video_loader import format_timestamp
from storage.repository import AnalysisRecord, FindingRecord

STATUS_LABELS = {
    "running": "Running",
    "completed": "Completed",
    "partial": "Incomplete",
    "failed": "Failed",
    "cancelled": "Stopped",
    "interrupted": "Interrupted",
}


def finding_time(finding: FindingRecord) -> str:
    start = format_timestamp(finding.comp_sec)
    return f"{start} – {format_timestamp(finding.last_comp_sec)}" if finding.occurrences > 1 else start


def coverage_text(stats: dict) -> str:
    text = (
        f"{stats.get('pairs_total', 0)} frame pairs sampled: {stats.get('pairs_compared', 0)} compared by "
        f"the model, {stats.get('pairs_unchanged', 0)} skipped as unchanged"
    )
    if failed := stats.get("pairs_failed", 0):
        text += f", {failed} failed"
    total = stats.get("pairs_total", 0)
    reached = sum(stats.get(k, 0) for k in ("pairs_compared", "pairs_unchanged", "pairs_failed"))
    if total > reached:
        text += f", {total - reached} not reached"
    return text + "."


def report_filename(analysis: AnalysisRecord, extension: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", analysis.name).strip("-").lower()[:50] or "analysis"
    return f"continuity-{slug}.{extension}"
