"""Self-contained HTML report. Print it from a browser to get a PDF."""

from __future__ import annotations

import base64
import io
from html import escape
from pathlib import Path
from typing import Sequence

from PIL import Image

from core.annotator import annotate
from core.video_loader import format_timestamp
from reporting.common import STATUS_LABELS, coverage_text, finding_time
from storage.repository import AnalysisRecord, ClipRecord, FindingRecord

_IMAGE_WIDTH = 800

_CSS = """
*{box-sizing:border-box}
body{font:15px/1.5 Inter,system-ui,-apple-system,"Segoe UI",sans-serif;color:#1b2430;margin:0;background:#fff}
main{max-width:1000px;margin:0 auto;padding:40px 24px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:32px 0 12px}h3{font-size:16px;margin:0}
.muted{color:#5b6878}
dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 24px;margin:20px 0}dt{color:#5b6878}dd{margin:0}
.notice{border:1px solid #d9b46a;background:#fdf7ea;border-radius:8px;padding:12px 16px;margin:16px 0}
.notice ul{margin:4px 0 0;padding-left:20px}
article{border:1px solid #d9e0e8;border-radius:10px;padding:16px;margin:0 0 16px;break-inside:avoid}
.meta{margin:2px 0 12px;color:#5b6878;font-size:14px}
.Critical{color:#b3261e;font-weight:600}.Minor{color:#8a5a00;font-weight:600}
.frames{display:grid;grid-template-columns:1fr 1fr;gap:12px}
figure{margin:0}img{width:100%;border-radius:6px;display:block}figcaption{font-size:13px;color:#5b6878;margin-top:4px}
p{margin:12px 0 0;overflow-wrap:anywhere}
@media(max-width:640px){.frames{grid-template-columns:1fr}}
@media print{main{padding:0;max-width:none}}
"""


def _image(path: Path, alt: str, finding: FindingRecord | None = None) -> str:
    try:
        with Image.open(path) as source:
            image = source.convert("RGB")
    except OSError:
        return '<p class="muted">Evidence image is missing.</p>'
    image.thumbnail((_IMAGE_WIDTH, _IMAGE_WIDTH))
    if finding:
        image = annotate(image, finding.box_2d, finding.severity)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=82)
    data = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f'<img alt="{escape(alt)}" src="data:image/jpeg;base64,{data}">'


def _finding(number: int, f: FindingRecord, reference_name: str) -> str:
    details = [
        f'<span class="{escape(f.severity)}">{escape(f.severity)}</span>',
        escape(f.clip_name),
        escape(finding_time(f)),
        f"Review: {escape(f.review_status)}",
    ]
    paragraphs = f"<p>{escape(f.description)}</p>"
    if f.recommended_fix:
        paragraphs += f"<p><strong>Recommended fix:</strong> {escape(f.recommended_fix)}</p>"
    if f.note:
        paragraphs += f"<p><strong>Note:</strong> {escape(f.note)}</p>"
    return f"""<article>
<h3>{number}. {escape(f.category)}</h3>
<div class="meta">{" · ".join(details)}</div>
<div class="frames">
<figure>{_image(f.ref_image, "Reference frame")}<figcaption>Reference: {escape(reference_name)} at {format_timestamp(f.ref_sec)}</figcaption></figure>
<figure>{_image(f.comp_image, "Comparison frame", f)}<figcaption>Comparison: {escape(f.clip_name)} at {format_timestamp(f.comp_sec)}</figcaption></figure>
</div>
{paragraphs}
</article>"""


def build_html(
    analysis: AnalysisRecord, clips: Sequence[ClipRecord], findings: Sequence[FindingRecord]
) -> bytes:
    reference = next((c.name for c in clips if c.role == "reference"), "")
    comparisons = [
        c.name + (f" (offset {c.offset_sec:+.1f} s)" if c.offset_sec else "")
        for c in clips
        if c.role == "comparison"
    ]
    included = [f for f in findings if f.review_status != "Dismissed"]
    dismissed = len(findings) - len(included)
    options = analysis.options

    facts = {
        "Reference take": reference,
        "Comparison takes": ", ".join(comparisons),
        "Status": STATUS_LABELS.get(analysis.status, analysis.status),
        "Issues": f"{len(included)}" + (f" ({dismissed} dismissed, not shown)" if dismissed else ""),
        "Coverage": coverage_text(analysis.stats),
        "Model": f"{analysis.model_name}, prompt version {analysis.prompt_version}",
        "Settings": (
            f"every {options.get('interval_sec')} s, {options.get('max_width')} px, "
            f"looking for {', '.join(options.get('categories') or ['anything'])}, "
            f"skip unchanged {'on' if options.get('skip_unchanged') else 'off'}, "
            f"double-check {'on' if options.get('verify_nearby') else 'off'}"
        ),
    }
    facts_html = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in facts.items())
    problems = [p for p in (analysis.error, *analysis.warnings) if p]
    notice = ""
    if problems:
        items = "".join(f"<li>{escape(p)}</li>" for p in problems)
        notice = f'<div class="notice"><strong>Not everything was checked</strong><ul>{items}</ul></div>'
    body = "".join(_finding(i, f, reference) for i, f in enumerate(included, 1))
    created = analysis.created_at.astimezone().strftime("%d %b %Y, %H:%M")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(analysis.name)} – Continuity report</title><style>{_CSS}</style></head>
<body><main>
<h1>{escape(analysis.name)}</h1><div class="muted">Continuity report · {escape(created)}</div>
<dl>{facts_html}</dl>{notice}
<h2>Findings</h2>{body or '<p class="muted">No issues to report.</p>'}
<p class="muted">Findings are suggestions from an AI model and need human review.</p>
</main></body></html>""".encode("utf-8")
