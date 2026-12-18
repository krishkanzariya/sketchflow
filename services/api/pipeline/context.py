"""Shared data model for the drawing pipeline.

The pipeline is vector-first: every stage appends :class:`Stroke` or
:class:`Fill` geometry to a :class:`Context`. Rendering and export only ever
consume this model, never the raw pixels of a stage.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

Point = tuple[float, float]

StepKind = Literal["reference", "construction", "lineart", "tone", "colour"]
StrokeKind = Literal["guide", "primitive", "landmark", "line", "tone", "accent"]


@dataclass
class Stroke:
    """A single drawable stroke.

    ``id`` is stable for the lifetime of a project and is what the frontend uses
    to highlight strokes that were added by the current step.
    """

    id: str
    points: list[Point]
    width: float = 2.0
    closed: bool = False
    smooth: bool = True
    group: str = ""
    step: int = 1
    kind: StrokeKind = "guide"
    opacity: float = 1.0

    def __post_init__(self) -> None:
        self.points = [(float(p[0]), float(p[1])) for p in self.points]
        self.width = float(self.width)
        self.opacity = float(self.opacity)

    def length(self) -> float:
        total = 0.0
        for (x1, y1), (x2, y2) in zip(self.points, self.points[1:]):
            total += math.hypot(x2 - x1, y2 - y1)
        return total

    def bbox(self) -> tuple[float, float, float, float]:
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return min(xs), min(ys), max(xs), max(ys)


@dataclass
class Fill:
    """A filled polygon, optionally with holes (rendered with even-odd rule)."""

    points: list[Point]
    color: str
    holes: list[list[Point]] = field(default_factory=list)
    group: str = ""
    # Tone washes are translucent so the line work stays readable underneath;
    # flat colour fills keep the default of full opacity.
    opacity: float = 1.0
    step: int = 1

    def __post_init__(self) -> None:
        self.points = [(float(p[0]), float(p[1])) for p in self.points]
        self.holes = [[(float(p[0]), float(p[1])) for p in hole] for hole in self.holes]
        self.opacity = float(self.opacity)


@dataclass
class Step:
    index: int
    stage: str
    phase: str
    title: str
    instruction: str
    kind: StepKind = "construction"
    stroke_ids: list[str] = field(default_factory=list)
    new_stroke_ids: list[str] = field(default_factory=list)
    fills: list[Fill] = field(default_factory=list)
    include_photo: bool = False
    include_grid: bool = False
    # When True every stroke is rendered in the final graphite colour.
    ink: bool = False


@dataclass
class Context:
    """Everything stages need, plus the accumulated vector artwork."""

    image: np.ndarray  # RGB uint8, long edge <= LONG_EDGE
    original_size: tuple[int, int] = (0, 0)
    mask: np.ndarray | None = None  # uint8 {0, 255}, same size as image
    subject_type: str = "generic"
    style: str = "pencil"
    include_colour: bool = True
    step_count: int = 10
    grid_size: int = 12
    strokes: list[Stroke] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    palette: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def width(self) -> int:
        return int(self.image.shape[1])

    @property
    def height(self) -> int:
        return int(self.image.shape[0])

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height

    def add_strokes(self, strokes: list[Stroke], prefix: str) -> list[Stroke]:
        for i, stroke in enumerate(strokes, start=1):
            stroke.id = f"{prefix}{i:02d}"
            if not stroke.group:
                stroke.group = prefix
        self.strokes.extend(strokes)
        return strokes

    def stroke_map(self) -> dict[str, Stroke]:
        return {stroke.id: stroke for stroke in self.strokes}

    def subject_bbox(self) -> tuple[int, int, int, int]:
        """Tight bounding box of the subject mask, in pixels."""
        if self.mask is None or not self.mask.any():
            return 0, 0, self.width, self.height
        ys, xs = np.nonzero(self.mask)
        return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())

    def mask_bool(self) -> np.ndarray:
        if self.mask is None:
            return np.ones((self.height, self.width), dtype=bool)
        return self.mask > 0


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))
