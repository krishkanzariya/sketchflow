"""End-to-end pipeline orchestration."""

from __future__ import annotations

import base64
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .classify import classify
from .context import Context
from .ladder import build_ladder
from .preprocess import build_context, encode_jpeg, preprocess
from .render import render_steps
from .segment import segment

Progress = Callable[[str, int], None]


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

    if progress:
        progress("segment", 14)
    segment(context)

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
