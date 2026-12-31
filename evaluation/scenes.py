"""Synthetic, labelled test clips: a person at a desk, with one controlled change per case."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

SIZE = (640, 360)


@dataclass(frozen=True)
class Case:
    name: str
    expected: str | None
    """Category that should be reported, or None when the takes match."""
    scene: dict = field(default_factory=dict)
    duration: float = 6.0
    fps: float = 24.0
    offset: float = 0.0


CASES = (
    Case("no_change", None),
    Case("moved_prop", "Prop", {"bottle_x": 520}),
    Case("missing_prop", "Prop", {"bottle_x": None}),
    Case("small_prop_added", "Prop", {"cup": True}),
    Case("wardrobe_glasses", "Wardrobe", {"glasses": False}),
    Case("wardrobe_shirt", "Wardrobe", {"shirt": (60, 60, 170)}),
    Case("posture_arm", "Posture", {"arm_up": True}),
    Case("lighting", "Lighting", {"gain": 0.6}),
    Case("camera_shift", None, {"shift": 5}),
    Case("longer_take", None, duration=9.0),
    Case("different_fps", None, fps=30.0),
    Case("time_offset", None, duration=7.5, offset=1.5),
)


def draw_scene(
    seconds: float,
    bottle_x: int | None = 110,
    cup: bool = False,
    glasses: bool = True,
    shirt: tuple[int, int, int] = (150, 95, 50),
    arm_up: bool = False,
    gain: float = 1.0,
    shift: int = 0,
) -> np.ndarray:
    """One frame. A wall clock hand turns with time, so wrongly paired frames look different."""
    img = np.full((SIZE[1], SIZE[0], 3), (165, 175, 180), np.uint8)
    cv2.rectangle(img, (30, 30), (150, 130), (215, 195, 160), -1)  # window
    cv2.rectangle(img, (30, 30), (150, 130), (90, 100, 110), 4)
    cv2.circle(img, (540, 80), 38, (240, 240, 240), -1)  # clock
    cv2.circle(img, (540, 80), 38, (50, 50, 50), 3)
    angle = seconds * np.pi / 6
    cv2.line(img, (540, 80), (int(540 + 30 * np.sin(angle)), int(80 - 30 * np.cos(angle))), (30, 30, 30), 5)
    cv2.ellipse(img, (320, 290), (85, 110), 0, 180, 360, shirt, -1, cv2.LINE_AA)  # body
    cv2.circle(img, (320, 135), 46, (150, 180, 220), -1, cv2.LINE_AA)  # head
    cv2.ellipse(img, (320, 118), (48, 34), 0, 180, 360, (35, 45, 60), -1, cv2.LINE_AA)
    cv2.ellipse(img, (320, 155), (14, 6), 0, 0, 180, (70, 70, 150), 2, cv2.LINE_AA)
    for x in (303, 337):
        cv2.circle(img, (x, 133), 4, (30, 30, 30), -1, cv2.LINE_AA)
        if glasses:
            cv2.circle(img, (x, 133), 13, (20, 20, 20), 3, cv2.LINE_AA)
    if glasses:
        cv2.line(img, (315, 133), (325, 133), (20, 20, 20), 3)
    hand = (430, 110) if arm_up else (430, 262)
    cv2.line(img, (385, 225), hand, shirt, 26, cv2.LINE_AA)
    cv2.circle(img, hand, 15, (150, 180, 220), -1, cv2.LINE_AA)
    cv2.rectangle(img, (0, 270), SIZE, (55, 85, 125), -1)  # desk
    cv2.rectangle(img, (240, 250), (370, 285), (70, 70, 75), -1)  # laptop
    if bottle_x is not None:
        cv2.rectangle(img, (bottle_x - 16, 205), (bottle_x + 16, 295), (190, 120, 30), -1)
        cv2.rectangle(img, (bottle_x - 7, 185), (bottle_x + 7, 205), (240, 240, 240), -1)
    if cup:
        cv2.rectangle(img, (455, 268), (479, 296), (50, 50, 200), -1)
    if gain != 1.0:
        img = np.clip(img * gain, 0, 255).astype(np.uint8)
    if shift:
        matrix = np.float32([[1, 0, shift], [0, 1, shift // 2]])
        img = cv2.warpAffine(img, matrix, SIZE, borderMode=cv2.BORDER_REPLICATE)
    return img


def write_clip(path: Path, scene: dict | None = None, duration=6.0, fps=24.0, offset=0.0, seed=0) -> Path:
    """Encode a clip with light sensor noise. ``offset`` delays the action by that many seconds."""
    rng = np.random.default_rng(seed)
    codec = "MJPG" if path.suffix == ".avi" else "mp4v"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*codec), fps, SIZE)
    if not writer.isOpened():
        raise RuntimeError(f"OpenCV cannot write {path.suffix} files on this computer.")
    # Integer noise and OpenCV's saturating add keep this fast; NumPy floats are far slower here.
    grain = [np.rint(rng.normal(0, 3, (SIZE[1], SIZE[0]))).astype(np.int16) for _ in range(4)]
    noise = [cv2.merge([g, g, g]) for g in grain]
    for index in range(round(duration * fps)):
        frame = draw_scene(index / fps - offset, **(scene or {}))
        writer.write(cv2.add(frame, noise[index % 4], dtype=cv2.CV_8U))
    writer.release()
    return path
