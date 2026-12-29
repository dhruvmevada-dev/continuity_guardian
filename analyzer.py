import base64
import json
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np
import ollama
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field


class ContinuityIssue(BaseModel):
    has_error: bool = Field(
        description="True if there is a visible continuity mistake between the reference take and comparison take."
    )
    category: str = Field(
        description="One of: Prop, Wardrobe, Posture, Lighting, or None"
    )
    severity: str = Field(
        description="One of: Critical, Minor, or None"
    )
    description: str = Field(
        description="Clear explanation of what changed between Take 1 and the comparison take."
    )
    recommended_fix: str = Field(
        description="Actionable note for the script supervisor or editor."
    )
    box_2d: Optional[List[int]] = Field(
        default=None,
        description="Normalized [ymin, xmin, ymax, xmax] (0-1000 scale) bounding box on the comparison frame highlighting where the error occurred.",
    )


@dataclass
class SampledFrame:
    clip_name: str
    timestamp_sec: float
    timestamp_str: str
    frame_bgr: np.ndarray


def format_timestamp(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins:02d}:{secs:02d}"


def extract_keyframes(
    video_path: str, clip_name: str, interval_sec: float = 1.5, max_width: int = 720
) -> List[SampledFrame]:
    """Samples frames at fixed intervals and resizes them for fast M1 GPU inference."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Could not open video file: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = total_frames / fps if fps > 0 else 0

    frames: List[SampledFrame] = []
    current_sec = 0.0

    while current_sec <= duration:
        frame_idx = int(current_sec * fps)
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap.read()
        if not ret:
            break

        h, w = frame.shape[:2]
        if w > max_width:
            scale = max_width / float(w)
            frame = cv2.resize(frame, (max_width, int(h * scale)), interpolation=cv2.INTER_AREA)

        frames.append(
            SampledFrame(
                clip_name=clip_name,
                timestamp_sec=current_sec,
                timestamp_str=format_timestamp(current_sec),
                frame_bgr=frame,
            )
        )
        current_sec += interval_sec

    cap.release()
    return frames


def frames_are_nearly_identical(frame_a: np.ndarray, frame_b: np.ndarray, threshold: float = 0.015) -> bool:
    """Quick grayscale difference check to skip identical frames and save M1 inference time."""
    gray_a = cv2.cvtColor(frame_a, cv2.COLOR_BGR2GRAY)
    gray_b = cv2.cvtColor(frame_b, cv2.COLOR_BGR2GRAY)
    if gray_a.shape != gray_b.shape:
        gray_b = cv2.resize(gray_b, (gray_a.shape[1], gray_a.shape[0]))
    diff = cv2.absdiff(gray_a, gray_b)
    norm_diff = float(np.mean(diff)) / 255.0
    return norm_diff < threshold


def encode_frame_jpeg(frame_bgr: np.ndarray, quality: int = 85) -> bytes:
    ok, buf = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("Failed to encode frame to JPEG")
    return buf.tobytes()


def draw_bounding_box(
    frame_bgr: np.ndarray, box_2d: Optional[List[int]], label: str, severity: str
) -> Image.Image:
    """Draws a color-coded bounding box onto the comparison frame."""
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)

    if not box_2d or len(box_2d) != 4:
        return pil_img

    ymin, xmin, ymax, xmax = box_2d
    w, h = pil_img.size
    left = max(0, min(w, int((xmin / 1000.0) * w)))
    top = max(0, min(h, int((ymin / 1000.0) * h)))
    right = max(0, min(w, int((xmax / 1000.0) * w)))
    bottom = max(0, min(h, int((ymax / 1000.0) * h)))

    if right <= left or bottom <= top:
        return pil_img

    color = "#FF3B30" if severity.lower() == "critical" else "#FF9500"
    draw = ImageDraw.Draw(pil_img)
    draw.rectangle([left, top, right, bottom], outline=color, width=4)

    tag = f"{severity.upper()}: {label}"
    text_y = max(4, top - 22)
    draw.rectangle([left, text_y, min(w, left + len(tag) * 7 + 10), text_y + 20], fill=color)
    draw.text((left + 5, text_y + 3), tag, fill="white")

    return pil_img


def compare_frame_pair(
    ref_frame: SampledFrame,
    comp_frame: SampledFrame,
    model_name: str = "qwen3-vl:2b",
) -> ContinuityIssue:
    """Sends two timestamped frames to local Ollama VLM and parses structured JSON."""
    ref_bytes = encode_frame_jpeg(ref_frame.frame_bgr)
    comp_bytes = encode_frame_jpeg(comp_frame.frame_bgr)

    prompt = (
        "You are a film script supervisor checking visual continuity between two takes of the same scene.\n"
        f"Image 1 is the Master Reference ({ref_frame.clip_name} at {ref_frame.timestamp_str}).\n"
        f"Image 2 is the Comparison Take ({comp_frame.clip_name} at {comp_frame.timestamp_str}).\n"
        "Compare Image 1 and Image 2 carefully for continuity errors such as:\n"
        "1. Props moved, added, removed, or changed state (e.g., open vs closed laptop, cup moved, bottle missing).\n"
        "2. Wardrobe or accessory changes (e.g., glasses removed, jacket unbuttoned, sleeves changed).\n"
        "3. Major posture or lighting mismatches that break cut continuity.\n"
        "Ignore minor camera angle differences if the scene state is consistent.\n"
        "If you find a continuity error, set has_error=true, describe what changed clearly, and provide "
        "box_2d as [ymin, xmin, ymax, xmax] (0-1000 scale) locating the changed object/person in Image 2.\n"
        "If everything matches consistently, set has_error=false, category='None', severity='None'."
    )

    response = ollama.chat(
        model=model_name,
        messages=[
            {
                "role": "user",
                "content": prompt,
                "images": [ref_bytes, comp_bytes],
            }
        ],
        format=ContinuityIssue.model_json_schema(),
        options={"temperature": 0.1},
    )

    raw_content = response["message"]["content"]
    return ContinuityIssue.model_validate_json(raw_content)


def analyze_clips(
    reference_video_path: str,
    reference_name: str,
    comparison_videos: List[Tuple[str, str]],
    interval_sec: float = 2.0,
    model_name: str = "qwen3-vl:2b",
    progress_callback=None,
) -> List[dict]:
    """Compares a Master Reference clip against one or more Comparison clips."""
    ref_frames = extract_keyframes(reference_video_path, reference_name, interval_sec=interval_sec)
    if not ref_frames:
        return []

    findings = []
    total_steps = 0
    comp_frames_map = {}

    for comp_name, comp_path in comparison_videos:
        c_frames = extract_keyframes(comp_path, comp_name, interval_sec=interval_sec)
        comp_frames_map[comp_name] = c_frames
        total_steps += len(c_frames)

    completed = 0
    for comp_name, c_frames in comp_frames_map.items():
        for idx, c_frame in enumerate(c_frames):
            completed += 1
            if progress_callback:
                progress_callback(completed, total_steps, f"Scanning {comp_name} @ {c_frame.timestamp_str}...")

            # Match nearest timestamp frame in reference clip
            ref_idx = min(idx, len(ref_frames) - 1)
            r_frame = ref_frames[ref_idx]

            if frames_are_nearly_identical(r_frame.frame_bgr, c_frame.frame_bgr):
                continue

            issue = compare_frame_pair(r_frame, c_frame, model_name=model_name)
            if issue.has_error:
                annotated_comp = draw_bounding_box(
                    c_frame.frame_bgr, issue.box_2d, issue.category, issue.severity
                )
                ref_rgb = Image.fromarray(cv2.cvtColor(r_frame.frame_bgr, cv2.COLOR_BGR2RGB))

                findings.append(
                    {
                        "clip": comp_name,
                        "timestamp": c_frame.timestamp_str,
                        "ref_timestamp": r_frame.timestamp_str,
                        "category": issue.category,
                        "severity": issue.severity,
                        "description": issue.description,
                        "recommended_fix": issue.recommended_fix,
                        "ref_image": ref_rgb,
                        "annotated_image": annotated_comp,
                    }
                )

    return findings
