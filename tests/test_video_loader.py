import shutil

import numpy as np
import pytest

from core.video_loader import VideoReader, VideoValidationError, format_timestamp


def test_metadata(clips):
    with VideoReader(clips["reference"]) as reader:
        meta = reader.metadata
    assert (meta.width, meta.height, meta.fps) == (640, 360, 24)
    assert meta.duration_sec == pytest.approx(4, abs=0.1)


def test_other_container(clips):
    with VideoReader(clips["avi"]) as reader:
        assert reader.metadata.duration_sec == pytest.approx(1, abs=0.1)


def test_reads_resized_frame_up_to_the_end(clips):
    with VideoReader(clips["reference"], max_width=320) as reader:
        assert reader.read_at(0).shape == (180, 320, 3)
        assert reader.read_at(reader.metadata.duration_sec) is not None
        assert reader.read_at(99) is None
        assert reader.read_at(-1) is None


def test_seek_returns_a_different_moment(clips):
    with VideoReader(clips["reference"]) as reader:
        clock = np.s_[40:120, 500:580]
        first, later = (reader.read_at(t)[clock].astype(int) for t in (0, 3))
    assert np.abs(first - later).max() > 100


@pytest.mark.parametrize("name, content", [("empty.mp4", b""), ("corrupt.mp4", b"not a video" * 100)])
def test_bad_files_name_the_clip(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(VideoValidationError, match=name):
        VideoReader(path)


def test_unsupported_extension(clips, tmp_path):
    path = shutil.copy(clips["reference"], tmp_path / "clip.txt")
    with pytest.raises(VideoValidationError, match="unsupported"):
        VideoReader(path)


@pytest.mark.parametrize(
    "seconds, text", [(0, "00:00.0"), (1.5, "00:01.5"), (59.96, "01:00.0"), (3725.2, "1:02:05.2")]
)
def test_format_timestamp(seconds, text):
    assert format_timestamp(seconds) == text
