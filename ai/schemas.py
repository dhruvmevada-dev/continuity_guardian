"""The model's response contract, and safe conversion of what it actually returns."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable, Sequence

from pydantic import BaseModel, Field


class Severity(str, Enum):
    CRITICAL = "Critical"
    MINOR = "Minor"


OTHER = "Other"
COMMON_FOCUS = ("Props", "Wardrobe", "Hair and makeup", "Posture", "Lighting", "Background")
MAX_LABEL_LENGTH = 30

# Labels that say nothing about what changed.
_EMPTY_LABELS = {
    "", "none", "null", "n/a", "other", "error", "issue", "change", "difference", "continuity",
    "continuity error", "continuity issue", "continuity mistake",
}  # fmt: skip
SEVERITIES = [s.value for s in Severity]


class ModelResponseError(ValueError):
    """The model replied, but the reply cannot be used."""


class _SeverityOut(str, Enum):
    CRITICAL = "Critical"
    MINOR = "Minor"
    NONE = "None"


class ModelOutput(BaseModel):
    """JSON schema sent to Ollama.

    Field order is deliberate. Models generate fields in order, so describing the difference
    first makes the later has_error verdict depend on what was observed. The length limits stop a
    small model from rambling until its reply is cut off and unusable.
    """

    description: str = Field(max_length=300, description="What differs between Image 1 and Image 2, in one or two sentences.")
    has_error: bool = Field(description="True if the difference is a visible continuity error.")
    category: str = Field(
        max_length=MAX_LABEL_LENGTH,
        description="What kind of thing changed, in one to three words, such as Prop, Hair or Car door."
    )
    severity: _SeverityOut
    recommended_fix: str = Field(
        max_length=200, description="One practical action for the script supervisor or editor."
    )
    box_2d: list[int] | None = Field(
        min_length=4,
        max_length=4,
        description="Box around the change in Image 2 on a 0-1000 scale, or null."
    )


def response_schema(focus: Sequence[str] = ()) -> dict:
    """JSON schema for a reply. With a focus, the category must be one of those labels."""
    schema = ModelOutput.model_json_schema()
    if focus:
        schema["properties"]["category"] = {"type": "string", "enum": [*focus, OTHER, "None"]}
    return schema


def clean_label(value: Any) -> str:
    """Tidy a free-text label. Returns an empty string when it carries no meaning."""
    text = re.sub(r"[\s_]+", " ", str(value or "")).strip(" .,:;\"'")
    if text.lower() in _EMPTY_LABELS:
        return ""
    if len(text) > MAX_LABEL_LENGTH:
        text = text[:MAX_LABEL_LENGTH].rsplit(" ", 1)[0]
    return text[:1].upper() + text[1:]


def clean_labels(values: Iterable[Any]) -> list[str]:
    """Clean labels, dropping blanks and repeats that differ only in case."""
    labels: dict[str, str] = {}
    for value in values:
        if label := clean_label(value):
            labels.setdefault(label.lower(), label)
    return list(labels.values())


@dataclass
class ContinuityIssue:
    has_error: bool
    category: str = ""
    severity: str = ""
    description: str = ""
    recommended_fix: str = ""
    box_2d: list[int] | None = None
    warnings: list[str] = field(default_factory=list)


def _match(value: Any, options: Sequence[str]) -> str | None:
    text = str(value or "").strip().lower()
    return next((option for option in options if option.lower() == text), None)


def normalize_box(
    value: Any, x_first: bool = False, pixel_size: tuple[int, int] | None = None
) -> tuple[list[int] | None, str | None]:
    """Return a valid ``[ymin, xmin, ymax, xmax]`` box, or None with the reason it was dropped or adjusted.

    ``pixel_size`` is the image (width, height) when the model answers in pixels.
    """
    if value in (None, []):
        return None, None
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None, "The highlighted region was dropped: it did not have four coordinates."
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
        return None, "The highlighted region was dropped: its coordinates were not numbers."
    if x_first:
        value = [value[1], value[0], value[3], value[2]]
    if pixel_size:
        width, height = pixel_size
        value = [value[0] * 1000 / height, value[1] * 1000 / width, value[2] * 1000 / height, value[3] * 1000 / width]
    box = [min(1000, max(0, round(v))) for v in value]
    ymin, xmin, ymax, xmax = box
    if ymax <= ymin or xmax <= xmin:
        return None, "The highlighted region was dropped: its coordinates did not form a box."
    if any(v < 0 or v > 1000 for v in value):
        return box, "The highlighted region was trimmed to fit inside the frame."
    return box, None


def parse_model_response(
    raw: str,
    focus: Sequence[str] = (),
    x_first: bool = False,
    pixel_size: tuple[int, int] | None = None,
) -> ContinuityIssue:
    """Parse a reply, normalising small deviations and recording each one as a warning."""
    text = re.sub(r"^\s*```(?:json)?|```\s*$", "", raw or "").strip()
    if not text:
        raise ModelResponseError("The model returned an empty response.")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ModelResponseError("The model did not return valid JSON.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("has_error"), bool):
        raise ModelResponseError("The model response did not say whether there was an issue.")
    if not data["has_error"]:
        return ContinuityIssue(has_error=False)

    description = str(data.get("description") or "").strip()
    if not description:
        raise ModelResponseError("The model reported an issue without describing it.")

    warnings = []
    if focus:
        category = _match(data.get("category"), [*focus, OTHER])
        if category == OTHER and OTHER not in focus:
            return ContinuityIssue(has_error=False)  # A real change, but not one the user asked for.
    else:
        category = clean_label(data.get("category"))
    if not category:
        category = OTHER
        warnings.append("The model did not say what kind of change this is.")
    severity = _match(data.get("severity"), SEVERITIES)
    if severity is None:
        severity = Severity.MINOR.value
        warnings.append(f"Unrecognised severity {data.get('severity')!r} was recorded as Minor.")
    box, box_warning = normalize_box(data.get("box_2d"), x_first, pixel_size)
    if box_warning:
        warnings.append(box_warning)

    return ContinuityIssue(
        has_error=True,
        category=category,
        severity=severity,
        description=description,
        recommended_fix=str(data.get("recommended_fix") or "").strip(),
        box_2d=box,
        warnings=warnings,
    )
