import pytest

from ai.ollama_client import InferenceError, OllamaUnavailableError
from conftest import NO_ISSUE, FakeComparer, issue
from core.analyzer import AnalysisOptions, Analyzer, ClipInput


class ListSink:
    def __init__(self):
        self.findings = []

    def add(self, finding, ref_frame, comp_frame):
        self.findings.append(finding)

    def update(self, finding):
        assert finding in self.findings


def scan(clips, comparer, names=("moved",), cancelled=lambda: False, **options):
    sink = ListSink()
    analyzer = Analyzer(
        AnalysisOptions(**({"interval_sec": 1.0} | options)), comparer, sink, is_cancelled=cancelled
    )
    outcome = analyzer.run(
        ClipInput("reference.mp4", clips["reference"]),
        [ClipInput(f"{n}.mp4", clips[n]) for n in names],
    )
    return outcome, sink.findings


def test_unchanged_take_never_reaches_the_model(clips):
    comparer = FakeComparer(issue())
    outcome, findings = scan(clips, comparer, names=("same",))
    assert (outcome.status, comparer.calls, findings) == ("completed", 0, [])
    assert outcome.stats["pairs_unchanged"] == 4


def test_repeated_issue_is_grouped(clips):
    outcome, findings = scan(clips, FakeComparer(issue(), issue(severity="Critical"), issue()))
    assert outcome.stats["pairs_compared"] == 4
    assert len(findings) == 1
    assert (findings[0].occurrences, findings[0].comp_sec, findings[0].last_comp_sec) == (4, 0, 3)
    assert findings[0].severity == "Critical"


def test_different_issues_stay_separate(clips):
    _, findings = scan(
        clips,
        FakeComparer(issue(), issue("Glasses missing", "Wardrobe"), issue("Laptop lid closed"), NO_ISSUE),
    )
    assert [f.description for f in findings] == [
        "Bottle moved to the right side",
        "Glasses missing",
        "Laptop lid closed",
    ]


def test_one_failure_keeps_other_findings(clips):
    outcome, findings = scan(clips, FakeComparer(issue(), InferenceError("bad reply"), NO_ISSUE))
    assert outcome.status == "partial"
    assert (outcome.stats["pairs_failed"], len(findings)) == (1, 1)
    assert "bad reply" in outcome.warnings[0]


def test_lost_connection_stops_but_keeps_findings(clips):
    outcome, findings = scan(clips, FakeComparer(issue(), OllamaUnavailableError("gone")))
    assert (outcome.status, outcome.error, len(findings)) == ("partial", "gone", 1)


def test_repeated_failures_stop_early(clips):
    comparer = FakeComparer(InferenceError("bad reply"))
    outcome, _ = scan(clips, comparer)
    assert (outcome.status, comparer.calls) == ("failed", 3)


def test_cancel_keeps_findings(clips):
    comparer = FakeComparer(issue())
    outcome, findings = scan(clips, comparer, cancelled=lambda: comparer.calls >= 2)
    assert (outcome.status, comparer.calls, len(findings)) == ("cancelled", 2, 1)


def test_unreadable_take_does_not_block_others(clips, tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"x" * 500)
    outcome, findings = scan(clips | {"bad": bad}, FakeComparer(issue()), names=("bad", "moved"))
    assert (outcome.status, len(findings)) == ("partial", 1)
    assert "bad.mp4" in outcome.warnings[0]


def test_same_object_with_another_label_is_grouped(clips):
    box = [500, 780, 820, 840]
    replies = (issue(category="Bottle", box=box), issue("Bottle is on the right side", "Prop", box=box))
    _, findings = scan(clips, FakeComparer(*replies))
    assert [(f.category, f.occurrences) for f in findings] == [("Bottle", 4)]


def test_frames_are_published_for_the_live_view(clips):
    seen = []
    analyzer = Analyzer(
        AnalysisOptions(interval_sec=1.0), FakeComparer(NO_ISSUE), ListSink(), on_frames=lambda *f: seen.append(f)
    )
    analyzer.run(ClipInput("r.mp4", clips["reference"]), [ClipInput("m.mp4", clips["moved"])])
    assert len(seen) == 4


@pytest.mark.parametrize("second, expected", [(issue(), "confirmed"), (NO_ISSUE, "not_confirmed")])
def test_nearby_check(clips, second, expected):
    _, findings = scan(clips, FakeComparer(issue(), second, NO_ISSUE), verify_nearby=True)
    assert findings[0].nearby_check == expected
