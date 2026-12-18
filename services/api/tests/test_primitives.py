"""Tests for geometric primitive fitting, multi-object segmentation, and 5 varied image types."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from pipeline.context import Context
from pipeline.primitives import fit_best_primitive
from pipeline.runner import run_pipeline
from pipeline.segment import segment
from pipeline.stages.guides import build_guides
from pipeline.stages.masses import build_masses

SAMPLES = Path(__file__).resolve().parents[3] / "samples"


def _blank(h: int = 360, w: int = 480) -> np.ndarray:
    return np.full((h, w, 3), 245, dtype=np.uint8)


def test_fit_best_primitive_recognises_basic_shapes():
    shape = (240, 240)

    circle_mask = np.zeros(shape, dtype=np.uint8)
    cv2.circle(circle_mask, (120, 120), 60, 255, -1)
    c_fit = fit_best_primitive(circle_mask)
    assert c_fit is not None
    assert c_fit.kind == "circle"
    assert c_fit.iou > 0.90

    rect_mask = np.zeros(shape, dtype=np.uint8)
    cv2.rectangle(rect_mask, (40, 70), (200, 170), 255, -1)
    r_fit = fit_best_primitive(rect_mask)
    assert r_fit is not None
    assert r_fit.kind == "rectangle"
    assert r_fit.iou > 0.90

    tri_mask = np.zeros(shape, dtype=np.uint8)
    tri_pts = np.array([[120, 30], [40, 200], [200, 200]], dtype=np.int32)
    cv2.fillPoly(tri_mask, [tri_pts], 255)
    t_fit = fit_best_primitive(tri_mask)
    assert t_fit is not None
    assert t_fit.kind == "triangle"
    assert t_fit.iou > 0.85


def test_multi_object_segmentation_and_primitives():
    img = _blank(360, 480)
    cv2.circle(img, (110, 180), 55, (40, 90, 200), -1)
    cv2.rectangle(img, (270, 110), (410, 260), (200, 70, 50), -1)

    ctx = Context(image=img, subject_type="generic")
    segment(ctx)
    obj_masks = ctx.meta.get("object_masks", [])
    assert len(obj_masks) >= 2

    guides = build_guides(ctx)
    masses = build_masses(ctx)
    assert len(guides["bbox"]) >= 2
    assert len(masses["primary"]) >= 2
    assert all(not stroke.smooth for stroke in masses["primary"])


def test_varied_five_image_types(tmp_path: Path):
    # 1. Single object
    single = _blank(360, 360)
    cv2.ellipse(single, (180, 180), (95, 65), 15, 0, 360, (60, 120, 160), -1)

    # 2. Several objects
    multi = _blank(360, 480)
    cv2.circle(multi, (100, 110), 45, (190, 60, 60), -1)
    cv2.rectangle(multi, (260, 70), (410, 170), (50, 140, 80), -1)
    cv2.fillPoly(multi, [np.array([[220, 210], [150, 320], [290, 320]], np.int32)], (70, 90, 190))

    # 3. Simple logo (overlapping geometric shapes)
    logo = _blank(320, 320)
    cv2.circle(logo, (160, 160), 100, (30, 40, 60), -1)
    cv2.fillPoly(logo, [np.array([[160, 85], [100, 215], [220, 215]], np.int32)], (245, 245, 245))

    cases: list[tuple[str, np.ndarray, str]] = [
        ("single_object", single, "generic"),
        ("several_objects", multi, "generic"),
        ("simple_logo", logo, "generic"),
    ]

    for name, img, subj in cases:
        out_dir = tmp_path / name
        ctx, steps = run_pipeline(img, out_dir, subject_type=subj, step_count=10, include_colour=True)
        assert len(steps) == 10
        assert (out_dir / "step_01.png").exists()
        assert (out_dir / "step_10.png").exists()
        # Early construction strokes must be crisp (not wobbly splines)
        early = [s for s in ctx.strokes if s.group in ("bbox", "axis", "primary")]
        assert early
        assert all(not s.smooth for s in early)

    # 4 & 5. Face/person and landscape from samples (if present)
    for sample_name, subj in [("person.jpg", "person"), ("place.jpg", "place")]:
        path = SAMPLES / sample_name
        if not path.exists():
            continue
        bgr = cv2.imread(str(path))
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        out_dir = tmp_path / sample_name.split(".")[0]
        ctx, steps = run_pipeline(rgb, out_dir, subject_type=subj, step_count=10, include_colour=True)
        assert len(steps) == 10
        lineart_strokes = [s for s in ctx.strokes if s.group == "lineart"]
        # Skeletonised lineart should include open strokes, not just closed polygons
        assert any(not s.closed for s in lineart_strokes)
