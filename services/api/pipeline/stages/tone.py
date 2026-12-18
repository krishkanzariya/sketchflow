"""Tonal shading: posterise the subject into a few value blocks.

Quantisation happens at a reduced resolution and the resulting polygons are
scaled back up. That keeps regions clean and broad instead of producing noisy
pixel-level patches, and it makes vectorisation much faster.
"""

from __future__ import annotations

import math

import cv2
import numpy as np
from skimage.filters import threshold_multiotsu

from ..context import Context, Fill, Stroke
from ..fills import fill_area, mask_to_fills, scale_fill
from ..imageops import estimate_line_width, to_gray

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
    try:
        cuts = threshold_multiotsu(values, classes=levels)
    except Exception:  # noqa: BLE001 - flat/low-variance image fallback
        cuts = np.percentile(values, np.linspace(0, 100, levels + 1)[1:-1])
    quantised = np.digitize(gray, cuts, right=False).astype(np.int16)
    quantised[~mask] = -1

    kernel = np.ones((3, 3), np.uint8)
    fills: list[Fill] = []
    # Only fill the shadow side (darkest 2 Otsu classes) as flat shadow shapes;
    # the lit side remains paper white and halftones are modelled by hatching.
    for level in range(min(2, levels)):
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
        region = cv2.dilate(region, kernel, iterations=1)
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

    # Solid, hole-free polygons must be painted large-to-small so nested
    # regions and dark accents land on top of their enclosing masses.
    fills.sort(key=fill_area, reverse=True)
    return fills[:140]


def _clipped_hatch_lines(
    region_mask: np.ndarray,
    *,
    angle_deg: float,
    spacing_px: float,
    upscale: float,
    width: float,
    opacity: float,
    group: str,
    min_len_px: float = 12.0,
    max_strokes: int = 120,
) -> list[Stroke]:
    """Generate parallel hatch strokes clipped strictly inside ``region_mask``."""
    h, w = region_mask.shape[:2]
    if not region_mask.any():
        return []
    center = (w / 2.0, h / 2.0)
    rot_m = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    inv_m = cv2.getRotationMatrix2D(center, -angle_deg, 1.0)

    diag = int(math.ceil(math.hypot(w, h)))
    pad_x = max(0, (diag - w) // 2)
    pad_y = max(0, (diag - h) // 2)

    rot_m_shift = rot_m.copy()
    rot_m_shift[0, 2] += pad_x
    rot_m_shift[1, 2] += pad_y

    rotated = cv2.warpAffine(
        (region_mask > 0).astype(np.uint8) * 255,
        rot_m_shift,
        (diag, diag),
        flags=cv2.INTER_NEAREST,
    )

    step = max(3, int(round(spacing_px)))
    strokes: list[Stroke] = []
    min_work_len = max(4.0, min_len_px / max(1.0, upscale))

    for y in range(0, diag, step):
        row = rotated[y] > 0
        if not row.any():
            continue
        padded = np.concatenate([[False], row, [False]])
        edges = np.flatnonzero(padded[1:] != padded[:-1])
        for x0, x1 in zip(edges[::2], edges[1::2]):
            if (x1 - x0) < min_work_len:
                continue
            p0 = np.array([x0 - pad_x, y - pad_y, 1.0], dtype=np.float64)
            p1 = np.array([x1 - 1 - pad_x, y - pad_y, 1.0], dtype=np.float64)
            o0 = inv_m @ p0
            o1 = inv_m @ p1
            strokes.append(
                Stroke(
                    id="",
                    points=[(float(o0[0] * upscale), float(o0[1] * upscale)), (float(o1[0] * upscale), float(o1[1] * upscale))],
                    width=width,
                    closed=False,
                    smooth=False,
                    group=group,
                    opacity=opacity,
                )
            )
            if len(strokes) >= max_strokes:
                return strokes
    return strokes


def build_hatching(context: Context) -> tuple[list[Stroke], list[Stroke]]:
    """Build clipped form-shading hatch strokes and darkest-5% accent strokes."""
    image, mask, upscale = _work_image(context)
    if not mask.any():
        return [], []

    gray = to_gray(image)
    gray = cv2.bilateralFilter(gray, 9, 45, 45)
    gray = cv2.medianBlur(gray, 5)
    values = gray[mask]
    if values.size < 20:
        return [], []

    levels = {6: 3, 10: 4, 14: 5}.get(context.step_count, 4)
    try:
        cuts = threshold_multiotsu(values, classes=levels)
    except Exception:  # noqa: BLE001
        cuts = np.percentile(values, np.linspace(0, 100, levels + 1)[1:-1])
    quantised = np.digitize(gray, cuts, right=False).astype(np.int16)

    base_w = estimate_line_width(context, context.style)
    kernel = np.ones((3, 3), np.uint8)
    hatching: list[Stroke] = []

    # Mid-dark shadow band: single-direction parallel hatching
    mid_shadow = ((quantised <= 1) & mask).astype(np.uint8) * 255
    mid_shadow = cv2.morphologyEx(mid_shadow, cv2.MORPH_OPEN, kernel)
    hatching.extend(
        _clipped_hatch_lines(
            mid_shadow,
            angle_deg=38.0,
            spacing_px=max(5.0, 9.0 / upscale),
            upscale=upscale,
            width=base_w * 0.55,
            opacity=0.45 if context.style == "pencil" else 0.65,
            group="hatching",
            max_strokes=90,
        )
    )

    # Core shadow band: perpendicular cross-hatching
    core_shadow = ((quantised == 0) & mask).astype(np.uint8) * 255
    core_shadow = cv2.morphologyEx(core_shadow, cv2.MORPH_OPEN, kernel)
    hatching.extend(
        _clipped_hatch_lines(
            core_shadow,
            angle_deg=-52.0,
            spacing_px=max(4.5, 7.5 / upscale),
            upscale=upscale,
            width=base_w * 0.62,
            opacity=0.55 if context.style == "pencil" else 0.78,
            group="hatching",
            max_strokes=70,
        )
    )

    # Darkest 5% accents for Step 10 Finish
    dark_thresh = float(np.percentile(values, 5))
    accents_mask = ((gray <= dark_thresh) & mask).astype(np.uint8) * 255
    accents_mask = cv2.morphologyEx(accents_mask, cv2.MORPH_OPEN, kernel)
    accents = _clipped_hatch_lines(
        accents_mask,
        angle_deg=38.0,
        spacing_px=max(3.5, 5.5 / upscale),
        upscale=upscale,
        width=base_w * 0.78,
        opacity=0.72 if context.style == "pencil" else 0.92,
        group="accents",
        max_strokes=45,
    )
    return hatching, accents


def _fill_luminance(hex_color: str) -> int:
    value = hex_color.lstrip("#")
    if len(value) != 6:
        return 0
    r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    return int(0.299 * r + 0.587 * g + 0.114 * b)
