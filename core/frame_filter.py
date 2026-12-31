"""Conservative check for frame pairs that are visually unchanged.

A whole-frame average hides small changes: a moved cup covers about 1% of the picture. This
check instead looks at the *most changed* tile, so one local difference is enough to keep the
pair. When in doubt the pair goes to the model.
"""

from __future__ import annotations

import cv2
import numpy as np

UNCHANGED_THRESHOLD = 0.03
_GRID = (32, 18)  # tiles across, tiles down
_WORK_SIZE = (320, 180)


def peak_tile_difference(frame_a: np.ndarray, frame_b: np.ndarray) -> float:
    """Largest mean colour difference in any tile, from 0 (same) to 1 (opposite)."""
    small_a = cv2.GaussianBlur(cv2.resize(frame_a, _WORK_SIZE, interpolation=cv2.INTER_AREA), (3, 3), 0)
    small_b = cv2.GaussianBlur(cv2.resize(frame_b, _WORK_SIZE, interpolation=cv2.INTER_AREA), (3, 3), 0)
    # Max over channels keeps colour-only changes that a grayscale comparison would miss.
    difference = cv2.absdiff(small_a, small_b).max(axis=2).astype(np.float32)
    tiles = cv2.resize(difference, _GRID, interpolation=cv2.INTER_AREA)
    return float(tiles.max()) / 255.0


def is_unchanged(
    frame_a: np.ndarray, frame_b: np.ndarray, threshold: float = UNCHANGED_THRESHOLD
) -> bool:
    return peak_tile_difference(frame_a, frame_b) < threshold
