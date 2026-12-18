"""Geometric primitive fitting for object-level drawing construction.

Fits clean, non-wobbly geometric primitives (circle, ellipse, rotated rectangle,
triangle, simplified polygon, and straight axis/edge lines) to each detected
object mask so early drawing steps look like an artist's construction pass.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .context import Point, Stroke
from .imageops import ellipse_points, simplify_points


@dataclass
class FittedPrimitive:
    """Result of fitting a geometric primitive to an object mask."""

    kind: str  # "circle" | "ellipse" | "rectangle" | "triangle" | "polygon"
    points: list[Point]
    iou: float
    bbox: tuple[int, int, int, int]
    center: Point
    axes: tuple[Point, Point]  # major axis endpoints (p1, p2)
    minor_axis: tuple[Point, Point]  # minor axis endpoints (p1, p2)


def _mask_iou(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    inter = int(np.count_nonzero(mask_a & mask_b))
    union = int(np.count_nonzero(mask_a | mask_b))
    return float(inter) / float(union) if union > 0 else 0.0


def _rasterize_poly(shape: tuple[int, int], points: list[Point]) -> np.ndarray:
    canvas = np.zeros(shape, dtype=bool)
    if len(points) < 3:
        return canvas
    pts = np.round(np.asarray(points, dtype=np.float32)).astype(np.int32).reshape(-1, 1, 2)
    buf = np.zeros(shape, dtype=np.uint8)
    cv2.fillPoly(buf, [pts], 255)
    return buf > 0


def _fit_circle(contour: np.ndarray, mask_bool: np.ndarray) -> tuple[list[Point], float]:
    moments = cv2.moments(contour)
    if moments["m00"] > 1e-6:
        cx = moments["m10"] / moments["m00"]
        cy = moments["m01"] / moments["m00"]
        area = float(moments["m00"])
        r = math.sqrt(area / math.pi)
    else:
        (cx, cy), r = cv2.minEnclosingCircle(contour)
    r = max(2.0, float(r))
    pts = ellipse_points((float(cx), float(cy)), (r, r), 0.0, count=64)
    iou = _mask_iou(mask_bool, _rasterize_poly(mask_bool.shape, pts))
    return pts, iou


def _fit_ellipse(contour: np.ndarray, mask_bool: np.ndarray) -> tuple[list[Point], float] | None:
    if len(contour) < 5:
        return None
    try:
        (cx, cy), (w, h), angle = cv2.fitEllipse(contour)
    except cv2.error:
        return None
    if w < 2 or h < 2 or not (math.isfinite(cx) and math.isfinite(cy)):
        return None
    pts = ellipse_points((float(cx), float(cy)), (float(w) / 2.0, float(h) / 2.0), float(angle), count=64)
    iou = _mask_iou(mask_bool, _rasterize_poly(mask_bool.shape, pts))
    return pts, iou


def _fit_rect(contour: np.ndarray, mask_bool: np.ndarray) -> tuple[list[Point], float]:
    rect = cv2.minAreaRect(contour)
    box = cv2.boxPoints(rect)
    pts = [(float(x), float(y)) for x, y in box]
    iou = _mask_iou(mask_bool, _rasterize_poly(mask_bool.shape, pts))
    return pts, iou


def _fit_triangle(contour: np.ndarray, mask_bool: np.ndarray) -> tuple[list[Point], float] | None:
    try:
        _, tri = cv2.minEnclosingTriangle(contour.astype(np.float32))
    except cv2.error:
        return None
    if tri is None or len(tri) < 3:
        return None
    pts = [(float(p[0][0]), float(p[0][1])) for p in tri]
    iou = _mask_iou(mask_bool, _rasterize_poly(mask_bool.shape, pts))
    return pts, iou


def _fit_polygon(contour: np.ndarray, mask_bool: np.ndarray, eps_ratio: float = 0.03) -> tuple[list[Point], float]:
    perimeter = cv2.arcLength(contour, True)
    pts = simplify_points(contour, max(2.0, perimeter * eps_ratio))
    if len(pts) < 3:
        return _fit_rect(contour, mask_bool)
    iou = _mask_iou(mask_bool, _rasterize_poly(mask_bool.shape, pts))
    return pts, iou


def _object_axes(mask_bool: np.ndarray) -> tuple[Point, tuple[Point, Point], tuple[Point, Point]]:
    """Compute centroid and major/minor PCA axis endpoints clipped to mask extent."""
    ys, xs = np.nonzero(mask_bool)
    if len(xs) < 2:
        h, w = mask_bool.shape
        cx, cy = w / 2.0, h / 2.0
        return (cx, cy), ((0.0, cy), (float(w), cy)), ((cx, 0.0), (cx, float(h)))

    pts = np.column_stack([xs, ys]).astype(np.float32)
    mean = pts.mean(axis=0)
    cx, cy = float(mean[0]), float(mean[1])
    centered = pts - mean
    cov = np.cov(centered.T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    major_vec = eigvecs[:, int(np.argmax(eigvals))]
    minor_vec = eigvecs[:, int(np.argmin(eigvals))]

    proj_major = centered @ major_vec
    proj_minor = centered @ minor_vec
    maj_min, maj_max = float(proj_major.min()), float(proj_major.max())
    min_min, min_max = float(proj_minor.min()), float(proj_minor.max())

    p_maj_1 = (cx + float(major_vec[0]) * maj_min, cy + float(major_vec[1]) * maj_min)
    p_maj_2 = (cx + float(major_vec[0]) * maj_max, cy + float(major_vec[1]) * maj_max)
    p_min_1 = (cx + float(minor_vec[0]) * min_min, cy + float(minor_vec[1]) * min_min)
    p_min_2 = (cx + float(minor_vec[0]) * min_max, cy + float(minor_vec[1]) * min_max)
    return (cx, cy), (p_maj_1, p_maj_2), (p_min_1, p_min_2)


def fit_best_primitive(
    mask: np.ndarray,
    *,
    fit_threshold: float = 0.55,
) -> FittedPrimitive | None:
    """Fit the best geometric primitive (circle, ellipse, rect, triangle, polygon) to a mask."""
    mask_bool = mask > 0
    if not mask_bool.any():
        return None
    binary = mask_bool.astype(np.uint8) * 255
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    largest = max(contours, key=cv2.contourArea)
    if cv2.contourArea(largest) < 25:
        return None

    ys, xs = np.nonzero(mask_bool)
    bbox = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
    center, major_axis, minor_axis = _object_axes(mask_bool)

    candidates: list[tuple[str, list[Point], float, float]] = []
    # (kind, points, iou, simplicity_bonus)
    c_pts, c_iou = _fit_circle(largest, mask_bool)
    candidates.append(("circle", c_pts, c_iou, 0.03))

    e_fit = _fit_ellipse(largest, mask_bool)
    if e_fit is not None:
        candidates.append(("ellipse", e_fit[0], e_fit[1], 0.02))

    r_pts, r_iou = _fit_rect(largest, mask_bool)
    candidates.append(("rectangle", r_pts, r_iou, 0.025))

    t_fit = _fit_triangle(largest, mask_bool)
    if t_fit is not None:
        candidates.append(("triangle", t_fit[0], t_fit[1], 0.02))

    p_pts, p_iou = _fit_polygon(largest, mask_bool, eps_ratio=0.035)
    candidates.append(("polygon", p_pts, p_iou, 0.0))

    best_kind, best_pts, best_iou, _ = max(
        candidates,
        key=lambda item: item[2] + item[3],
    )
    if best_iou < fit_threshold:
        # Fall back to a clean medium-detail polygon if no basic primitive fits well.
        best_pts, best_iou = _fit_polygon(largest, mask_bool, eps_ratio=0.02)
        best_kind = "polygon"

    return FittedPrimitive(
        kind=best_kind,
        points=best_pts,
        iou=best_iou,
        bbox=bbox,
        center=center,
        axes=major_axis,
        minor_axis=minor_axis,
    )


def extract_straight_lines(
    gray: np.ndarray,
    mask: np.ndarray | None = None,
    *,
    min_length: float = 24.0,
    max_lines: int = 24,
) -> list[tuple[Point, Point]]:
    """Detect dominant straight line segments using OpenCV LSD (fallback HoughLinesP)."""
    work = gray if mask is None else cv2.bitwise_and(gray, mask)
    segments: list[tuple[float, Point, Point]] = []
    try:
        lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
        lines, _, _, _ = lsd.detect(work)
        if lines is not None:
            for line in lines:
                x1, y1, x2, y2 = (float(v) for v in line[0])
                length = math.hypot(x2 - x1, y2 - y1)
                if length >= min_length:
                    segments.append((length, (x1, y1), (x2, y2)))
    except cv2.error:
        edges = cv2.Canny(work, 60, 160)
        lines = cv2.HoughLinesP(
            edges, 1, np.pi / 180.0, threshold=40, minLineLength=min_length, maxLineGap=8
        )
        if lines is not None:
            for line in lines:
                x1, y1, x2, y2 = (float(v) for v in line[0])
                length = math.hypot(x2 - x1, y2 - y1)
                segments.append((length, (x1, y1), (x2, y2)))

    segments.sort(key=lambda item: item[0], reverse=True)
    return [(a, b) for _, a, b in segments[:max_lines]]


def primitive_to_stroke(prim: FittedPrimitive, width: float, group: str) -> Stroke:
    """Convert a FittedPrimitive to a crisp, non-wobbly Stroke."""
    return Stroke(
        id="",
        points=prim.points,
        width=width,
        closed=True,
        smooth=False,
        group=group,
    )
