"""Video validation, metadata, and on-demand frame access."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from config import SUPPORTED_EXTENSIONS


class VideoValidationError(ValueError):
    """The file cannot be used. The message is written for the end user."""


@dataclass(frozen=True)
class VideoMetadata:
    name: str
    duration_sec: float
    fps: float
    frame_count: int
    width: int
    height: int
    size_bytes: int

    def to_dict(self) -> dict:
        return asdict(self)


def format_timestamp(seconds: float) -> str:
    """``MM:SS.t`` (or ``H:MM:SS.t``). Tenths matter: sampling can be sub-second."""
    tenths = int(round(max(0.0, seconds) * 10))
    minutes, tenths = divmod(tenths, 600)
    hours, minutes = divmod(minutes, 60)
    prefix = f"{hours}:" if hours else ""
    return f"{prefix}{minutes:02d}:{tenths // 10:02d}.{tenths % 10}"


def resize_to_width(frame: np.ndarray, max_width: int) -> np.ndarray:
    height, width = frame.shape[:2]
    if width <= max_width:
        return frame
    scale = max_width / width
    return cv2.resize(
        frame, (max_width, max(1, round(height * scale))), interpolation=cv2.INTER_AREA
    )


class VideoReader:
    """Reads single frames by timestamp, so long clips never sit fully in memory."""

    def __init__(self, path: str | Path, name: str | None = None, max_width: int | None = None):
        self.path = Path(path)
        self.name = name or self.path.name
        self.max_width = max_width
        self._cap: cv2.VideoCapture | None = None
        try:
            self.metadata = self._open()
        except Exception:
            self.close()
            raise

    def _open(self) -> VideoMetadata:
        extension = Path(self.name).suffix.lower().lstrip(".")
        if extension not in SUPPORTED_EXTENSIONS:
            raise VideoValidationError(
                f"{self.name}: unsupported file type. Use {', '.join(SUPPORTED_EXTENSIONS)}."
            )
        if not self.path.is_file() or self.path.stat().st_size == 0:
            raise VideoValidationError(f"{self.name}: the file is empty or missing.")

        self._cap = cv2.VideoCapture(str(self.path))
        if not self._cap.isOpened():
            raise VideoValidationError(
                f"{self.name}: this file could not be opened. It may be corrupt or use an "
                "unsupported codec. Try exporting it again as H.264 MP4."
            )
        fps = float(self._cap.get(cv2.CAP_PROP_FPS))
        frame_count = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not math.isfinite(fps) or fps <= 0 or frame_count <= 0:
            raise VideoValidationError(
                f"{self.name}: the frame rate or length is missing, so frames cannot be matched "
                "by time. Try exporting it again as H.264 MP4."
            )
        ok, frame = self._cap.read()
        if not ok or frame is None:
            raise VideoValidationError(f"{self.name}: no frames could be decoded from this file.")

        height, width = frame.shape[:2]
        return VideoMetadata(
            name=self.name,
            duration_sec=frame_count / fps,
            fps=fps,
            frame_count=frame_count,
            width=width,
            height=height,
            size_bytes=self.path.stat().st_size,
        )

    def read_at(self, seconds: float) -> np.ndarray | None:
        """Return the BGR frame nearest ``seconds``, or None if it cannot be decoded."""
        if self._cap is None or seconds < 0 or seconds > self.metadata.duration_sec:
            return None
        index = min(round(seconds * self.metadata.fps), self.metadata.frame_count - 1)
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return None
        return resize_to_width(frame, self.max_width) if self.max_width else frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def __enter__(self) -> "VideoReader":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


def encode_jpeg(frame: np.ndarray, quality: int = 85) -> bytes:
    ok, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("Could not encode the frame as JPEG.")
    return buffer.tobytes()
