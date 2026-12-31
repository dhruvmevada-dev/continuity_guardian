"""Versioned prompts. Bump PROMPT_VERSION whenever the wording changes: it is saved per scan."""

from __future__ import annotations

from typing import Sequence

PROMPT_VERSION = "3.0"

_ANYTHING = (
    "Look for anything that differs in the scene: objects, clothing, hair, body position, furniture, "
    "background, vehicles, food, text, screens, weather, light, or anything else you can see."
)


def build_comparison_prompt(focus: Sequence[str] = (), x_first: bool = False, pixels: bool = False) -> str:
    box = "[xmin, ymin, xmax, ymax]" if x_first else "[ymin, xmin, ymax, xmax]"
    scale = "in pixels" if pixels else "on a 0-1000 scale"
    if focus:
        target = "Report only changes to the following:\n" + "\n".join(f"- {item}" for item in focus)
        label = "set category to the matching item from the list, or Other if none matches"
    else:
        target = _ANYTHING
        label = "set category to a short name for what changed, one to three words"
    return (
        "You are a film script supervisor checking continuity between two takes of one scene.\n"
        "Image 1 is the reference take. Image 2 is the comparison take at the same moment.\n\n"
        f"{target}\n\n"
        "Ignore small shifts in camera position, framing, focus, noise and compression.\n"
        "First describe the most important difference you can actually see. Then decide:\n"
        f"- If it would be noticed when cutting between the takes, set has_error to true, {label}, "
        f"and set box_2d to {box} {scale} around the change in Image 2.\n"
        "- Severity is Critical if an ordinary viewer would notice it, otherwise Minor.\n"
        "- If the scene matches, set has_error to false, category and severity to None, and box_2d "
        "to null. Do not invent a difference.\n"
        "Keep the description under 40 words."
    )


SUGGESTION_PROMPT = (
    "This is a frame from a film scene that will be shot again. List 4 to 8 specific things visible in "
    "it that could accidentally change between takes, such as a named object, a piece of clothing, or a "
    "light source. Name only what you can see. Use one to three words for each and do not repeat items."
)
