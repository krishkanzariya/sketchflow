"""Perspective & vanishing-point detection for scenes and architecture.

Uses OpenCV LineSegmentDetector (LSD) + RANSAC pair-intersection voting to
detect 1-point, 2-point, or organic (no dominant straight-line families)
perspective, horizon line, and vanishing points.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from .context import Context, Point


@dataclass
class PerspectiveInfo:
    kind: str  # "one_point" | "two_point" | "organic"
    horizon_y: float
    vanishing_points: list[Point] = field(default_factory=list)
    segments: list[tuple[Point, Point]] = field(default_factory=list)


def _line_intersection(
    a1: Point, a2: Point, b1: Point, b2: Point
) -> Point | None:
    x1, y1 = a1
    x2, y2 = a2
    x3, y3 = b1
    x4, y4 = b2
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-6:
        return None
    px = ((x1 * y2 - y1 * x2) * (x3 - x4) - (x1 - x2) * (x3 * y4 - y3 * x4)) / denom
    py = ((x1 * y2 - y1 * x2) * (y3 - y4) - (y1 - y2) * (x3 * y4 - y3 * x4)) / denom
    if not (math.isfinite(px) and math.isfinite(py)):
        return None
    return (float(px), float(py))


def _point_to_line_dist(pt: Point, a: Point, b: Point) -> float:
    px, py = pt
    x1, y1 = a
    x2, y2 = b
    num = abs((y2 - y1) * px - (x2 - x1) * py + x2 * y1 - y2 * x1)
    den = math.hypot(y2 - y1, x2 - x1)
    return num / den if den > 1e-6 else 1e9


def _segment_angle_deg(a: Point, b: Point) -> float:
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180.0
    return ang


def _detect_segments(gray: np.ndarray, min_len: float) -> list[tuple[Point, Point, float]]:
    segments: list[tuple[Point, Point, float]] = []
    try:
        lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
        lines, _, _, _ = lsd.detect(gray)
        if lines is not None:
            for line in lines:
                x1, y1, x2, y2 = (float(v) for v in line[0])
                length = math.hypot(x2 - x1, y2 - y1)
                if length >= min_len:
                    segments.append(((x1, y1), (x2, y2), length))
    except cv2.error:
        edges = cv2.Canny(gray, 50, 150)
        lines = cv2.HoughLinesP(
            edges, 1, np.pi / 180.0, threshold=35, minLineLength=min_len, maxLineGap=10
        )
        if lines is not None:
            for line in lines:
                x1, y1, x2, y2 = (float(v) for v in line[0])
                length = math.hypot(x2 - x1, y2 - y1)
                segments.append(((x1, y1), (x2, y2), length))

    segments.sort(key=lambda item: item[2], reverse=True)
    return segments[:160]


def _ransac_vp(
    segs: list[tuple[Point, Point, float]],
    w: int,
    h: int,
    exclude_vp: Point | None = None,
) -> tuple[Point | None, list[int]]:
    if len(segs) < 4:
        return None, []
    rng = np.random.default_rng(42)
    best_vp: Point | None = None
    best_score = 0.0
    best_inliers: list[int] = []
    max_coord = max(w, h) * 4.5
    ang_thresh_rad = math.radians(4.5)

    n = len(segs)
    trials = min(180, n * (n - 1) // 2)
    for _ in range(trials):
        i, j = rng.choice(n, size=2, replace=False)
        a1, a2, _ = segs[i]
        b1, b2, _ = segs[j]
        if abs(_segment_angle_deg(a1, a2) - _segment_angle_deg(b1, b2)) < 6.0:
            continue
        cand = _line_intersection(a1, a2, b1, b2)
        if cand is None or abs(cand[0]) > max_coord or abs(cand[1]) > max_coord:
            continue
        if exclude_vp is not None and math.hypot(cand[0] - exclude_vp[0], cand[1] - exclude_vp[1]) < min(w, h) * 0.35:
            continue

        inliers: list[int] = []
        score = 0.0
        for idx, (p1, p2, length) in enumerate(segs):
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            dir_seg = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
            dir_vp = math.atan2(cand[1] - my, cand[0] - mx)
            diff = abs((dir_seg - dir_vp + math.pi / 2) % math.pi - math.pi / 2)
            if diff <= ang_thresh_rad:
                inliers.append(idx)
                score += length
        if score > best_score and len(inliers) >= 4:
            best_score = score
            best_vp = cand
            best_inliers = inliers

    return best_vp, best_inliers


def detect_perspective(context: Context, fallback_horizon_y: float) -> PerspectiveInfo:
    """Detect straight-line families, vanishing points, and perspective type."""
    cached = context.meta.get("_perspective")
    if isinstance(cached, PerspectiveInfo):
        return cached

    h, w = context.height, context.width
    gray = cv2.cvtColor(context.image, cv2.COLOR_RGB2GRAY)
    gray = cv2.bilateralFilter(gray, 7, 35, 35)
    min_len = max(22.0, min(w, h) * 0.045)
    all_segs = _detect_segments(gray, min_len=min_len)

    # Filter out nearly horizontal / nearly vertical segments when searching for VPs,
    # and count true verticals (86..94 deg) as architectural evidence so mountain
    # slopes don't trigger false vanishing points.
    sloped: list[tuple[Point, Point, float]] = []
    vertical_count = 0
    for p1, p2, length in all_segs:
        ang = _segment_angle_deg(p1, p2)
        if 86.0 <= ang <= 94.0:
            vertical_count += 1
        elif 8.0 <= ang <= 82.0 or 98.0 <= ang <= 172.0:
            sloped.append((p1, p2, length))

    vps: list[Point] = []
    min_inliers = 8 if vertical_count >= 3 else 14
    vp1, inliers1 = _ransac_vp(sloped, w, h)
    if vp1 is not None and len(inliers1) >= min_inliers:
        vps.append(vp1)
        remaining = [s for idx, s in enumerate(sloped) if idx not in set(inliers1)]
        vp2, inliers2 = _ransac_vp(remaining, w, h, exclude_vp=vp1)
        if vp2 is not None and len(inliers2) >= min_inliers:
            vps.append(vp2)

    horizon_y = float(fallback_horizon_y)
    if len(vps) == 2:
        kind = "two_point"
        horizon_y = float(np.clip((vps[0][1] + vps[1][1]) / 2.0, h * 0.15, h * 0.88))
    elif len(vps) == 1:
        kind = "one_point"
        horizon_y = float(np.clip(vps[0][1], h * 0.15, h * 0.88))
    else:
        kind = "organic"

    info = PerspectiveInfo(
        kind=kind,
        horizon_y=horizon_y,
        vanishing_points=vps,
        segments=[(p1, p2) for p1, p2, _ in all_segs[:60]],
    )
    context.meta["_perspective"] = info
    return info
