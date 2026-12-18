"""Runtime configuration for the SketchHelper API.

Everything is overridable through environment variables so the service can be
self-hosted without editing code.
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = Path(os.getenv("SKETCHHELPER_DATA_DIR", BASE_DIR / "data")).resolve()
PROJECTS_DIR = DATA_DIR / "projects"
EXPORTS_DIR = DATA_DIR / "exports"

MAX_UPLOAD_BYTES = int(os.getenv("SKETCHHELPER_MAX_UPLOAD_MB", "20")) * 1024 * 1024
RETENTION_HOURS = float(os.getenv("SKETCHHELPER_RETENTION_HOURS", "24"))
LONG_EDGE = int(os.getenv("SKETCHHELPER_LONG_EDGE", "1024"))

# auto -> use rembg when installed, otherwise the OpenCV GrabCut fallback
SEGMENTER = os.getenv("SKETCHHELPER_SEGMENTER", "auto").lower()

# Minimum IoU required before primitive fitting falls back to a simplified polygon
PRIMITIVE_FIT_THRESHOLD = float(os.getenv("SKETCHHELPER_PRIMITIVE_FIT_THRESHOLD", "0.55"))

# Comma separated list of allowed CORS origins. "*" allows any origin.
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("SKETCHHELPER_CORS_ORIGINS", "*").split(",")
    if origin.strip()
]

STEP_COUNTS = (6, 10, 14)
STYLES = ("pencil", "ink")
SUBJECT_TYPES = ("auto", "person", "animal", "place")

APP_NAME = "SketchHelper API"
API_VERSION = "0.1.0"


def ensure_dirs() -> None:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
