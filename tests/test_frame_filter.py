import cv2
import numpy as np
import pytest

from core.frame_filter import is_unchanged
from evaluation.scenes import draw_scene


def test_noise_alone_is_unchanged():
    rng = np.random.default_rng(0)
    base = draw_scene(0)
    noisy = np.clip(base + rng.normal(0, 4, base.shape), 0, 255).astype(np.uint8)
    assert is_unchanged(base, noisy)


@pytest.mark.parametrize(
    "change",
    [{"cup": True}, {"glasses": False}, {"bottle_x": None}, {"bottle_x": 520}, {"arm_up": True}, {"gain": 0.8}],
)
def test_real_changes_are_never_skipped(change):
    assert not is_unchanged(draw_scene(0), draw_scene(0, **change))


def test_different_sizes_are_compared():
    base = draw_scene(0)
    assert is_unchanged(base, cv2.resize(base, (320, 180), interpolation=cv2.INTER_AREA))
