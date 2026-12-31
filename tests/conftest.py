import pytest

from ai.schemas import ContinuityIssue
from evaluation.scenes import write_clip


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    """Never touch the real data folder."""
    folder = tmp_path / "data"
    monkeypatch.setenv("CONTINUITY_DATA_DIR", str(folder))
    return folder


@pytest.fixture(scope="session")
def clips(tmp_path_factory):
    folder = tmp_path_factory.mktemp("clips")
    return {
        "reference": write_clip(folder / "reference.mp4", duration=4, seed=1),
        "same": write_clip(folder / "same.mp4", duration=4, seed=2),
        "moved": write_clip(folder / "moved.mp4", {"bottle_x": 520}, duration=4, seed=3),
        "avi": write_clip(folder / "clip.avi", duration=1, seed=4),
    }


class FakeComparer:
    """Plays back scripted replies. The last one repeats."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    def compare(self, reference_jpeg, comparison_jpeg, categories):
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        if isinstance(reply, Exception):
            raise reply
        return reply


def issue(description="Bottle moved to the right side", category="Prop", severity="Minor", box=None):
    return ContinuityIssue(True, category, severity, description, "Reset the bottle", box)


NO_ISSUE = ContinuityIssue(False)
