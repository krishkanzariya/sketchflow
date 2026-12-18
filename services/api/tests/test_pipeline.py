from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from pipeline.classify import classify
from pipeline.context import Context
from pipeline.anatomy import PlacePlan, plan
from pipeline.instructions import PHASES
from pipeline.preprocess import build_context, decode_image, preprocess
from pipeline.runner import run_pipeline
from pipeline.segment import segment
from pipeline.stages.guides import build_guides
from pipeline.stages.lineart import build_lineart
from pipeline.stages.tone import build_tone


@pytest.fixture(scope="module")
def portrait_array(portrait_image):
    return np.array(portrait_image)


@pytest.mark.parametrize("step_count", [6, 10, 14])
@pytest.mark.parametrize("include_colour", [True, False])
def test_step_ladder_counts(tmp_path: Path, portrait_array: np.ndarray, step_count: int, include_colour: bool):
    context, steps = run_pipeline(
        portrait_array,
        tmp_path,
        subject_type="person",
        style="pencil",
        include_colour=include_colour,
        step_count=step_count,
    )
    assert len(steps) == step_count
    assert [step["index"] for step in steps] == list(range(1, step_count + 1))
    assert steps[0]["kind"] == "reference"
    assert steps[-1]["kind"] in ("colour", "lineart")
    assert len(context.steps) == step_count

    previous_ids: set[str] = set()
    all_ids = {stroke.id for stroke in context.strokes}
    for step in context.steps:
        assert set(step.stroke_ids) <= all_ids
        assert set(step.new_stroke_ids) <= set(step.stroke_ids)
        if step.kind in ("lineart", "tone", "colour"):
            # Construction guides are erased once the clean drawing begins.
            assert not any(stroke_id.startswith(("gb", "ga", "gd", "gg", "gp")) for stroke_id in step.stroke_ids)
        previous_ids = set(step.stroke_ids)
        assert (tmp_path / f"step_{step.index:02d}.svg").exists()
        assert (tmp_path / f"step_{step.index:02d}.png").exists()
        # Every SVG must be well-formed XML.
        ET.parse(tmp_path / f"step_{step.index:02d}.svg")


def test_ladder_follows_the_five_artist_passes(tmp_path: Path, portrait_array: np.ndarray):
    context, steps = run_pipeline(
        portrait_array, tmp_path, subject_type="person", include_colour=False, step_count=10
    )
    phases = [step["phase"] for step in steps]
    assert phases[0] == "Frame & focal point"
    assert set(phases) == set(PHASES.values())
    rank = {phase: index for index, phase in enumerate(PHASES.values())}
    assert [rank[phase] for phase in phases] == sorted(rank[phase] for phase in phases)
    assert steps[0]["instruction"].lower().startswith("squint")
    assert "focal point" in steps[0]["instruction"].lower()
    assert all(step["phase"] == context.steps[i].phase for i, step in enumerate(steps))


def test_reference_and_final_step_content(tmp_path: Path, portrait_array: np.ndarray):
    context, steps = run_pipeline(
        portrait_array, tmp_path, subject_type="person", include_colour=True, step_count=10
    )
    reference_svg = (tmp_path / "step_01.svg").read_text()
    assert "data:image/jpeg;base64," in reference_svg
    assert steps[-1]["fillCount"] > 0

    final_png = np.array(Image.open(tmp_path / "step_10.png").convert("RGB"))
    assert final_png.shape[:2] == (context.height, context.width)
    # The finished colour step should cover the subject, not leave paper gaps.
    paper = np.all(np.abs(final_png.astype(int) - np.array([251, 250, 247])) <= 3, axis=2)
    inside = context.mask > 0
    assert float(paper[inside].mean()) < 0.04


def test_lineart_contains_silhouette_and_details(portrait_array: np.ndarray):
    processed, original_size = preprocess(portrait_array)
    context = build_context(processed, original_size=original_size, subject_type="person")
    context.mask = np.zeros((context.height, context.width), np.uint8)
    context.mask[80:820, 180:540] = 255
    strokes = build_lineart(context)
    assert len(strokes) >= 2
    assert any(stroke.closed for stroke in strokes)
    assert all(len(stroke.points) >= 2 for stroke in strokes)
    assert all(stroke.width > 0 for stroke in strokes)


def test_place_override_uses_full_frame():
    image = np.full((240, 320, 3), 180, np.uint8)
    context = Context(image=image, subject_type="place", mask=np.zeros((240, 320), np.uint8))
    classify(context)
    assert context.mask is not None
    assert context.mask.mean() == 255
    assert context.meta["segmentation"] == "full-frame-place"


SAMPLES = Path(__file__).resolve().parents[3] / "samples"


@pytest.mark.parametrize(
    ("name", "expected"),
    [("person", "person"), ("animal", "animal"), ("place", "place")],
)
def test_auto_classifier_on_sample_set(name: str, expected: str):
    photo = SAMPLES / f"{name}.jpg"
    if not photo.exists():
        pytest.skip(f"sample photo missing: {photo}")
    processed, original_size = preprocess(decode_image(photo.read_bytes()))
    context = build_context(processed, original_size=original_size, subject_type="auto", step_count=6)
    segment(context)
    classify(context)
    assert context.subject_type == expected
    detection = context.meta["detection"]
    assert detection["subject"] == expected
    assert 0.0 < detection["confidence"] <= 1.0


def test_place_plan_draws_ridge_and_reflection():
    photo = SAMPLES / "place.jpg"
    if not photo.exists():
        pytest.skip(f"sample photo missing: {photo}")
    processed, original_size = preprocess(decode_image(photo.read_bytes()))
    context = build_context(processed, original_size=original_size, subject_type="auto", step_count=10)
    segment(context)
    classify(context)
    place = plan(context)
    assert isinstance(place, PlacePlan)
    horizon = place.horizon_y
    assert context.height * 0.25 < horizon < context.height * 0.9
    assert len(place.skyline) >= 8
    assert len(place.reflection) == len(place.skyline)
    # The ridge sits above the waterline and the reflection below it.
    assert max(y for _, y in place.skyline) < horizon
    assert min(y for _, y in place.reflection) >= horizon - 1.0
    assert all(0 <= x <= context.width and 0 <= y <= context.height for x, y in place.reflection)

    guides = build_guides(context)
    assert guides["horizon"]
    assert not guides["perspective"]
    assert len(guides["gesture"][0].points) >= 8


def test_tone_fills_cover_subject(portrait_array: np.ndarray):
    processed, original_size = preprocess(portrait_array)
    context = build_context(processed, original_size=original_size, subject_type="person", step_count=10)
    context.mask = np.full((context.height, context.width), 255, np.uint8)
    fills = build_tone(context)
    assert fills
    assert all(fill.points for fill in fills)
    # A base wash should be present as the largest fill.
    assert max(len(fill.points) for fill in fills) >= 4
