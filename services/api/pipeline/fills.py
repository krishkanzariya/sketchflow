"""Convert quantised colour regions into vector fill polygons."""

from __future__ import annotations

import cv2
import numpy as np

from .context import Fill
from .imageops import contour_to_fill


def mask_to_fills(
    binary: np.ndarray,
    color: str,
    *,
    group: str,
    min_area_ratio: float = 0.0006,
    max_fills: int = 60,
    include_holes: bool = True,
) -> list[Fill]:
    """Extract outer contours (and optionally holes) from a binary region mask."""
    if binary.dtype != np.uint8:
        binary = binary.astype(np.uint8)
    binary = (binary > 0).astype(np.uint8) * 255
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if not contours or hierarchy is None:
        return []

    hierarchy = hierarchy[0]
    image_area = float(binary.shape[0] * binary.shape[1])
    min_area = image_area * min_area_ratio
    by_parent: dict[int, list[int]] = {}
    for index, node in enumerate(hierarchy):
        parent = int(node[3])
        if parent >= 0:
            by_parent.setdefault(parent, []).append(index)

    candidates: list[tuple[float, Fill]] = []
    for index, contour in enumerate(contours):
        if hierarchy[index][3] >= 0:
            continue  # holes are attached to their outer contour below
        area = cv2.contourArea(contour)
        if area < min_area:
            continue
        holes = [contours[child] for child in by_parent.get(index, [])] if include_holes else []
        fill = contour_to_fill(contour, color, holes=holes, epsilon_ratio=0.0025)
        if len(fill.points) >= 3:
            candidates.append((area, fill))

    candidates.sort(key=lambda item: item[0], reverse=True)
    fills = [fill for _, fill in candidates[:max_fills]]
    for fill in fills:
        fill.group = group
    return fills


def fill_area(fill: Fill) -> float:
    """Signed shoelace area of a fill's outer polygon."""
    points = fill.points
    if len(points) < 3:
        return 0.0
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def scale_fill(fill: Fill, factor: float) -> Fill:
    """Scale a fill extracted at working resolution to full image coordinates."""
    if abs(factor - 1.0) < 1e-9:
        return fill
    return Fill(
        points=[(x * factor, y * factor) for x, y in fill.points],
        color=fill.color,
        holes=[[(x * factor, y * factor) for x, y in hole] for hole in fill.holes],
        group=fill.group,
        opacity=fill.opacity,
    )
