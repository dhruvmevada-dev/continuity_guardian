"""The live view shown while a scan runs.

Each function returns HTML that changes only when its content does. Streamlit then leaves the element
alone between refreshes, so the CSS animations in ``ui/theme.py`` run without restarting.
"""

from __future__ import annotations

import base64
from html import escape
from typing import Sequence

from core.analyzer import STAGES


def stages_html(current: int) -> str:
    items = []
    for index, name in enumerate(STAGES):
        state = "done" if index < current else "active" if index == current else "next"
        items.append(f'<li class="{state}"><span class="dot"></span>{escape(name)}</li>')
    return f'<ol class="cg-stages">{"".join(items)}</ol>'


def frames_html(preview: tuple[bytes, bytes] | None, moment: str) -> str:
    if preview is None:
        return (
            '<div class="cg-scan"><div class="cg-frame cg-empty"></div><div class="cg-frame cg-empty"></div></div>'
        )
    frames = "".join(
        f'<figure class="cg-frame"><img alt="{label} frame" src="data:image/jpeg;base64,'
        f'{base64.b64encode(jpeg).decode("ascii")}"><div class="cg-beam"></div>'
        f"<figcaption>{label}</figcaption></figure>"
        for label, jpeg in zip(("Reference", "Comparison"), preview)
    )
    return f'<div class="cg-scan">{frames}</div><div class="cg-moment">Comparing {escape(moment)}</div>'


def progress_html(done: int, total: int) -> str:
    percent = round(100 * done / total) if total else 0
    # The bar starts slightly filled, so the moving light is visible during the first pair.
    return (
        f'<div class="cg-progress" role="progressbar" aria-valuenow="{percent}" aria-valuemin="0" '
        f'aria-valuemax="100"><div class="cg-fill" style="width:{max(4, percent)}%"></div></div>'
    )


def stats_html(values: Sequence[tuple[str, str]]) -> str:
    cells = "".join(f"<div><b>{escape(value)}</b><span>{escape(label)}</span></div>" for label, value in values)
    return f'<div class="cg-stats">{cells}</div>'


def found_html(findings: Sequence) -> str:
    """The latest findings, newest first."""
    rows = "".join(
        f'<li><span class="cg-{escape(f.severity.lower())}"></span><b>{escape(f.category)}</b> '
        f"{escape(f.description)}</li>"
        for f in reversed(findings[-3:])
    )
    return f'<ul class="cg-found">{rows}</ul>'
