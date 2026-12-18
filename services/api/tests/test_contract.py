"""Phase 2 contract tests: stroke model, strict additivity, Step 1 study, and determinism."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from pipeline.runner import run_pipeline


def _stroke_hash(strokes) -> str:
    payload = [
        {
            "id": s.id,
            "step": s.step,
            "kind": s.kind,
            "closed": s.closed,
            "width": round(s.width, 4),
            "opacity": round(s.opacity, 4),
            "points": [[round(x, 3), round(y, 3)] for x, y in s.points],
        }
        for s in strokes
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def test_steps_only_add_and_coordinates_are_native_floats(tmp_path: Path, portrait_image):
    img = np.array(portrait_image)
    ctx, steps = run_pipeline(
        img, tmp_path, subject_type="person", style="pencil", include_colour=False, step_count=10
    )

    assert len(steps) == 10
    smap = ctx.stroke_map()

    # Every stroke has valid step, kind, opacity, and JSON-serialisable float points.
    valid_kinds = {"guide", "primitive", "landmark", "line", "tone", "accent"}
    for stroke in ctx.strokes:
        assert 1 <= stroke.step <= 10
        assert stroke.kind in valid_kinds
        assert 0.0 < stroke.opacity <= 1.0
        for x, y in stroke.points:
            assert type(x) is float and type(y) is float
        json.dumps(stroke.points)

    # Strict additivity: step N+1 contains every stroke of step N unchanged.
    for prev_step, next_step in zip(ctx.steps, ctx.steps[1:]):
        assert set(prev_step.stroke_ids) <= set(next_step.stroke_ids)
        for sid in prev_step.stroke_ids:
            assert smap[sid].step <= next_step.index

    # Final ink step preserves tone fills when include_colour=False.
    assert len(ctx.steps[-2].fills) > 0
    assert len(ctx.steps[-1].fills) >= len(ctx.steps[-2].fills)


def test_step_one_study_has_grayscale_bbox_and_light_arrow(tmp_path: Path, portrait_image):
    img = np.array(portrait_image)
    ctx, _ = run_pipeline(img, tmp_path, subject_type="person", step_count=10)
    assert "light" in ctx.meta
    assert "azimuth_deg" in ctx.meta["light"]
    step1_svg = (tmp_path / "step_01.svg").read_text(encoding="utf-8")
    assert "stroke-dasharray=" in step1_svg
    assert "<polyline" in step1_svg


def test_pipeline_is_deterministic(tmp_path: Path, portrait_image):
    img = np.array(portrait_image)
    ctx1, _ = run_pipeline(img, tmp_path / "r1", subject_type="person", step_count=10, include_colour=False)
    ctx2, _ = run_pipeline(img, tmp_path / "r2", subject_type="person", step_count=10, include_colour=False)
    assert _stroke_hash(ctx1.strokes) == _stroke_hash(ctx2.strokes)
