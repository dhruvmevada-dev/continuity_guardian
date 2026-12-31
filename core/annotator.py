"""Draws the highlighted region on an evidence frame."""

from __future__ import annotations

from typing import Sequence

from PIL import Image, ImageDraw

SEVERITY_COLORS = {"Critical": "#E5534B", "Minor": "#D9A13B"}


def annotate(image: Image.Image, box_2d: Sequence[int] | None, severity: str) -> Image.Image:
    """Return a copy with ``[ymin, xmin, ymax, xmax]`` (0-1000 scale) outlined."""
    result = image.convert("RGB")
    if not box_2d or len(box_2d) != 4:
        return result
    ymin, xmin, ymax, xmax = box_2d
    width, height = result.size
    left, right = xmin * width / 1000, xmax * width / 1000
    top, bottom = ymin * height / 1000, ymax * height / 1000
    if right <= left or bottom <= top:
        return result

    line = max(3, round(width / 160))
    draw = ImageDraw.Draw(result)
    # A dark outer edge keeps the box visible on bright and on red/amber footage.
    draw.rectangle([left - 2, top - 2, right + 2, bottom + 2], outline="#0B0F14", width=2)
    draw.rectangle([left, top, right, bottom], outline=SEVERITY_COLORS.get(severity, "#5B8DEF"), width=line)
    return result
