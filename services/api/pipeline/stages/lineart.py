"""Line-art stage: stylised edge extraction plus vectorisation.

XDoG (extended difference of Gaussians) gives soft, ink-like edges. The result
is masked to the subject, cleaned and converted to simplified contour strokes.
A guaranteed silhouette stroke keeps the drawing readable even when the edge
map has gaps. If XDoG collapses on a low-contrast photo we fall back to Canny.
"""

from __future__ import annotations

import math

import cv2
import numpy as np
from skimage.morphology import skeletonize

from ..context import Context, Point, Stroke
from ..imageops import (
    chaikin,
    estimate_line_width,
    order_strokes,
    simplify_points,
    to_gray,
)
from ..landmarks_mp import mp_landmarks
from ..skeleton import trace_skeleton


def _xdog_ink(gray: np.ndarray, mask: np.ndarray) -> np.ndarray:
    gray_f = gray.astype(np.float32) / 255.0
    g1 = cv2.GaussianBlur(gray_f, (0, 0), 1.0)
    g2 = cv2.GaussianBlur(gray_f, (0, 0), 1.8)
    diff = g1 - g2

    values = diff[mask]
    if values.size == 0:
        return np.zeros_like(gray, dtype=np.uint8)

    # The dark side of each edge becomes ink. Use a low percentile so only
    # strong edges survive; texture noise falls below the threshold.
    threshold = float(np.percentile(values, 7))
    threshold = min(threshold, -0.003)
    ink = (diff < threshold) & mask

    coverage = float(ink.sum()) / max(1, int(mask.sum()))
    if coverage > 0.11:
        threshold = float(np.percentile(values, 4))
        threshold = min(threshold, -0.005)
        ink = (diff < threshold) & mask
    return (ink.astype(np.uint8)) * 255


def _canny_ink(gray: np.ndarray, mask: np.ndarray) -> np.ndarray:
    blurred = cv2.GaussianBlur(gray, (5, 5), 1.2)
    median = float(np.median(blurred))
    lower = int(max(12, 0.5 * median))
    upper = int(min(240, max(lower + 30, 1.1 * median)))
    edges = cv2.Canny(blurred, lower, upper)
    return cv2.bitwise_and(edges, mask)


def _filter_components(ink: np.ndarray, min_area: int) -> np.ndarray:
    count, labels, stats, _ = cv2.connectedComponentsWithStats((ink > 0).astype(np.uint8), connectivity=8)
    if count <= 1:
        return ink
    keep = np.zeros_like(ink)
    for label in range(1, count):
        if int(stats[label, cv2.CC_STAT_AREA]) >= min_area:
            keep[labels == label] = 255
    return keep


def _simplify_open(points: list[Point], epsilon: float) -> list[Point]:
    arr = np.asarray(points, dtype=np.float32).reshape(-1, 1, 2)
    if len(arr) < 3:
        return points
    approx = cv2.approxPolyDP(arr, max(0.0, float(epsilon)), False)
    return [(float(x), float(y)) for x, y in approx.reshape(-1, 2)]


def _silhouette_stroke(context: Context, width: float) -> list[Stroke]:
    """Guarantee a clean outer contour per detected object, even where XDoG has gaps.

    For places the mask is the whole frame, so a silhouette would just be the
    image border - skip it there.
    """
    if context.mask is None or context.subject_type == "place":
        return []
    object_masks: list[np.ndarray] = context.meta.get("object_masks") or [context.mask]
    strokes: list[Stroke] = []
    for obj_mask in object_masks[:12]:
        if obj_mask is None or not obj_mask.any():
            continue
        binary = (obj_mask > 0).astype(np.uint8) * 255
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        largest = max(contours, key=cv2.contourArea)
        perimeter = cv2.arcLength(largest, True)
        points = simplify_points(largest, 0.004 * perimeter)
        if len(points) < 3:
            continue
        points = chaikin(points, iterations=1, closed=True)
        sil_factor = 1.45 if context.style == "ink" else 1.05
        strokes.append(
            Stroke(id="", points=points, width=width * sil_factor, closed=True, smooth=True, group="lineart")
        )
    return strokes


def _skeleton_strokes(ink: np.ndarray, context: Context, width: float, max_strokes: int) -> list[Stroke]:
    """Trace 1-px skeletons into clean open polylines instead of double-walled loops."""
    skel = skeletonize(ink > 0)
    diagonal = float(np.hypot(context.width, context.height))
    min_length = max(12.0, diagonal * 0.012)
    raw_paths = trace_skeleton(skel, min_length=min_length, max_paths=max_strokes * 2)
    if not raw_paths:
        return []

    scored: list[tuple[float, list[Point]]] = []
    for path in raw_paths:
        length = sum(math.hypot(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in zip(path, path[1:]))
        if length < min_length:
            continue
        simplified = _simplify_open(path, max(1.0, min(2.6, length * 0.015)))
        if len(simplified) >= 2:
            scored.append((length, simplified))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        Stroke(id="", points=pts, width=width * 0.85, closed=False, smooth=False, group="lineart")
        for _, pts in scored[:max_strokes]
    ]


def _face_organ_strokes(context: Context, width: float) -> list[Stroke]:
    if context.subject_type != "person":
        return []
    mp_face, _ = mp_landmarks(context)
    if mp_face is None:
        return []
    strokes: list[Stroke] = []
    for pts, closed, factor in (
        (mp_face.left_brow, False, 0.90),
        (mp_face.right_brow, False, 0.90),
        (mp_face.left_eye, True, 0.85),
        (mp_face.right_eye, True, 0.85),
        (mp_face.nose_bridge, False, 0.72),
        (mp_face.nose_base, False, 0.80),
        (mp_face.lips_outer, True, 0.85),
        (mp_face.lips_part, False, 0.78),
    ):
        if len(pts) >= 2:
            strokes.append(
                Stroke(id="", points=pts, width=width * factor, closed=closed, smooth=False, group="lineart")
            )
    return strokes


def _vectorise(ink: np.ndarray, context: Context) -> list[Stroke]:
    width = estimate_line_width(context, context.style)
    silhouette = _silhouette_stroke(context, width)
    organs = _face_organ_strokes(context, width)
    details = _skeleton_strokes(ink, context, width, max_strokes=max(60, 160 - len(silhouette) - len(organs))) if ink.any() else []
    strokes = silhouette + organs + details
    return order_strokes(strokes)


def build_lineart(context: Context) -> list[Stroke]:
    gray = to_gray(context.image)
    # Bilateral filter suppresses high-frequency shirt stripes, skin pores, and fur
    # noise while preserving strong structural boundaries.
    gray = cv2.bilateralFilter(gray, 9, 45, 45)
    mask_bool = context.mask_bool()
    mask = (mask_bool.astype(np.uint8)) * 255

    # Slight local contrast so faint outlines in flat phone photos survive.
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)

    ink = _xdog_ink(enhanced, mask_bool)
    coverage = float(ink.sum()) / 255.0 / max(1, int(mask_bool.sum()))
    if coverage < 0.0015 or coverage > 0.12:
        ink = _canny_ink(gray, mask)
    ink = cv2.bitwise_and(ink, mask)
    # Only remove true specks; thin edge chains are the line art, not noise.
    ink = _filter_components(ink, max(3, int(gray.size * 0.000012)))
    # Bridge one-pixel gaps so contours become continuous strokes.
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    return _vectorise(ink, context)
