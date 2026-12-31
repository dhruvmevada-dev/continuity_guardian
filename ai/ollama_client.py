"""Ollama communication: availability checks, timeouts, retries and clear errors."""

from __future__ import annotations

import io
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Iterator, Sequence

import httpx
import ollama
from PIL import Image

from ai.prompts import SUGGESTION_PROMPT, build_comparison_prompt
from ai.schemas import (
    ContinuityIssue,
    ModelResponseError,
    clean_labels,
    parse_model_response,
    response_schema,
)

logger = logging.getLogger(__name__)

_HEALTH_TIMEOUT_SEC = 4
# A complete answer needs about 100-200 tokens. The cap ends runaway replies early.
_MAX_OUTPUT_TOKENS = 600


class InferenceError(RuntimeError):
    """One comparison failed. Others may still succeed."""


class InferenceTimeoutError(InferenceError):
    pass


class FatalInferenceError(InferenceError):
    """No further comparison can succeed until the user fixes something."""


class OllamaUnavailableError(FatalInferenceError):
    pass


class ModelMissingError(FatalInferenceError):
    pass


@dataclass(frozen=True)
class OllamaStatus:
    connected: bool
    vision_models: tuple[str, ...] = field(default=())
    message: str = ""


def _canonical(model: str) -> str:
    return model if ":" in model else f"{model}:latest"


def check_ollama(host: str) -> OllamaStatus:
    """List installed models that accept images. Never raises for connection problems."""
    try:
        client = ollama.Client(host=host, timeout=_HEALTH_TIMEOUT_SEC)
        names = [m.model for m in client.list().models if m.model]
    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as exc:
        logger.info("Ollama is not reachable at %s: %s", host, exc)
        return OllamaStatus(False, message=f"Ollama is not responding at {host}.")

    vision = []
    for name in names:
        try:
            capabilities = client.show(name).capabilities
        except (ConnectionError, httpx.HTTPError, ollama.ResponseError):
            capabilities = None
        # Old Ollama versions do not report capabilities. Offer the model rather than hide it.
        if capabilities is None or "vision" in capabilities:
            vision.append(name)
    message = "" if vision else "Ollama is running, but no vision model is installed."
    return OllamaStatus(True, tuple(sorted(vision)), message)


def is_model_installed(model: str, status: OllamaStatus) -> bool:
    return _canonical(model) in {_canonical(m) for m in status.vision_models}


def pull_model(host: str, model: str) -> Iterator[tuple[float, str]]:
    """Download a model through Ollama, yielding (fraction of the current file, status)."""
    try:
        # No overall timeout: a large download can take a long time on a slow connection.
        for update in ollama.Client(host=host, timeout=None).pull(model, stream=True):
            yield (update.completed or 0) / (update.total or 1), update.status or ""
    except (ConnectionError, httpx.HTTPError) as exc:
        raise OllamaUnavailableError(f"Lost the connection to Ollama at {host}.") from exc
    except ollama.ResponseError as exc:
        raise InferenceError(f"{model} could not be downloaded: {exc.error}") from exc


class OllamaComparer:
    """Compares two JPEG frames with a local vision model."""

    def __init__(self, host: str, model: str, timeout_sec: int = 180, max_retries: int = 1):
        self.host = host
        self.model = model
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        family = model.rsplit("/", 1)[-1].lower()
        # Qwen models return x-first boxes even when asked for y-first ones.
        self._x_first = family.startswith("qwen")
        # qwen3-vl can "think" until its context is full and never answer, even with think=False.
        # Starting its reply just after the thinking section makes it answer directly.
        self._skip_thinking = family.startswith("qwen3-vl")
        # Qwen2.5-VL answers in image pixels instead of a 0-1000 scale.
        self._pixel_boxes = family.startswith("qwen2.5")
        self._client = ollama.Client(host=host, timeout=timeout_sec)

    def compare(
        self, reference_jpeg: bytes, comparison_jpeg: bytes, focus: Sequence[str] = ()
    ) -> ContinuityIssue:
        for attempt in range(self.max_retries + 1):
            try:
                return self._compare_once(reference_jpeg, comparison_jpeg, focus)
            except (FatalInferenceError, InferenceTimeoutError):
                raise  # Repeating the same slow request would only double the wait.
            except InferenceError as exc:
                if attempt == self.max_retries:
                    raise
                logger.warning("Retrying after attempt %d failed: %s", attempt + 1, exc)
                time.sleep(min(2**attempt, 8))
        raise AssertionError("unreachable")

    def suggest_focus(self, frame_jpeg: bytes) -> list[str]:
        """Name things in this frame that are worth watching between takes."""
        schema = {
            "type": "object",
            "properties": {"items": {"type": "array", "items": {"type": "string"}, "maxItems": 8}},
            "required": ["items"],
        }
        try:
            items = json.loads(self._chat(SUGGESTION_PROMPT, [frame_jpeg], schema))["items"]
        except (ValueError, KeyError, TypeError) as exc:
            raise InferenceError("The model did not return a usable list. Try again.") from exc
        return clean_labels(items if isinstance(items, list) else [])[:8]

    def _compare_once(self, reference: bytes, comparison: bytes, focus: Sequence[str]) -> ContinuityIssue:
        prompt = build_comparison_prompt(focus, self._x_first, self._pixel_boxes)
        reply = self._chat(prompt, [reference, comparison], response_schema(focus))
        pixel_size = None
        if self._pixel_boxes:
            with Image.open(io.BytesIO(comparison)) as image:
                pixel_size = image.size
        try:
            return parse_model_response(reply, focus, self._x_first, pixel_size)
        except ModelResponseError as exc:
            logger.warning("Unusable reply (%d characters), ending: %r", len(reply), reply[-200:])
            raise InferenceError(str(exc)) from exc

    def _chat(self, prompt: str, images: list[bytes], schema: dict) -> str:
        messages = [{"role": "user", "content": prompt, "images": images}]
        if self._skip_thinking:
            messages.append({"role": "assistant", "content": "</think>\n\n"})
        try:
            response = self._client.chat(
                model=self.model,
                messages=messages,
                format=schema,
                options={"temperature": 0.1, "num_predict": _MAX_OUTPUT_TOKENS},
            )
        except httpx.TimeoutException as exc:
            raise InferenceTimeoutError(
                f"{self.model} did not answer within {self.timeout_sec} seconds. Use a smaller "
                "model or image size, or raise the timeout in Settings."
            ) from exc
        except (ConnectionError, httpx.TransportError) as exc:
            raise OllamaUnavailableError(
                f"Lost the connection to Ollama at {self.host}. Start Ollama, then try again."
            ) from exc
        except ollama.ResponseError as exc:
            if exc.status_code == 404:
                raise ModelMissingError(
                    f"{self.model} is not installed. Run: ollama pull {self.model}"
                ) from exc
            raise InferenceError(f"Ollama returned an error: {exc.error}") from exc
        return response.message.content or ""
