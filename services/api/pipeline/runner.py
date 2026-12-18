"""End-to-end pipeline orchestration."""

from __future__ import annotations

import base64
import math
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np

from .classify import classify
from .context import Context
from .ladder import build_ladder
from .preprocess import build_context, encode_jpeg, preprocess
from .render import render_steps
from .segment import segment

Progress = Callable[[str, int], None]


def _estimate_light(image: np.ndarray, mask: np.ndarray | None) -> dict:
    """Estimate primary light direction from the subject's luminance gradient."""
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY).astype(np.float32)
    h, w = gray.shape
    mask_bool = (mask > 0) if mask is not None and mask.any() else np.ones((h, w), dtype=bool)
    ys, xs = np.nonzero(mask_bool)
    if len(xs) < 16:
        return {"azimuth_deg": 315.0, "elevation": "high"}
    cx = float(xs.mean())
    cy = float(ys.mean())
    weights = gray[ys, xs]
    mean_w = float(weights.mean()) + 1e-6
    dx = float(np.mean((xs - cx) * (weights - mean_w)))
    dy = float(np.mean((ys - cy) * (weights - mean_w)))
    if math.hypot(dx, dy) < 1e-3:
        return {"azimuth_deg": 315.0, "elevation": "high"}
    # Angle pointing *toward* the light source (0=right, 90=down, 270=up, 315=top-right)
    az = (math.degrees(math.atan2(dy, dx)) + 360.0) % 360.0
    elev = "high" if dy < 0 else "low"
    return {"azimuth_deg": round(az, 1), "elevation": elev}


def run_pipeline(
    image: np.ndarray,
    output_dir: Path,
    *,
    subject_type: str = "auto",
    style: str = "pencil",
    include_colour: bool = True,
    step_count: int = 10,
    progress: Progress | None = None,
) -> tuple[Context, list[dict]]:
    if progress:
        progress("preprocess", 5)
    processed, original_size = preprocess(image)
    context = build_context(
        processed,
        original_size=original_size,
        subject_type=subject_type,
        style=style,
        include_colour=include_colour,
        step_count=step_count,
    )
    context.meta["photo_data_uri"] = "data:image/jpeg;base64," + base64.b64encode(
        encode_jpeg(processed)
    ).decode("ascii")
    gray_rgb = cv2.cvtColor(cv2.cvtColor(processed, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    context.meta["photo_gray_data_uri"] = "data:image/jpeg;base64," + base64.b64encode(
        encode_jpeg(gray_rgb)
    ).decode("ascii")

    if progress:
        progress("segment", 14)
    segment(context)
    context.meta["light"] = _estimate_light(processed, context.mask)

    if progress:
        progress("classify", 22)
    classify(context)

    build_ladder(context, progress=progress)

    if progress:
        progress("render", 86)
    metadata = render_steps(context, output_dir)

    if progress:
        progress("done", 100)
    return context, metadata
