"""SQLite connection and schema."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    status         TEXT NOT NULL,
    error          TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL,
    finished_at    TEXT,
    model_name     TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    options        TEXT NOT NULL DEFAULT '{}',
    stats          TEXT NOT NULL DEFAULT '{}',
    warnings       TEXT NOT NULL DEFAULT '[]',
    owner_pid      INTEGER
);
CREATE TABLE IF NOT EXISTS clips (
    id          INTEGER PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('reference', 'comparison')),
    name        TEXT NOT NULL,
    offset_sec  REAL NOT NULL DEFAULT 0,
    metadata    TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS findings (
    id              INTEGER PRIMARY KEY,
    analysis_id     TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    clip_name       TEXT NOT NULL,
    ref_sec         REAL NOT NULL,
    comp_sec        REAL NOT NULL,
    last_comp_sec   REAL NOT NULL,
    category        TEXT NOT NULL,
    severity        TEXT NOT NULL,
    description     TEXT NOT NULL,
    recommended_fix TEXT NOT NULL,
    box_2d          TEXT,
    occurrences     INTEGER NOT NULL DEFAULT 1,
    nearby_check    TEXT NOT NULL DEFAULT '',
    warnings        TEXT NOT NULL DEFAULT '[]',
    ref_image       TEXT NOT NULL,
    comp_image      TEXT NOT NULL,
    review_status   TEXT NOT NULL DEFAULT 'Open',
    note            TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_clips_analysis ON clips(analysis_id);
CREATE INDEX IF NOT EXISTS idx_findings_analysis ON findings(analysis_id);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(_SCHEMA)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """One short-lived connection per operation, so any thread can use the database."""
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()
