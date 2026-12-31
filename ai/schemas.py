"""The model's response contract, and safe conversion of what it actually returns."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Category(str, Enum):
    PROP = "Prop"
    WARDROBE = "Wardrobe"
    POSTURE = "Posture"
    LIGHTING = "Lighting"
    OTHER = "Other"


class Severity(str, Enum):
    CRITICAL = "Critical"
    MINOR = "Minor"


CATEGORIES = [c.value for c in Category]
SELECTABLE_CATEGORIES = [c.value for c in Category if c is not Category.OTHER]
SEVERITIES = [s.value for s in Severity]


class ModelResponseError(ValueError):
    """The model replied, but the reply cannot be used."""


class _CategoryOut(str, Enum):
    PROP = "Prop"
    WARDROBE = "Wardrobe"
    POSTURE = "Posture"
    LIGHTING = "Lighting"
    NONE = "None"


class _SeverityOut(str, Enum):
    CRITICAL = "Critical"
    MINOR = "Minor"
    NONE = "None"


class ModelOutput(BaseModel):
    """JSON schema sent to Ollama.

    Field order is deliberate. Models generate fields in order, so describing the difference
    first makes the later has_error verdict depend on what was observed.
    """

    description: str = Field(description="What differs between Image 1 and Image 2, in one or two sentences.")
    has_error: bool = Field(description="True if the difference is a visible continuity error.")
    category: _CategoryOut
    severity: _SeverityOut
    recommended_fix: str = Field(description="One practical action for the script supervisor or editor.")
    box_2d: list[int] | None = Field(
        description="Box around the change in Image 2 on a 0-1000 scale, or null."
    )


@dataclass
class ContinuityIssue:
    has_error: bool
    category: str = ""
    severity: str = ""
    description: str = ""
    recommended_fix: str = ""
    box_2d: list[int] | None = None
    warnings: list[str] = field(default_factory=list)


def _match(value: Any, options: list[str]) -> str | None:
    text = str(value or "").strip().lower()
    return next((option for option in options if option.lower() == text), None)


def normalize_box(value: Any, x_first: bool = False) -> tuple[list[int] | None, str | None]:
    """Return a valid ``[ymin, xmin, ymax, xmax]`` box, or None with the reason it was dropped or adjusted."""
    if value in (None, []):
        return None, None
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None, "The highlighted region was dropped: it did not have four coordinates."
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
        return None, "The highlighted region was dropped: its coordinates were not numbers."
    if x_first:
        value = [value[1], value[0], value[3], value[2]]
    box = [min(1000, max(0, round(v))) for v in value]
    ymin, xmin, ymax, xmax = box
    if ymax <= ymin or xmax <= xmin:
        return None, "The highlighted region was dropped: its coordinates did not form a box."
    if any(v < 0 or v > 1000 for v in value):
        return box, "The highlighted region was trimmed to fit inside the frame."
    return box, None


def parse_model_response(raw: str, x_first: bool = False) -> ContinuityIssue:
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
    category = _match(data.get("category"), CATEGORIES)
    if category is None:
        category = Category.OTHER.value
        warnings.append(f"Unrecognised category {data.get('category')!r} was recorded as Other.")
    severity = _match(data.get("severity"), SEVERITIES)
    if severity is None:
        severity = Severity.MINOR.value
        warnings.append(f"Unrecognised severity {data.get('severity')!r} was recorded as Minor.")
    box, box_warning = normalize_box(data.get("box_2d"), x_first)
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
