"""Shared fixtures. Environment is configured before the app imports config."""

from __future__ import annotations

import os
import tempfile
from io import BytesIO

# Must be set before importing config/app modules.
_TEST_DATA_DIR = tempfile.mkdtemp(prefix="sketchhelper-tests-")
os.environ["SKETCHHELPER_DATA_DIR"] = _TEST_DATA_DIR
os.environ["SKETCHHELPER_SEGMENTER"] = "grabcut"
os.environ["SKETCHHELPER_RETENTION_HOURS"] = "24"

import pytest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


def _make_portrait() -> Image.Image:
    image = Image.new("RGB", (720, 900), (208, 222, 235))
    draw = ImageDraw.Draw(image)
    # Head
    draw.ellipse((290, 110, 430, 270), fill=(224, 181, 146), outline=(58, 44, 34), width=4)
    # Torso
    draw.rectangle((255, 265, 465, 525), fill=(62, 88, 122), outline=(26, 34, 48), width=4)
    # Arms
    draw.rectangle((210, 285, 265, 500), fill=(224, 181, 146), outline=(58, 44, 34), width=4)
    draw.rectangle((455, 285, 510, 500), fill=(224, 181, 146), outline=(58, 44, 34), width=4)
    # Legs
    draw.rectangle((280, 515, 350, 780), fill=(42, 50, 62), outline=(22, 26, 34), width=4)
    draw.rectangle((370, 515, 440, 780), fill=(42, 50, 62), outline=(22, 26, 34), width=4)
    # A small accent so the palette has more than one hue
    draw.ellipse((350, 600, 410, 680), fill=(178, 62, 54), outline=(86, 32, 28), width=3)
    return image


@pytest.fixture(scope="session")
def portrait_image() -> Image.Image:
    return _make_portrait()


@pytest.fixture(scope="session")
def portrait_bytes(portrait_image: Image.Image) -> bytes:
    buffer = BytesIO()
    portrait_image.save(buffer, format="JPEG", quality=92)
    return buffer.getvalue()
