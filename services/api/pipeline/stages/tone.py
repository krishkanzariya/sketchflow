"""Tonal shading: posterise the subject into a few value blocks.

Quantisation happens at a reduced resolution and the resulting polygons are
scaled back up. That keeps regions clean and broad instead of producing noisy
pixel-level patches, and it makes vectorisation much faster.
"""

from __future__ import annotations

import cv2
import numpy as np

from ..context import Context, Fill
from ..fills import fill_area, mask_to_fills, scale_fill
from ..imageops import to_gray

# Warm graphite values, dark to light. The lightest value is left as paper.
VALUE_COLORS = ["#57534e", "#7c7772", "#a8a29e", "#d6d3d1", "#e7e5e4"]
# Translucent washes: pencil shading should tint the paper, not hide the line
# work underneath it.
VALUE_OPACITY = [0.30, 0.23, 0.17, 0.12, 0.08]


def _work_image(context: Context, long_edge: int = 560) -> tuple[np.ndarray, np.ndarray, float]:
    h, w = context.height, context.width
    scale = min(1.0, long_edge / max(h, w))
    if scale >= 0.999:
        return context.image, context.mask_bool(), 1.0
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    image = cv2.resize(context.image, size, interpolation=cv2.INTER_AREA)
    mask = cv2.resize(context.mask_bool().astype(np.uint8), size, interpolation=cv2.INTER_NEAREST) > 0
    return image, mask, 1.0 / scale


def build_tone(context: Context, levels: int | None = None) -> list[Fill]:
    if levels is None:
        levels = {6: 3, 10: 4, 14: 5}.get(context.step_count, 4)
    levels = max(2, min(levels, len(VALUE_COLORS)))

    image, mask, upscale = _work_image(context)
    if not mask.any():
        return []

    gray = to_gray(image)
    gray = cv2.bilateralFilter(gray, 9, 45, 45)
    gray = cv2.medianBlur(gray, 5)

    values = gray[mask]
    cuts = np.percentile(values, np.linspace(0, 100, levels + 1)[1:-1])
    quantised = np.digitize(gray, cuts, right=False).astype(np.int16)
    quantised[~mask] = -1

    kernel = np.ones((3, 3), np.uint8)
    fills: list[Fill] = []
    for level in range(levels):
        color = VALUE_COLORS[level] if level < len(VALUE_COLORS) else VALUE_COLORS[-1]
        opacity = VALUE_OPACITY[level] if level < len(VALUE_OPACITY) else VALUE_OPACITY[-1]
        if context.style == "ink":
            # Ink style uses bolder, higher-contrast shadow washes in darks.
            opacity = min(0.55, opacity * 1.55) if level <= 1 else opacity * 0.55
        region = ((quantised == level) & mask).astype(np.uint8) * 255
        if not region.any():
            continue
        region = cv2.morphologyEx(region, cv2.MORPH_OPEN, kernel)
        region = cv2.morphologyEx(region, cv2.MORPH_CLOSE, kernel)
        region = cv2.dilate(region, kernel, iterations=2)
        region = cv2.bitwise_and(region, mask.astype(np.uint8) * 255)
        region_fills = mask_to_fills(
            region,
            color,
            group="tone",
            min_area_ratio=0.0012,
            max_fills=35,
            include_holes=False,
        )
        for fill in region_fills:
            fill.opacity = opacity
        fills.extend(scale_fill(fill, upscale) for fill in region_fills)

    # A light base wash under the value blocks prevents paper-coloured cracks
    # between separately simplified polygons.
    base = mask_to_fills(
        (mask.astype(np.uint8) * 255),
        VALUE_COLORS[levels - 1],
        group="tone",
        min_area_ratio=0.0,
        max_fills=1,
        include_holes=False,
    )
    for fill in base:
        fill.opacity = 0.10
    fills.extend(scale_fill(fill, upscale) for fill in base)

    # Solid, hole-free polygons must be painted large-to-small so nested
    # regions and dark accents land on top of their enclosing masses.
    fills.sort(key=fill_area, reverse=True)
    return fills[:140]


def _fill_luminance(hex_color: str) -> int:
    value = hex_color.lstrip("#")
    if len(value) != 6:
        return 0
    r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    return int(0.299 * r + 0.587 * g + 0.114 * b)
