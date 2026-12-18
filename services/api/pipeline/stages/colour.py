"""Flat colour: k-means palette extraction and vector colour regions.

Like the tone stage, clustering runs on a smoothed, reduced-resolution copy and
the resulting polygons are scaled back up. This avoids noisy colour speckle in
the final drawing and keeps the exported SVG small.
"""

from __future__ import annotations

import cv2
import numpy as np

from ..context import Context, Fill
from ..fills import fill_area, mask_to_fills, scale_fill
from .tone import _work_image


def _rgb_to_hex(rgb: np.ndarray) -> str:
    r, g, b = (int(max(0, min(255, round(float(channel))))) for channel in rgb[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def _merge_close_centers(centers: np.ndarray, labels: np.ndarray, min_distance: float = 18.0) -> tuple[np.ndarray, np.ndarray]:
    """Merge near-identical k-means centres (common in low-colour photos)."""
    if len(centers) <= 1:
        return centers, labels
    mapping = np.arange(len(centers))
    for i in range(len(centers)):
        if mapping[i] != i:
            continue
        for j in range(i + 1, len(centers)):
            if mapping[j] != j:
                continue
            if float(np.linalg.norm(centers[i] - centers[j])) < min_distance:
                mapping[j] = i
    if (mapping == np.arange(len(centers))).all():
        return centers, labels
    new_centers: list[np.ndarray] = []
    new_index: dict[int, int] = {}
    for old in range(len(centers)):
        root = int(mapping[old])
        if root not in new_index:
            new_index[root] = len(new_centers)
            new_centers.append(centers[root])
    remapped = np.array([new_index[int(mapping[int(label)])] for label in labels], dtype=np.int32)
    return np.array(new_centers), remapped


def build_colour(context: Context) -> tuple[list[Fill], list[str]]:
    if context.mask is None:
        return [], []
    image, mask, upscale = _work_image(context, long_edge=480)
    if not mask.any():
        return [], []

    smoothed = cv2.bilateralFilter(image, 9, 55, 55)
    pixels = smoothed[mask].astype(np.float32)
    if len(pixels) < 20:
        return [], []

    k = {6: 6, 10: 7, 14: 9}.get(context.step_count, 7)
    k = min(k, max(2, len(pixels) // 60))
    sample_step = max(1, len(pixels) // 12000)
    sample = pixels[::sample_step]

    cv2.setRNGSeed(42)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, _, centers = cv2.kmeans(sample, k, None, criteria, 6, cv2.KMEANS_PP_CENTERS)
    centers = centers.reshape(-1, 3)

    distances = ((pixels[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
    labels = distances.argmin(axis=1).astype(np.int32)
    centers, labels = _merge_close_centers(centers, labels)

    # Slightly cleaned, artist-friendly palette (reduce camera saturation).
    centers = np.clip(centers, 0, 255)
    gray = centers.mean(axis=1, keepdims=True)
    centers = np.clip(gray + (centers - gray) * 0.92, 0, 255)

    label_map = np.full((int(mask.shape[0]), int(mask.shape[1])), 0, dtype=np.uint8)
    label_map[mask] = labels.astype(np.uint8)

    # Median filtering the label map removes isolated speckles while keeping
    # region boundaries stable.
    label_map = cv2.medianBlur(label_map, 5)
    label_map[~mask] = 0

    palette = [_rgb_to_hex(center) for center in centers]
    counts = [int(np.count_nonzero((label_map == i) & mask)) for i in range(len(centers))]
    order = np.argsort(counts)[::-1]

    kernel = np.ones((3, 3), np.uint8)
    fills: list[Fill] = []
    for index in order:
        region = ((label_map == int(index)) & mask).astype(np.uint8) * 255
        if not region.any():
            continue
        region = cv2.morphologyEx(region, cv2.MORPH_OPEN, kernel)
        region = cv2.morphologyEx(region, cv2.MORPH_CLOSE, kernel)
        region = cv2.dilate(region, kernel, iterations=2)
        region = cv2.bitwise_and(region, mask.astype(np.uint8) * 255)
        region_fills = mask_to_fills(
            region,
            palette[int(index)],
            group="colour",
            min_area_ratio=0.0015,
            max_fills=40,
            include_holes=False,
        )
        for fill in region_fills:
            fill.opacity = 0.42
        fills.extend(scale_fill(fill, upscale) for fill in region_fills)

    # Base fill in the dominant colour closes any cracks between simplified
    # region polygons. It is the largest fill, so it is painted first.
    base = mask_to_fills(
        (mask.astype(np.uint8) * 255),
        palette[int(order[0])],
        group="colour",
        min_area_ratio=0.0,
        max_fills=1,
        include_holes=False,
    )
    for fill in base:
        fill.opacity = 0.35
    fills.extend(scale_fill(fill, upscale) for fill in base)

    fills.sort(key=fill_area, reverse=True)
    return fills[:160], palette
