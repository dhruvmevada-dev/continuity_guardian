"""Repeatable evaluation on synthetic clips.

    python -m evaluation.run                        # filter only, takes seconds
    python -m evaluation.run --model qwen3-vl:2b    # also scores a local model
"""

from __future__ import annotations

import argparse
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

import config
from ai.ollama_client import FatalInferenceError, InferenceError, OllamaComparer
from ai.prompts import PROMPT_VERSION
from core.frame_alignment import align_timestamps
from core.frame_filter import UNCHANGED_THRESHOLD, peak_tile_difference
from core.video_loader import VideoReader, encode_jpeg, resize_to_width
from evaluation.scenes import CASES, write_clip

LEGACY_THRESHOLD = 0.015
FOCUS = ("Prop", "Wardrobe", "Posture", "Lighting")


def legacy_difference(a: np.ndarray, b: np.ndarray) -> float:
    """The version 1 filter: mean grayscale difference over the whole frame."""
    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in (a, b)]
    return float(np.mean(cv2.absdiff(*gray))) / 255.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--model", help="Ollama model to score, one frame pair per case")
    parser.add_argument("--width", type=int, default=512, help="Image width sent to the model")
    parser.add_argument(
        "--focus", action="store_true", help="Name the expected categories instead of looking for anything"
    )
    parser.add_argument("--output", type=Path, help="Also write the report to this Markdown file")
    args = parser.parse_args()

    pairs = {}
    lines = [
        "# Evaluation report",
        "",
        "Synthetic clips from `evaluation/scenes.py`. Real footage will behave differently.",
        "",
        "## Unchanged-frame filter",
        "",
        "Highest score over all pairs in a clip. A pair is skipped when its score is below the threshold.",
        "",
        f"| Case | Expected | v1 score (skip < {LEGACY_THRESHOLD}) | v2 score (skip < {UNCHANGED_THRESHOLD}) "
        "| v1 | v2 |",
        "|---|---|---|---|---|---|",
    ]
    with tempfile.TemporaryDirectory() as folder:
        reference = write_clip(Path(folder) / "reference.mp4", seed=1)
        for number, case in enumerate(CASES):
            path = write_clip(
                Path(folder) / f"{case.name}.mp4", case.scene, case.duration, case.fps, case.offset, seed=number + 2
            )
            with VideoReader(reference) as ref, VideoReader(path) as comp:
                alignment = align_timestamps(
                    ref.metadata.duration_sec, comp.metadata.duration_sec, 1.0, case.offset
                )
                frames = [(ref.read_at(p.ref_sec), comp.read_at(p.comp_sec)) for p in alignment.pairs]
            pairs[case.name] = frames[len(frames) // 2]
            old = max(legacy_difference(a, b) for a, b in frames)
            new = max(peak_tile_difference(a, b) for a, b in frames)
            verdicts = [
                _filter_verdict(old < LEGACY_THRESHOLD, case.expected),
                _filter_verdict(new < UNCHANGED_THRESHOLD, case.expected),
            ]
            lines.append(
                f"| {case.name} | {case.expected or 'no issue'} | {old:.4f} | {new:.4f} | {' | '.join(verdicts)} |"
            )

    if args.model:
        lines += _score_model(args.model, args.width, pairs, FOCUS if args.focus else ())
    report = "\n".join(lines) + "\n"
    print(report)
    if args.output:
        args.output.write_text(report, encoding="utf-8")


def _filter_verdict(skipped: bool, expected: str | None) -> str:
    if expected:
        return "**MISSED**" if skipped else "sent"
    return "skipped" if skipped else "sent (extra work)"


def _score_model(model: str, width: int, pairs: dict, focus: tuple[str, ...]) -> list[str]:
    settings = config.load_settings()
    comparer = OllamaComparer(settings.ollama_host, model, settings.timeout_sec, max_retries=0)
    lines = [
        "",
        f"## Model: {model}",
        "",
        f"One frame pair per case at {width} px, prompt version {PROMPT_VERSION}, filter bypassed, "
        f"looking for {', '.join(focus) or 'anything'}.",
        "",
        "| Case | Expected | Reported | Result | Seconds | Description |",
        "|---|---|---|---|---|---|",
    ]
    true_pos = false_pos = false_neg = right_category = failed = 0
    timings = []
    for case in CASES:
        images = [encode_jpeg(resize_to_width(f, width)) for f in pairs[case.name]]
        started = time.perf_counter()
        try:
            issue = comparer.compare(*images, focus)
        except FatalInferenceError as exc:
            raise SystemExit(str(exc)) from exc
        except InferenceError as exc:
            failed += 1
            lines.append(f"| {case.name} | {case.expected or 'no issue'} | – | failed | – | {exc} |")
            print(lines[-1], flush=True)
            continue
        elapsed = time.perf_counter() - started
        timings.append(elapsed)
        if issue.has_error and case.expected:
            true_pos += 1
            matches = issue.category == case.expected
            right_category += matches
            result = "found" if matches or not focus else "found, wrong category"
        elif issue.has_error:
            false_pos += 1
            result = "**false positive**"
        elif case.expected:
            false_neg += 1
            result = "**missed**"
        else:
            result = "correct"
        text = issue.description.replace("|", "/").replace("\n", " ")
        lines.append(
            f"| {case.name} | {case.expected or 'no issue'} | {issue.category or 'no issue'} | {result} "
            f"| {elapsed:.0f} | {text} |"
        )
        print(lines[-1], flush=True)

    def ratio(part: int, whole: int) -> str:
        return f"{part}/{whole} ({part / whole:.0%})" if whole else "n/a"

    lines += [
        "",
        f"- Precision: {ratio(true_pos, true_pos + false_pos)}",
        f"- Recall: {ratio(true_pos, true_pos + false_neg)}",
        f"- Correct category among found issues: {ratio(right_category, true_pos)}"
        if focus
        else "- Categories are free text in this mode, so they are not scored",
        f"- Failed requests: {failed}",
        f"- Mean seconds per pair: {np.mean(timings):.1f}" if timings else "- No timings",
    ]
    return lines


if __name__ == "__main__":
    main()
