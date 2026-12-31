"""Runs the real pages headlessly, without a browser or Ollama."""

from dataclasses import replace
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import config
from ai.ollama_client import OllamaStatus
from conftest import FakeComparer, issue
from core.analyzer import AnalysisOptions, ClipInput
from core.jobs import JobManager
from storage.repository import ClipRecord, Repository

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def fake_ollama(monkeypatch):
    status = OllamaStatus(True, ("qwen3-vl:2b",))
    monkeypatch.setattr("ui.state.check_ollama", lambda _host: status)


def page(name):
    app = AppTest.from_file(str(ROOT / name), default_timeout=20).run()
    assert not app.exception
    return app


@pytest.fixture
def analysis(clips, isolated_data):
    repo = Repository(isolated_data)
    analysis_id = repo.create_analysis(
        "Kitchen", "qwen3-vl:2b", "2.0", {}, [ClipRecord("reference", "ref.mp4", 0, {}), ClipRecord("comparison", "b.mp4", 0, {})]
    )
    comparer = FakeComparer(issue(), issue("Glasses missing", "Wardrobe", "Critical"))
    JobManager(repo).start(
        analysis_id,
        ClipInput("ref.mp4", clips["reference"]),
        [ClipInput("b.mp4", clips["moved"])],
        AnalysisOptions(interval_sec=1.0),
        comparer,
    ).thread.join(20)
    return repo, analysis_id


@pytest.mark.parametrize(
    "name", ["app.py", "views/new_analysis.py", "views/workspace.py", "views/reports.py", "views/settings.py"]
)
def test_pages_open_without_data(name):
    page(name)


@pytest.mark.parametrize("name", ["app.py", "views/reports.py"])
def test_pages_open_with_data(name, analysis):
    page(name)


def test_start_is_blocked_until_ready():
    app = page("views/new_analysis.py")
    start = next(b for b in app.button if b.label == "Start analysis")
    assert start.disabled


def test_filter_and_review_without_rescanning(analysis):
    repo, analysis_id = analysis
    app = page("views/workspace.py")
    findings = repo.list_findings(analysis_id)
    assert len(findings) == 2

    app.selectbox(key=f"severity_{analysis_id}").select("Critical").run()
    rows = [b for b in app.button if (b.key or "").startswith("finding_")]
    assert len(rows) == 1 and "Glasses missing" in rows[0].label

    app.button(key="review_Dismissed").click().run()
    app.text_area(key=f"note_{findings[1].id}").input("Intentional").run()
    assert not app.exception
    saved = repo.list_findings(analysis_id)[1]
    assert (saved.review_status, saved.note) == ("Dismissed", "Intentional")

    app.button(key="review_Dismissed").click().run()
    assert repo.list_findings(analysis_id)[1].review_status == "Open"


def test_settings_are_saved_and_validated():
    app = page("views/settings.py")
    save = next(b for b in app.button if b.label == "Save settings")
    app.text_input[0].input("localhost")
    save.click().run()
    assert app.error and config.load_settings().ollama_host != "localhost"
    app.text_input[0].input("http://127.0.0.1:11434")
    next(b for b in app.button if b.label == "Save settings").click().run()
    assert config.load_settings().ollama_host == "http://127.0.0.1:11434"


def test_all_suggested_models_are_offered():
    app = page("views/new_analysis.py")
    options = next(b for b in app.selectbox if b.label == "Vision model").options
    assert options[0] == "qwen3-vl:2b"
    assert {o.removesuffix(" (not installed)") for o in options} == set(config.SUGGESTED_MODELS)


def test_nothing_has_to_be_chosen_to_look_for():
    app = page("views/new_analysis.py")
    assert app.multiselect[0].value == []
    assert not any("look for" in c.value.lower() for c in app.caption)


def test_live_view_escapes_model_text(analysis):
    from ui.scan_view import found_html, frames_html

    repo, analysis_id = analysis
    findings = [replace(f, description="<b>x</b>") for f in repo.list_findings(analysis_id)]
    assert "<b>x</b>" not in found_html(findings)
    assert "cg-beam" in frames_html((b"a", b"b"), "take & one") and "take &amp; one" in frames_html((b"a", b"b"), "take & one")
