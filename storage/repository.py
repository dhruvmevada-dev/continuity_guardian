"""Reads and writes analyses, findings, review state and evidence images."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from core.analyzer import Finding, Outcome
from core.video_loader import encode_jpeg
from storage.database import Database

REVIEW_STATUSES = ("Open", "Reviewed", "Confirmed", "Dismissed")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class AnalysisRecord:
    id: str
    name: str
    status: str
    error: str
    created_at: datetime
    finished_at: datetime | None
    model_name: str
    prompt_version: str
    options: dict
    stats: dict
    warnings: list[str]
    clip_count: int
    issue_count: int
    """Findings that have not been dismissed."""


@dataclass(frozen=True)
class ClipRecord:
    role: str
    name: str
    offset_sec: float
    metadata: dict


@dataclass(frozen=True)
class FindingRecord:
    id: int
    analysis_id: str
    clip_name: str
    ref_sec: float
    comp_sec: float
    last_comp_sec: float
    category: str
    severity: str
    description: str
    recommended_fix: str
    box_2d: list[int] | None
    occurrences: int
    nearby_check: str
    warnings: list[str]
    ref_image: Path
    comp_image: Path
    review_status: str
    note: str


_ANALYSIS_QUERY = """
SELECT a.*,
       (SELECT COUNT(*) FROM clips c WHERE c.analysis_id = a.id AND c.role = 'comparison') AS clip_count,
       (SELECT COUNT(*) FROM findings f WHERE f.analysis_id = a.id AND f.review_status != 'Dismissed') AS issue_count
FROM analyses a
"""


class Repository:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.db = Database(data_dir / "continuity.db")

    # Files -------------------------------------------------------------------------------

    def upload_dir(self, analysis_id: str) -> Path:
        return self.data_dir / "uploads" / analysis_id

    def evidence_dir(self, analysis_id: str) -> Path:
        return self.data_dir / "evidence" / analysis_id

    def discard_uploads(self, analysis_id: str) -> None:
        shutil.rmtree(self.upload_dir(analysis_id), ignore_errors=True)

    def storage_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.data_dir.rglob("*") if p.is_file())

    # Analyses ----------------------------------------------------------------------------

    def create_analysis(
        self, name: str, model_name: str, prompt_version: str, options: dict, clips: list[ClipRecord]
    ) -> str:
        analysis_id = uuid.uuid4().hex[:12]
        with self.db.connect() as connection:
            connection.execute(
                "INSERT INTO analyses (id, name, status, created_at, model_name, prompt_version, options, owner_pid)"
                " VALUES (?, ?, 'running', ?, ?, ?, ?, ?)",
                (analysis_id, name, _now(), model_name, prompt_version, json.dumps(options), os.getpid()),
            )
            connection.executemany(
                "INSERT INTO clips (analysis_id, role, name, offset_sec, metadata) VALUES (?, ?, ?, ?, ?)",
                [(analysis_id, c.role, c.name, c.offset_sec, json.dumps(c.metadata)) for c in clips],
            )
        return analysis_id

    def finish_analysis(self, analysis_id: str, outcome: Outcome) -> None:
        with self.db.connect() as connection:
            connection.execute(
                "UPDATE analyses SET status = ?, error = ?, stats = ?, warnings = ?, finished_at = ? WHERE id = ?",
                (
                    outcome.status,
                    outcome.error,
                    json.dumps(outcome.stats),
                    json.dumps(outcome.warnings),
                    _now(),
                    analysis_id,
                ),
            )

    def recover_interrupted(self) -> int:
        """Close scans left running by an app process that has since stopped."""
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT id FROM analyses WHERE status = 'running' AND owner_pid IS NOT ?", (os.getpid(),)
            ).fetchall()
            connection.executemany(
                "UPDATE analyses SET status = 'interrupted', finished_at = ?,"
                " error = 'The app closed before this scan finished.' WHERE id = ?",
                [(_now(), row["id"]) for row in rows],
            )
        for row in rows:
            self.discard_uploads(row["id"])
        return len(rows)

    def list_analyses(self) -> list[AnalysisRecord]:
        with self.db.connect() as connection:
            rows = connection.execute(_ANALYSIS_QUERY + " ORDER BY a.created_at DESC, a.rowid DESC").fetchall()
        return [_to_analysis(row) for row in rows]

    def get_analysis(self, analysis_id: str) -> AnalysisRecord | None:
        with self.db.connect() as connection:
            row = connection.execute(_ANALYSIS_QUERY + " WHERE a.id = ?", (analysis_id,)).fetchone()
        return _to_analysis(row) if row else None

    def get_clips(self, analysis_id: str) -> list[ClipRecord]:
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM clips WHERE analysis_id = ? ORDER BY id", (analysis_id,)
            ).fetchall()
        return [ClipRecord(r["role"], r["name"], r["offset_sec"], json.loads(r["metadata"])) for r in rows]

    def delete_analysis(self, analysis_id: str) -> None:
        """Remove the record, its findings and its evidence images."""
        with self.db.connect() as connection:
            deleted = connection.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,)).rowcount
        if deleted:  # Only touch folders for ids that really came from this database.
            shutil.rmtree(self.evidence_dir(analysis_id), ignore_errors=True)
            self.discard_uploads(analysis_id)

    # Findings ----------------------------------------------------------------------------

    def add_finding(
        self, analysis_id: str, finding: Finding, ref_frame: np.ndarray, comp_frame: np.ndarray
    ) -> int:
        folder = self.evidence_dir(analysis_id)
        folder.mkdir(parents=True, exist_ok=True)
        stem = uuid.uuid4().hex[:10]
        ref_path, comp_path = folder / f"{stem}_reference.jpg", folder / f"{stem}_comparison.jpg"
        ref_path.write_bytes(encode_jpeg(ref_frame, quality=90))
        comp_path.write_bytes(encode_jpeg(comp_frame, quality=90))
        with self.db.connect() as connection:
            # Paths are stored relative to the data folder so it can be moved.
            return connection.execute(
                "INSERT INTO findings (analysis_id, clip_name, ref_sec, comp_sec, last_comp_sec, category,"
                " severity, description, recommended_fix, box_2d, occurrences, nearby_check, warnings,"
                " ref_image, comp_image) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    analysis_id,
                    finding.clip_name,
                    finding.ref_sec,
                    finding.comp_sec,
                    finding.last_comp_sec,
                    finding.category,
                    finding.severity,
                    finding.description,
                    finding.recommended_fix,
                    json.dumps(finding.box_2d) if finding.box_2d else None,
                    finding.occurrences,
                    finding.nearby_check,
                    json.dumps(finding.warnings),
                    ref_path.relative_to(self.data_dir).as_posix(),
                    comp_path.relative_to(self.data_dir).as_posix(),
                ),
            ).lastrowid

    def update_repeat(self, finding_id: int, finding: Finding) -> None:
        with self.db.connect() as connection:
            connection.execute(
                "UPDATE findings SET last_comp_sec = ?, occurrences = ?, severity = ? WHERE id = ?",
                (finding.last_comp_sec, finding.occurrences, finding.severity, finding_id),
            )

    def list_findings(self, analysis_id: str) -> list[FindingRecord]:
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM findings WHERE analysis_id = ? ORDER BY id", (analysis_id,)
            ).fetchall()
        findings = []
        for row in rows:
            values = dict(row)
            values["box_2d"] = json.loads(values["box_2d"]) if values["box_2d"] else None
            values["warnings"] = json.loads(values["warnings"])
            values["ref_image"] = self.data_dir / values["ref_image"]
            values["comp_image"] = self.data_dir / values["comp_image"]
            findings.append(FindingRecord(**values))
        return findings

    def set_review_status(self, finding_id: int, status: str) -> None:
        if status not in REVIEW_STATUSES:
            raise ValueError(f"Unknown review status: {status}")
        with self.db.connect() as connection:
            connection.execute("UPDATE findings SET review_status = ? WHERE id = ?", (status, finding_id))

    def set_note(self, finding_id: int, note: str) -> None:
        with self.db.connect() as connection:
            connection.execute("UPDATE findings SET note = ? WHERE id = ?", (note.strip(), finding_id))


def _to_analysis(row) -> AnalysisRecord:
    values = dict(row)
    values.pop("owner_pid")
    for key in ("options", "stats", "warnings"):
        values[key] = json.loads(values[key])
    values["created_at"] = datetime.fromisoformat(values["created_at"])
    values["finished_at"] = datetime.fromisoformat(values["finished_at"]) if values["finished_at"] else None
    return AnalysisRecord(**values)
