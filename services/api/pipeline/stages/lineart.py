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
    """Guarantee clean open outer contour strokes per detected object.

    For places the mask is the whole frame, so a silhouette would just be the
    image border - skip it there. Splits each closed contour into two open
    strokes (top-to-bottom left & right) so line art uses open strokes only.
    """
    if context.mask is None or context.subject_type == "place":
        return []
    object_masks: list[np.ndarray] = context.meta.get("object_masks") or [context.mask]
    strokes: list[Stroke] = []
    sil_factor = 1.45 if context.style == "ink" else 1.05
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
        if len(points) < 4:
            continue
        points = chaikin(points, iterations=1, closed=True)
        # Split at topmost and bottommost points into two open strokes
        top_i = min(range(len(points)), key=lambda i: points[i][1])
        rotated = points[top_i:] + points[:top_i]
        bot_i = max(range(len(rotated)), key=lambda i: rotated[i][1])
        if 1 <= bot_i < len(rotated) - 1:
            part_a = rotated[: bot_i + 1]
            part_b = [rotated[0]] + list(reversed(rotated[bot_i:]))
            for part in (part_a, part_b):
                if len(part) >= 2:
                    strokes.append(
                        Stroke(id="", points=part, width=width * sil_factor, closed=False, smooth=True, group="lineart")
                    )
        else:
            strokes.append(
                Stroke(id="", points=rotated, width=width * sil_factor, closed=False, smooth=True, group="lineart")
            )
    return strokes


def _merge_collinear_strokes(
    paths: list[list[Point]],
    *,
    max_gap: float = 14.0,
    max_angle_deg: float = 32.0,
) -> list[list[Point]]:
    """Join fragmented skeleton paths whose endpoints are close and aligned."""
    if len(paths) <= 1:
        return paths
    cos_thresh = math.cos(math.radians(max_angle_deg))
    remaining = [list(p) for p in paths if len(p) >= 2]
    merged: list[list[Point]] = []

    def end_dir(pts: list[Point], at_start: bool) -> Point:
        a, b = (pts[1], pts[0]) if at_start else (pts[-2], pts[-1])
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1.0
        return (dx / n, dy / n)

    while remaining:
        cur = remaining.pop(0)
        changed = True
        while changed and remaining:
            changed = False
            c_dir_end = end_dir(cur, at_start=False)
            c_dir_start = end_dir(cur, at_start=True)
            best_idx = -1
            best_mode = ""  # "ee", "es", "se", "ss"
            best_dist = max_gap

            for i, cand in enumerate(remaining):
                for mode, p_cur, p_cand, d_cur, d_cand in (
                    ("es", cur[-1], cand[0], c_dir_end, end_dir(cand, at_start=True)),
                    ("ee", cur[-1], cand[-1], c_dir_end, end_dir(cand, at_start=False)),
                    ("se", cur[0], cand[-1], c_dir_start, end_dir(cand, at_start=False)),
                    ("ss", cur[0], cand[0], c_dir_start, end_dir(cand, at_start=True)),
                ):
                    dist = math.hypot(p_cand[0] - p_cur[0], p_cand[1] - p_cur[1])
                    if dist > best_dist:
                        continue
                    # Dot product of outward cur tangent and inward cand tangent
                    dot = -(d_cur[0] * d_cand[0] + d_cur[1] * d_cand[1])
                    if dot >= cos_thresh:
                        best_dist = dist
                        best_idx = i
                        best_mode = mode

            if best_idx >= 0:
                cand = remaining.pop(best_idx)
                if best_mode == "es":
                    cur = cur + cand
                elif best_mode == "ee":
                    cur = cur + list(reversed(cand))
                elif best_mode == "se":
                    cur = cand + cur
                else:
                    cur = list(reversed(cand)) + cur
                changed = True
        merged.append(cur)
    return merged


def _skeleton_strokes(ink: np.ndarray, context: Context, width: float, max_strokes: int) -> list[Stroke]:
    """Trace 1-px skeletons into clean, bridged open polylines."""
    skel = skeletonize(ink > 0)
    diagonal = float(np.hypot(context.width, context.height))
    is_place = context.subject_type == "place"
    min_raw = max(10.0, diagonal * (0.018 if is_place else 0.010))
    raw_paths = trace_skeleton(skel, min_length=min_raw, max_paths=max_strokes * 3)
    if not raw_paths:
        return []

    bridged = _merge_collinear_strokes(raw_paths, max_gap=16.0 if is_place else 13.0)
    min_length = max(24.0, diagonal * 0.024) if is_place else max(14.0, diagonal * 0.013)

    scored: list[tuple[float, list[Point]]] = []
    for path in bridged:
        length = sum(math.hypot(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in zip(path, path[1:]))
        if length < min_length:
            continue
        eps = max(1.2, min(3.2, length * 0.015))
        simplified = _simplify_open(path, eps)
        if len(simplified) >= 2:
            scored.append((length, simplified))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        Stroke(
            id="",
            points=pts,
            width=width * (0.90 if length > diagonal * 0.12 else 0.78),
            closed=False,
            smooth=len(pts) >= 3,
            group="lineart",
        )
        for length, pts in scored[:max_strokes]
    ]


def _perspective_line_strokes(context: Context, width: float) -> list[Stroke]:
    """Extract VP-snapped architectural straight lines for place scenes."""
    if context.subject_type != "place":
        return []
    from ..perspective import detect_perspective

    persp = context.meta.get("_perspective")
    if persp is None:
        persp = detect_perspective(context, context.height * 0.5)
    if persp.kind == "organic" or not persp.segments:
        return []

    strokes: list[Stroke] = []
    vps = persp.vanishing_points
    snap_rad = math.radians(4.0)
    for a, b in persp.segments[:36]:
        p1, p2 = a, b
        # Snap endpoint direction to nearest VP when angle error is small
        if vps:
            mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
            seg_len = math.hypot(b[0] - a[0], b[1] - a[1])
            seg_ang = math.atan2(b[1] - a[1], b[0] - a[0])
            for vp in vps:
                vp_ang = math.atan2(vp[1] - my, vp[0] - mx)
                diff = (seg_ang - vp_ang + math.pi / 2) % math.pi - math.pi / 2
                if abs(diff) <= snap_rad:
                    ux, uy = math.cos(vp_ang), math.sin(vp_ang)
                    if (b[0] - a[0]) * ux + (b[1] - a[1]) * uy < 0:
                        ux, uy = -ux, -uy
                    half = seg_len / 2.0
                    p1 = (mx - ux * half, my - uy * half)
                    p2 = (mx + ux * half, my + uy * half)
                    break
        strokes.append(Stroke(id="", points=[p1, p2], width=width * 0.92, closed=False, smooth=False, group="lineart"))
    return strokes


def _face_organ_strokes(context: Context, width: float) -> list[Stroke]:
    if context.subject_type != "person":
        return []
    mp_face, _ = mp_landmarks(context)
    if mp_face is None:
        return []
    strokes: list[Stroke] = []
    for pts, factor in (
        (mp_face.left_brow, 0.90),
        (mp_face.right_brow, 0.90),
        (mp_face.nose_bridge, 0.72),
        (mp_face.nose_base, 0.80),
        (mp_face.lips_part, 0.82),
    ):
        if len(pts) >= 2:
            strokes.append(
                Stroke(id="", points=pts, width=width * factor, closed=False, smooth=True, group="lineart")
            )
    for eye_pts in (mp_face.left_eye, mp_face.right_eye):
        if len(eye_pts) >= 8:
            mid = len(eye_pts) // 2
            upper = eye_pts[: mid + 1]
            lower = eye_pts[mid:] + [eye_pts[0]]
            strokes.append(Stroke(id="", points=upper, width=width * 0.88, closed=False, smooth=True, group="lineart"))
            strokes.append(Stroke(id="", points=lower, width=width * 0.68, closed=False, smooth=True, group="lineart"))
    return strokes


def _vectorise(ink: np.ndarray, context: Context) -> list[Stroke]:
    width = estimate_line_width(context, context.style)
    silhouette = _silhouette_stroke(context, width)
    organs = _face_organ_strokes(context, width)
    arch = _perspective_line_strokes(context, width)
    cap = 75 if context.subject_type == "place" else 140
    details = _skeleton_strokes(ink, context, width, max_strokes=max(30, cap - len(silhouette) - len(organs) - len(arch))) if ink.any() else []
    strokes = silhouette + organs + arch + details
    return order_strokes(strokes)


def build_lineart(context: Context) -> list[Stroke]:
    gray = to_gray(context.image)
    # Stronger bilateral smoothing for landscapes so foliage/ripples don't turn
    # into noisy squiggles; gentle smoothing for portraits/animals.
    if context.subject_type == "place":
        gray = cv2.bilateralFilter(gray, 11, 75, 75)
    else:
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
