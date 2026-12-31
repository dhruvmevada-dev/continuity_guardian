"""Runs one analysis. Knows nothing about Streamlit, SQLite or Ollama specifics."""

from __future__ import annotations

import logging
import time
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol, Sequence

import numpy as np

from ai.ollama_client import FatalInferenceError, InferenceError
from ai.schemas import ContinuityIssue
from core.frame_alignment import Alignment, FramePair, align_timestamps
from core.frame_filter import is_unchanged
from core.grouping import is_same_issue
from core.video_loader import (
    VideoReader,
    VideoValidationError,
    encode_jpeg,
    format_timestamp,
    resize_to_width,
)

logger = logging.getLogger(__name__)

EVIDENCE_WIDTH = 1280
MAX_CONSECUTIVE_FAILURES = 3

STAGES = ("Check videos", "Align takes", "Compare frames", "Finish")


@dataclass(frozen=True)
class ClipInput:
    name: str
    path: Path
    offset_sec: float = 0.0


@dataclass(frozen=True)
class AnalysisOptions:
    interval_sec: float = 2.0
    max_width: int = 720
    categories: tuple[str, ...] = ("Prop", "Wardrobe", "Posture", "Lighting")
    skip_unchanged: bool = True
    verify_nearby: bool = False


@dataclass
class Finding:
    clip_name: str
    ref_sec: float
    comp_sec: float
    last_comp_sec: float
    category: str
    severity: str
    description: str
    recommended_fix: str
    box_2d: list[int] | None = None
    occurrences: int = 1
    nearby_check: str = ""  # "", "confirmed" or "not_confirmed"
    warnings: list[str] = field(default_factory=list)


@dataclass
class Outcome:
    status: str = "completed"  # completed, partial, failed or cancelled
    error: str = ""
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(
        default_factory=lambda: {
            "pairs_total": 0,
            "pairs_compared": 0,
            "pairs_unchanged": 0,
            "pairs_failed": 0,
            "read_sec": 0.0,
            "filter_sec": 0.0,
            "inference_sec": 0.0,
            "total_sec": 0.0,
        }
    )


class Comparer(Protocol):
    def compare(
        self, reference_jpeg: bytes, comparison_jpeg: bytes, categories: Sequence[str]
    ) -> ContinuityIssue: ...


class FindingSink(Protocol):
    """Receives findings as they are made, so a later failure cannot lose them."""

    def add(self, finding: Finding, ref_frame: np.ndarray, comp_frame: np.ndarray) -> None: ...

    def update(self, finding: Finding) -> None: ...


ProgressCallback = Callable[[int, int, int, str], None]
"""stage index, pairs done, pairs total, message"""


class Analyzer:
    def __init__(
        self,
        options: AnalysisOptions,
        comparer: Comparer,
        sink: FindingSink,
        on_progress: ProgressCallback = lambda *_: None,
        is_cancelled: Callable[[], bool] = lambda: False,
    ):
        self.options = options
        self.comparer = comparer
        self.sink = sink
        self.on_progress = on_progress
        self.is_cancelled = is_cancelled
        self.outcome = Outcome()
        self._consecutive_failures = 0

    def run(self, reference: ClipInput, comparisons: Sequence[ClipInput]) -> Outcome:
        started = time.perf_counter()
        try:
            with ExitStack() as stack:
                self._run(stack, reference, comparisons)
        except (VideoValidationError, FatalInferenceError) as exc:
            self._stop(str(exc))
        self.outcome.stats["total_sec"] = time.perf_counter() - started
        return self.outcome

    def _run(self, stack: ExitStack, reference: ClipInput, comparisons: Sequence[ClipInput]) -> None:
        self.on_progress(0, 0, 0, "Checking video files")
        ref_reader = stack.enter_context(VideoReader(reference.path, reference.name, EVIDENCE_WIDTH))
        readers = []
        for clip in comparisons:
            try:
                reader = VideoReader(clip.path, clip.name, EVIDENCE_WIDTH)
            except VideoValidationError as exc:
                self._warn(str(exc))  # One bad take should not block the others.
                continue
            readers.append((clip, stack.enter_context(reader)))
        if not readers:
            raise VideoValidationError("None of the comparison takes could be read.")

        self.on_progress(1, 0, 0, "Matching takes by timestamp")
        jobs = []
        for clip, reader in readers:
            alignment = align_timestamps(
                ref_reader.metadata.duration_sec,
                reader.metadata.duration_sec,
                self.options.interval_sec,
                clip.offset_sec,
            )
            self._report_coverage(clip, alignment)
            jobs.append((clip, reader, alignment))

        stats = self.outcome.stats
        stats["pairs_total"] = total = sum(len(a.pairs) for _, _, a in jobs)
        if total == 0:
            raise VideoValidationError(
                "The takes do not overlap in time with the current offsets. Check the sync offset."
            )

        done = 0
        for clip, reader, alignment in jobs:
            clip_findings: list[Finding] = []
            for pair in alignment.pairs:
                if self.is_cancelled():
                    self.outcome.status = "cancelled"
                    return
                self.on_progress(2, done, total, f"{clip.name} at {format_timestamp(pair.comp_sec)}")
                self._process_pair(clip, ref_reader, reader, pair, clip_findings)
                done += 1
        self.on_progress(3, total, total, "Saving results")
        if stats["pairs_failed"] or len(readers) < len(comparisons):
            self.outcome.status = "partial"

    def _process_pair(
        self,
        clip: ClipInput,
        ref_reader: VideoReader,
        reader: VideoReader,
        pair: FramePair,
        clip_findings: list[Finding],
    ) -> None:
        stats = self.outcome.stats
        with _timer(stats, "read_sec"):
            ref_frame, comp_frame = ref_reader.read_at(pair.ref_sec), reader.read_at(pair.comp_sec)
        if ref_frame is None or comp_frame is None:
            stats["pairs_failed"] += 1
            source = ref_reader.name if ref_frame is None else clip.name
            self._warn(f"{source}: the frame for {format_timestamp(pair.comp_sec)} could not be read.")
            return

        with _timer(stats, "filter_sec"):
            unchanged = self.options.skip_unchanged and is_unchanged(ref_frame, comp_frame)
        if unchanged:
            stats["pairs_unchanged"] += 1
            return

        try:
            issue = self._compare(ref_frame, comp_frame)
        except FatalInferenceError:
            stats["pairs_failed"] += 1
            raise
        except InferenceError as exc:
            stats["pairs_failed"] += 1
            self._consecutive_failures += 1
            self._warn(f"{clip.name} at {format_timestamp(pair.comp_sec)} was not checked. {exc}")
            if self._consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                raise FatalInferenceError(
                    f"Stopped after {MAX_CONSECUTIVE_FAILURES} failed comparisons in a row. "
                    f"Last problem: {exc}"
                ) from exc
            return
        self._consecutive_failures = 0
        stats["pairs_compared"] += 1

        if not issue.has_error:
            return
        if issue.category not in self.options.categories and issue.category != "Other":
            logger.info("Ignored a %s finding: category not selected.", issue.category)
            return

        finding = Finding(
            clip_name=clip.name,
            ref_sec=pair.ref_sec,
            comp_sec=pair.comp_sec,
            last_comp_sec=pair.comp_sec,
            category=issue.category,
            severity=issue.severity,
            description=issue.description,
            recommended_fix=issue.recommended_fix,
            box_2d=issue.box_2d,
            warnings=issue.warnings,
        )
        # One missed sample in between should not split an issue in two.
        max_gap = self.options.interval_sec * 2
        for earlier in reversed(clip_findings):
            if is_same_issue(earlier, finding, max_gap):
                earlier.last_comp_sec = finding.comp_sec
                earlier.occurrences += 1
                if finding.severity == "Critical":
                    earlier.severity = "Critical"
                self.sink.update(earlier)
                return

        if self.options.verify_nearby:
            finding.nearby_check = self._check_nearby(ref_reader, reader, pair, issue.category)
        clip_findings.append(finding)
        self.sink.add(finding, ref_frame, comp_frame)

    def _compare(self, ref_frame: np.ndarray, comp_frame: np.ndarray) -> ContinuityIssue:
        ref_jpeg, comp_jpeg = (
            encode_jpeg(resize_to_width(f, self.options.max_width)) for f in (ref_frame, comp_frame)
        )
        with _timer(self.outcome.stats, "inference_sec"):
            return self.comparer.compare(ref_jpeg, comp_jpeg, self.options.categories)

    def _check_nearby(
        self, ref_reader: VideoReader, reader: VideoReader, pair: FramePair, category: str
    ) -> str:
        """Ask again about a moment close by. A real issue should normally still be there."""
        step = min(0.5, self.options.interval_sec / 2)
        for delta in (step, -step):
            ref_frame = ref_reader.read_at(pair.ref_sec + delta)
            comp_frame = reader.read_at(pair.comp_sec + delta)
            if ref_frame is None or comp_frame is None:
                continue
            try:
                issue = self._compare(ref_frame, comp_frame)
            except InferenceError as exc:
                # The finding is already in hand; the main loop will meet any lasting fault.
                logger.warning("Nearby check failed: %s", exc)
                return ""
            return "confirmed" if issue.has_error and issue.category == category else "not_confirmed"
        return ""

    def _report_coverage(self, clip: ClipInput, alignment: Alignment) -> None:
        if not alignment.pairs:
            self._warn(f"{clip.name}: not checked, because it does not overlap the reference in time.")
        elif alignment.unmatched_comp_sec >= 0.5:
            self._warn(
                f"{clip.name}: {alignment.unmatched_comp_sec:.1f} s has no matching reference "
                "footage and was not checked."
            )

    def _stop(self, message: str) -> None:
        self.outcome.error = message
        self.outcome.status = "partial" if self.outcome.stats["pairs_compared"] else "failed"
        logger.error("Analysis stopped: %s", message)

    def _warn(self, message: str) -> None:
        self.outcome.warnings.append(message)
        logger.warning(message)


class _timer:
    def __init__(self, stats: dict, key: str):
        self.stats, self.key = stats, key

    def __enter__(self) -> None:
        self.started = time.perf_counter()

    def __exit__(self, *_exc) -> None:
        self.stats[self.key] += time.perf_counter() - self.started
