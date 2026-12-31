"""Versioned prompts. Bump PROMPT_VERSION whenever the wording changes: it is saved per scan."""

from __future__ import annotations

from typing import Sequence

PROMPT_VERSION = "2.0"

_CATEGORY_GUIDANCE = {
    "Prop": "Prop: objects moved, added, removed, or changed state (open or closed, full or empty).",
    "Wardrobe": "Wardrobe: clothing, hair, glasses or accessories that differ.",
    "Posture": "Posture: a clear change in body position, hand use, or where someone looks.",
    "Lighting": "Lighting: a clear change in light direction, brightness or colour.",
}


def build_comparison_prompt(categories: Sequence[str], x_first: bool = False) -> str:
    box = "[xmin, ymin, xmax, ymax]" if x_first else "[ymin, xmin, ymax, xmax]"
    checks = "\n".join(f"- {_CATEGORY_GUIDANCE[c]}" for c in categories if c in _CATEGORY_GUIDANCE)
    return (
        "You are a film script supervisor checking continuity between two takes of one scene.\n"
        "Image 1 is the reference take. Image 2 is the comparison take at the same moment.\n\n"
        f"Report only these kinds of difference:\n{checks}\n\n"
        "Ignore small shifts in camera position, framing, focus, noise and compression.\n"
        "First describe the most important difference you can actually see. Then decide:\n"
        "- If it would be noticed when cutting between the takes, set has_error to true, choose the "
        f"category, and set box_2d to {box} on a 0-1000 scale around the change "
        "in Image 2.\n"
        "- Severity is Critical if an ordinary viewer would notice it, otherwise Minor.\n"
        "- If the scene matches, set has_error to false, category and severity to None, and box_2d "
        "to null. Do not invent a difference.\n"
        "Keep the description under 40 words."
    )
