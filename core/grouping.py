"""Decides when two findings are the same issue seen again at a later timestamp."""

from __future__ import annotations

import re
from typing import Sequence

_STOP_WORDS = frozenset(
    "a an and are as at been between but by comparison from has have image in into is it its now of "
    "on or reference take that the there this to two was were while with".split()
)


def box_overlap(a: Sequence[int] | None, b: Sequence[int] | None) -> float:
    """Intersection over union of two ``[ymin, xmin, ymax, xmax]`` boxes."""
    if not a or not b:
        return 0.0
    height = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    width = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    shared = height * width
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared
    return shared / union if union > 0 else 0.0


def text_similarity(a: str, b: str) -> float:
    words_a, words_b = (set(re.findall(r"\w+", t.lower())) - _STOP_WORDS for t in (a, b))
    return len(words_a & words_b) / len(words_a | words_b) if words_a and words_b else 0.0


def is_similar(a, b) -> bool:
    """Whether two reports describe the same change, using category, place and wording."""
    overlap = box_overlap(a.box_2d, b.box_2d)
    similarity = text_similarity(a.description, b.description)
    if a.category.lower() == b.category.lower():
        return overlap >= 0.3 or similarity >= 0.6
    # Labels are free text, so one object may be "Bottle" once and "Prop" later. Ask for more proof.
    return overlap >= 0.5 and similarity >= 0.3


def is_same_issue(earlier, later, max_gap_sec: float) -> bool:
    """Both arguments are ``core.analyzer.Finding`` objects from one clip, in time order."""
    if later.comp_sec - earlier.last_comp_sec > max_gap_sec + 1e-6:
        return False
    return is_similar(earlier, later)
