import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ai import ollama_client
from ai.ollama_client import (
    InferenceError,
    InferenceTimeoutError,
    ModelMissingError,
    OllamaComparer,
    OllamaUnavailableError,
    check_ollama,
    is_model_installed,
)

GOOD = json.dumps({"has_error": False})


@pytest.fixture
def server(monkeypatch):
    """A tiny HTTP server that speaks enough of the Ollama API to exercise the real client."""
    monkeypatch.setattr(ollama_client.time, "sleep", lambda _s: None)
    state = {"replies": [GOOD], "status": 200, "delay": 0, "chats": 0}

    class Handler(BaseHTTPRequestHandler):
        def send(self, payload, status=200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass  # The client gave up, as intended in the timeout test.

        def do_GET(self):
            self.send({"models": [{"model": "eyes:2b"}, {"model": "text:1b"}]})

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/api/show":
                vision = request["model"] == "eyes:2b"
                return self.send({"model_info": {}, "capabilities": ["completion"] + ["vision"] * vision})
            state["request"] = request
            index = min(state["chats"], len(state["replies"]) - 1)
            state["chats"] += 1
            threading.Event().wait(state["delay"])
            if state["status"] != 200:
                return self.send({"error": "problem"}, state["status"])
            self.send({"message": {"role": "assistant", "content": state["replies"][index]}})

        def log_message(self, *_args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    state["host"] = f"http://127.0.0.1:{httpd.server_port}"
    yield state
    httpd.shutdown()
    httpd.server_close()


def compare(server, **options):
    return OllamaComparer(server["host"], "eyes:2b", **options).compare(b"a", b"b", ["Prop"])


def test_status_lists_only_vision_models(server):
    status = check_ollama(server["host"])
    assert (status.connected, status.vision_models) == (True, ("eyes:2b",))
    assert is_model_installed("eyes:2b", status) and not is_model_installed("text:1b", status)


def test_unreachable_server():
    host = "http://127.0.0.1:9"
    assert not check_ollama(host).connected
    with pytest.raises(OllamaUnavailableError):
        OllamaComparer(host, "eyes:2b").compare(b"a", b"b", ["Prop"])


def test_qwen3_vl_answers_directly_with_x_first_boxes(server):
    server["replies"] = [
        json.dumps({"has_error": True, "description": "Bottle moved", "category": "Prop",
                    "severity": "Minor", "box_2d": [792, 553, 837, 817]})
    ]  # fmt: skip
    result = OllamaComparer(server["host"], "qwen3-vl:2b").compare(b"a", b"b", ["Prop"])
    assert result.box_2d == [553, 792, 817, 837]
    assert server["request"]["messages"][-1] == {"role": "assistant", "content": "</think>\n\n"}


def test_other_models_are_not_prefilled(server):
    compare(server)
    assert [m["role"] for m in server["request"]["messages"]] == ["user"]


def test_malformed_reply_is_retried(server):
    server["replies"] = ["oops", GOOD]
    assert compare(server, max_retries=1).has_error is False
    assert server["chats"] == 2


def test_retries_are_limited(server):
    server["replies"] = ["oops"]
    with pytest.raises(InferenceError):
        compare(server, max_retries=2)
    assert server["chats"] == 3


def test_missing_model_is_not_retried(server):
    server["status"] = 404
    with pytest.raises(ModelMissingError, match="ollama pull eyes:2b"):
        compare(server, max_retries=3)
    assert server["chats"] == 1


def test_timeout_is_not_retried(server):
    server["delay"] = 1
    with pytest.raises(InferenceTimeoutError):
        compare(server, timeout_sec=0.2, max_retries=3)
    assert server["chats"] == 1


def test_suggestions_are_cleaned(server):
    server["replies"] = ['{"items": ["blue bottle", "Blue Bottle", "glasses"]}']
    comparer = OllamaComparer(server["host"], "eyes:2b")
    assert comparer.suggest_focus(b"a") == ["Blue bottle", "Glasses"]
    server["replies"] = ["oops"]
    with pytest.raises(InferenceError):
        comparer.suggest_focus(b"a")
