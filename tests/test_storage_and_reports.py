import csv
import io
import threading

import pytest

from conftest import FakeComparer, issue
from core.analyzer import AnalysisOptions, ClipInput
from core.jobs import JobManager, ScanInProgressError
from reporting.csv_report import build_csv
from reporting.html_report import build_html
from storage.repository import ClipRecord, Repository


def create(repo, name="Scene 1"):
    return repo.create_analysis(
        name,
        "eyes:2b",
        "2.0",
        {"interval_sec": 1.0, "categories": ["Prop"]},
        [ClipRecord("reference", "ref.mp4", 0, {}), ClipRecord("comparison", "take <2>.mp4", 1.5, {})],
    )


def run(repo, clips, comparer):
    analysis_id = create(repo)
    uploads = repo.upload_dir(analysis_id)
    uploads.mkdir(parents=True)
    job = JobManager(repo).start(
        analysis_id,
        ClipInput("ref.mp4", clips["reference"]),
        [ClipInput("take <2>.mp4", clips["moved"])],
        AnalysisOptions(interval_sec=1.0),
        comparer,
    )
    job.thread.join(20)
    assert not uploads.exists()
    return analysis_id


def test_scan_survives_restart_with_review_state(clips, isolated_data):
    repo = Repository(isolated_data)
    analysis_id = run(repo, clips, FakeComparer(issue(box=[100, 100, 500, 500])))
    finding = repo.list_findings(analysis_id)[0]
    repo.set_review_status(finding.id, "Confirmed")
    repo.set_note(finding.id, " check the insert ")

    reopened = Repository(isolated_data)
    record, finding = reopened.get_analysis(analysis_id), reopened.list_findings(analysis_id)[0]
    assert (record.status, record.clip_count, record.issue_count) == ("completed", 1, 1)
    assert (finding.review_status, finding.note, finding.occurrences) == ("Confirmed", "check the insert", 4)
    assert finding.ref_image.exists() and finding.comp_image.exists()
    reopened.set_review_status(finding.id, "Dismissed")
    assert reopened.get_analysis(analysis_id).issue_count == 0


def test_crash_is_recorded_and_findings_kept(clips, isolated_data):
    repo = Repository(isolated_data)
    analysis_id = run(repo, clips, FakeComparer(issue(), RuntimeError("bug")))
    assert repo.get_analysis(analysis_id).status == "failed"
    assert len(repo.list_findings(analysis_id)) == 1


def test_only_one_scan_at_a_time(clips, isolated_data):
    repo, release = Repository(isolated_data), threading.Event()

    class Blocking(FakeComparer):
        def compare(self, *args):
            release.wait(10)
            return super().compare(*args)

    manager = JobManager(repo)
    args = (
        ClipInput("ref.mp4", clips["reference"]),
        [ClipInput("moved.mp4", clips["moved"])],
        AnalysisOptions(),
        Blocking(issue()),
    )
    job = manager.start(create(repo), *args)
    with pytest.raises(ScanInProgressError):
        manager.start(create(repo), *args)
    release.set()
    job.thread.join(20)
    assert manager.active is None


def test_interrupted_scans_are_closed(isolated_data):
    repo = Repository(isolated_data)
    old, own = create(repo), create(repo)
    with repo.db.connect() as connection:
        connection.execute("UPDATE analyses SET owner_pid = -1 WHERE id = ?", (old,))
    repo.upload_dir(old).mkdir(parents=True)
    assert repo.recover_interrupted() == 1
    assert repo.get_analysis(old).status == "interrupted"
    assert repo.get_analysis(own).status == "running"
    assert not repo.upload_dir(old).exists()


def test_delete_removes_only_that_analysis(clips, isolated_data):
    repo = Repository(isolated_data)
    first, second = (run(repo, clips, FakeComparer(issue())) for _ in range(2))
    repo.delete_analysis(first)
    assert repo.get_analysis(first) is None and not repo.evidence_dir(first).exists()
    assert repo.list_findings(second)[0].ref_image.exists()


def test_deleting_an_unknown_id_touches_nothing(isolated_data):
    repo = Repository(isolated_data)
    keep = repo.evidence_dir("keep")
    keep.mkdir(parents=True)
    repo.delete_analysis("")
    assert keep.exists()


def test_reports(clips, isolated_data):
    repo = Repository(isolated_data)
    analysis_id = run(repo, clips, FakeComparer(issue('=HYPERLINK("x")<script>alert(1)</script>')))
    record, findings = repo.get_analysis(analysis_id), repo.list_findings(analysis_id)

    rows = list(csv.DictReader(io.StringIO(build_csv(record, findings).decode("utf-8-sig"))))
    assert rows[0]["What changed"].startswith("'=")
    assert (rows[0]["Timestamp"], rows[0]["Last seen"]) == ("00:00.0", "00:03.0")

    page = build_html(record, repo.get_clips(analysis_id), findings).decode()
    assert "<script>" not in page and "take &lt;2&gt;.mp4 (offset +1.5 s)" in page
    assert page.count("data:image/jpeg;base64,") == 2

    repo.set_review_status(findings[0].id, "Dismissed")
    page = build_html(record, repo.get_clips(analysis_id), repo.list_findings(analysis_id)).decode()
    assert "1 dismissed, not shown" in page and "data:image" not in page
