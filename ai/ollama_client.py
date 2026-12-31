"""Ollama communication: availability checks, timeouts, retries and clear errors."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Sequence

import httpx
import ollama

from ai.prompts import build_comparison_prompt
from ai.schemas import ContinuityIssue, ModelOutput, ModelResponseError, parse_model_response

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
        self._client = ollama.Client(host=host, timeout=timeout_sec)

    def compare(
        self, reference_jpeg: bytes, comparison_jpeg: bytes, categories: Sequence[str]
    ) -> ContinuityIssue:
        for attempt in range(self.max_retries + 1):
            try:
                return self._compare_once(reference_jpeg, comparison_jpeg, categories)
            except (FatalInferenceError, InferenceTimeoutError):
                raise  # Repeating the same slow request would only double the wait.
            except InferenceError as exc:
                if attempt == self.max_retries:
                    raise
                logger.warning("Retrying after attempt %d failed: %s", attempt + 1, exc)
                time.sleep(min(2**attempt, 8))
        raise AssertionError("unreachable")

    def _compare_once(self, reference: bytes, comparison: bytes, categories: Sequence[str]) -> ContinuityIssue:
        messages = [
            {
                "role": "user",
                "content": build_comparison_prompt(categories, self._x_first),
                "images": [reference, comparison],
            }
        ]
        if self._skip_thinking:
            messages.append({"role": "assistant", "content": "</think>\n\n"})
        try:
            response = self._client.chat(
                model=self.model,
                messages=messages,
                format=ModelOutput.model_json_schema(),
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

        try:
            return parse_model_response(response.message.content or "", self._x_first)
        except ModelResponseError as exc:
            raise InferenceError(str(exc)) from exc
