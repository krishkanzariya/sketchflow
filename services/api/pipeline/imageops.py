"""Small image-processing helpers shared by pipeline stages."""

from __future__ import annotations

import math

import cv2
import numpy as np

from .context import Fill, Point, Stroke


def to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image.astype(np.uint8)
    return cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)


def mask_bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        h, w = mask.shape[:2]
        return 0, 0, w, h
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def keep_largest_component(mask: np.ndarray) -> np.ndarray:
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        return mask
    # Component 0 is background; pick the largest foreground component.
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return np.where(labels == largest, 255, 0).astype(np.uint8)


def fill_holes(mask: np.ndarray) -> np.ndarray:
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(mask)
    if contours:
        cv2.drawContours(filled, contours, -1, 255, thickness=cv2.FILLED)
    return filled


def clean_mask(mask: np.ndarray, kernel_ratio: float = 0.01) -> np.ndarray:
    h, w = mask.shape[:2]
    k = max(3, int(round(min(h, w) * kernel_ratio)) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    return fill_holes(mask)


def simplify_points(points: np.ndarray | list[Point], epsilon: float) -> list[Point]:
    """Ramer-Douglas-Peucker, via OpenCV, returning native float tuples."""
    arr = np.asarray(points, dtype=np.float32).reshape(-1, 1, 2)
    if len(arr) < 3:
        return [(float(x), float(y)) for x, y in arr.reshape(-1, 2)]
    approx = cv2.approxPolyDP(arr, max(0.0, float(epsilon)), True)
    return [(float(x), float(y)) for x, y in approx.reshape(-1, 2)]


def chaikin(points: list[Point], iterations: int = 2, closed: bool = False) -> list[Point]:
    """Chaikin corner cutting, used for hand-drawn looking line art."""
    pts = list(points)
    if len(pts) < 3 or iterations <= 0:
        return pts
    for _ in range(iterations):
        if closed:
            pairs = list(zip(pts, pts[1:] + pts[:1]))
        else:
            pairs = list(zip(pts, pts[1:]))
        smoothed: list[Point] = []
        if not closed:
            smoothed.append(pts[0])
        for (x1, y1), (x2, y2) in pairs:
            smoothed.append((0.75 * x1 + 0.25 * x2, 0.75 * y1 + 0.25 * y2))
            smoothed.append((0.25 * x1 + 0.75 * x2, 0.25 * y1 + 0.75 * y2))
        if not closed:
            smoothed.append(pts[-1])
        # Collapse near-duplicate points so RDP and SVG paths stay tidy.
        deduped: list[Point] = []
        for p in smoothed:
            if not deduped or math.hypot(p[0] - deduped[-1][0], p[1] - deduped[-1][1]) > 1e-3:
                deduped.append(p)
        pts = deduped
    return pts


def ellipse_points(
    center: tuple[float, float],
    axes: tuple[float, float],
    angle_deg: float,
    count: int = 72,
) -> list[Point]:
    cx, cy = center
    a, b = max(axes[0], 1e-3), max(axes[1], 1e-3)
    theta = math.radians(angle_deg)
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    points: list[Point] = []
    for i in range(count):
        t = 2 * math.pi * i / count
        x = a * math.cos(t)
        y = b * math.sin(t)
        points.append((cx + x * cos_t - y * sin_t, cy + x * sin_t + y * cos_t))
    return points


def contours_to_strokes(
    mask: np.ndarray,
    *,
    min_area_ratio: float = 0.004,
    epsilon_ratio: float = 0.012,
    width: float = 2.0,
    closed: bool = True,
    max_strokes: int = 12,
    smooth: bool = False,
) -> list[Stroke]:
    """Extract simplified outline strokes from a binary mask."""
    if mask.dtype != np.uint8:
        mask = mask.astype(np.uint8)
    binary = (mask > 0).astype(np.uint8) * 255
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return []
    image_area = float(mask.shape[0] * mask.shape[1])
    candidates = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area / image_area < min_area_ratio:
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = simplify_points(contour, epsilon_ratio * perimeter)
        if len(approx) < 3:
            continue
        candidates.append((area, approx))
    candidates.sort(key=lambda item: item[0], reverse=True)
    return [
        Stroke(id="", points=approx, width=width, closed=closed, smooth=smooth)
        for _, approx in candidates[:max_strokes]
    ]


def contour_to_fill(
    contour: np.ndarray,
    color: str,
    *,
    epsilon_ratio: float = 0.004,
    holes: list[np.ndarray] | None = None,
) -> Fill:
    perimeter = cv2.arcLength(contour, True)
    points = simplify_points(contour, epsilon_ratio * perimeter)
    hole_points: list[list[Point]] = []
    for hole in holes or []:
        hole_perimeter = cv2.arcLength(hole, True)
        hp = simplify_points(hole, epsilon_ratio * hole_perimeter)
        if len(hp) >= 3:
            hole_points.append(hp)
    return Fill(points=points, color=color, holes=hole_points)


def order_strokes(strokes: list[Stroke]) -> list[Stroke]:
    """Large shapes first; then top-left to bottom-right for same-scale work."""
    def key(stroke: Stroke) -> tuple[float, float, float]:
        x0, y0, x1, y1 = stroke.bbox()
        size = max(x1 - x0, y1 - y0)
        return (-size, y0, x0)

    return sorted(strokes, key=key)


def estimate_line_width(context, style: str = "pencil") -> float:
    base = min(context.width, context.height) / 620.0
    if style == "ink":
        return max(1.8, base * 2.6)
    return max(1.3, base * 1.9)


def resample_polyline(points: list[Point], step_px: float = 6.0) -> list[Point]:
    """Resample a polyline roughly every ``step_px`` pixels."""
    if len(points) < 2:
        return points
    out: list[Point] = [points[0]]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        dist = math.hypot(x2 - x1, y2 - y1)
        count = max(1, int(dist // step_px))
        for i in range(1, count + 1):
            t = i / (count + 1)
            out.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
        out.append((x2, y2))
    return out
