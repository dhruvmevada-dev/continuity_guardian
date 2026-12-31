"""Runs one analysis at a time on a background thread.

The scan is independent of the browser session, so changing page, filtering results or
refreshing the tab does not stop it or lose what it has found.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from core.analyzer import AnalysisOptions, Analyzer, ClipInput, Comparer, Finding
from core.video_loader import encode_jpeg, resize_to_width
from storage.repository import Repository

logger = logging.getLogger(__name__)

PREVIEW_WIDTH = 560


class ScanInProgressError(RuntimeError):
    pass


@dataclass
class Job:
    analysis_id: str
    stage: int = 0
    done: int = 0
    total: int = 0
    message: str = "Starting"
    started: float = field(default_factory=time.monotonic)
    compare_started: float | None = None
    last_done: float | None = None
    preview: tuple[bytes, bytes] | None = None
    """Small JPEGs of the reference and comparison frames being compared now."""
    cancel_event: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None

    @property
    def elapsed_sec(self) -> float:
        return time.monotonic() - self.started

    @property
    def remaining_sec(self) -> float | None:
        """Rough time left from the average so far, or None before the first pair is done."""
        if not self.done or self.compare_started is None or self.last_done is None:
            return None
        average = (self.last_done - self.compare_started) / self.done
        return max(0.0, average * (self.total - self.done) - (time.monotonic() - self.last_done))


class _RepositorySink:
    def __init__(self, repository: Repository, analysis_id: str):
        self.repository = repository
        self.analysis_id = analysis_id
        self._ids: dict[int, int] = {}

    def add(self, finding: Finding, ref_frame: np.ndarray, comp_frame: np.ndarray) -> None:
        self._ids[id(finding)] = self.repository.add_finding(
            self.analysis_id, finding, ref_frame, comp_frame
        )

    def update(self, finding: Finding) -> None:
        self.repository.update_repeat(self._ids[id(finding)], finding)


class JobManager:
    def __init__(self, repository: Repository):
        self.repository = repository
        self._lock = threading.Lock()
        self._job: Job | None = None

    @property
    def active(self) -> Job | None:
        job = self._job
        return job if job and job.thread and job.thread.is_alive() else None

    def get(self, analysis_id: str) -> Job | None:
        job = self.active
        return job if job and job.analysis_id == analysis_id else None

    def start(
        self,
        analysis_id: str,
        reference: ClipInput,
        comparisons: list[ClipInput],
        options: AnalysisOptions,
        comparer: Comparer,
    ) -> Job:
        with self._lock:
            if self.active:
                raise ScanInProgressError("Another analysis is still running.")
            job = Job(analysis_id)
            job.thread = threading.Thread(
                target=self._run,
                args=(job, reference, comparisons, options, comparer),
                name=f"analysis-{analysis_id}",
                daemon=True,
            )
            self._job = job
            job.thread.start()
            return job

    def cancel(self, analysis_id: str) -> None:
        if job := self.get(analysis_id):
            job.cancel_event.set()

    def _run(self, job: Job, reference, comparisons, options, comparer) -> None:
        def on_progress(stage: int, done: int, total: int, message: str) -> None:
            now = time.monotonic()
            if stage == 2 and job.compare_started is None:
                job.compare_started = now
            if done > job.done:
                job.last_done = now
            job.stage, job.done, job.total, job.message = stage, done, total, message

        def on_frames(ref_frame: np.ndarray, comp_frame: np.ndarray) -> None:
            job.preview = tuple(
                encode_jpeg(resize_to_width(frame, PREVIEW_WIDTH), quality=80)
                for frame in (ref_frame, comp_frame)
            )

        analyzer = Analyzer(
            options,
            comparer,
            _RepositorySink(self.repository, job.analysis_id),
            on_progress,
            job.cancel_event.is_set,
            on_frames,
        )
        try:
            outcome = analyzer.run(reference, comparisons)
        except Exception:
            logger.exception("Analysis %s crashed", job.analysis_id)
            outcome = analyzer.outcome
            outcome.status = "failed"
            outcome.error = "The scan stopped because of an unexpected error. Details are in the log file."
        finally:
            self.repository.discard_uploads(job.analysis_id)
        self.repository.finish_analysis(job.analysis_id, outcome)
        logger.info("Analysis %s: %s %s", job.analysis_id, outcome.status, outcome.stats)
