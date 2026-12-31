"""Timestamp-based pairing of reference and comparison frames.

``offset_sec`` is how much *later* an action happens in the comparison take than in the
reference take, so ``comparison_time = reference_time + offset_sec``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FramePair:
    ref_sec: float
    comp_sec: float


@dataclass(frozen=True)
class Alignment:
    pairs: tuple[FramePair, ...]
    overlap_sec: float
    unmatched_comp_sec: float
    """Comparison footage with no matching reference moment. It is never compared."""


def align_timestamps(
    ref_duration: float, comp_duration: float, interval_sec: float, offset_sec: float = 0.0
) -> Alignment:
    """Sample the period both takes cover. Never reuses a frame to fill a gap."""
    if interval_sec <= 0:
        raise ValueError("The sampling interval must be greater than zero.")

    start = max(0.0, -offset_sec)
    end = min(ref_duration, comp_duration - offset_sec)
    overlap = max(0.0, end - start)

    pairs = []
    step = 0
    # Multiply rather than accumulate, to avoid floating-point drift on long clips.
    while (ref_sec := start + step * interval_sec) < end - 1e-6:
        pairs.append(FramePair(round(ref_sec, 3), round(ref_sec + offset_sec, 3)))
        step += 1

    return Alignment(tuple(pairs), overlap, max(0.0, comp_duration - overlap))
