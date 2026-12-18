"""Subject segmentation.

Two backends are supported:

* ``rembg`` (U2-Net) when it is installed - best quality, one-time model download.
* An OpenCV GrabCut fallback that works with the base dependencies and gives a
  usable mask for a single centred subject.

The GrabCut fallback is not seeded with a bare rectangle. When a face is found
we tell GrabCut where the head and the body column are, and mark the upper
corners as background. That stops it from swallowing a skin-toned wall or a
bright sky behind a portrait. Without a face we fall back to a central ellipse
plus a lower body corridor, which suits animals and objects.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

import config
from .analysis import analysis
from .context import Context
from .imageops import clean_mask, fill_holes, keep_largest_component

_YOLO_MODEL = None
_YOLO_WEIGHTS = Path(__file__).resolve().parents[1] / "models" / "yolov8n-seg.pt"


def _get_yolo():
    global _YOLO_MODEL
    if _YOLO_MODEL is not None:
        return _YOLO_MODEL
    if not _YOLO_WEIGHTS.exists():
        return None
    try:
        from ultralytics import YOLO  # type: ignore

        _YOLO_MODEL = YOLO(str(_YOLO_WEIGHTS))
        return _YOLO_MODEL
    except Exception:  # noqa: BLE001
        return None


def _yolo_seg_masks(image: np.ndarray) -> tuple[list[np.ndarray], list[str]] | None:
    model = _get_yolo()
    if model is None:
        return None
    h, w = image.shape[:2]
    image_area = float(h * w)
    try:
        results = model(image, conf=0.30, verbose=False)
    except Exception:  # noqa: BLE001
        return None
    if not results or results[0].masks is None or results[0].boxes is None:
        return None

    res = results[0]
    raw_masks = res.masks.data.cpu().numpy()
    classes = res.boxes.cls.cpu().numpy().astype(int)
    names = res.names or {}

    items: list[tuple[int, np.ndarray, str]] = []
    for raw_m, cls_id in zip(raw_masks, classes):
        resized = cv2.resize((raw_m > 0.5).astype(np.uint8) * 255, (w, h), interpolation=cv2.INTER_NEAREST)
        cleaned = fill_holes(clean_mask(resized, kernel_ratio=0.004))
        area = int(np.count_nonzero(cleaned))
        if 0.005 * image_area <= area <= 0.96 * image_area:
            items.append((area, cleaned, str(names.get(int(cls_id), "object"))))

    if not items:
        return None
    items.sort(key=lambda item: item[0], reverse=True)
    items = items[:12]
    return [m for _, m, _ in items], [c for _, _, c in items]


def _rectangle_grabcut(bgr: np.ndarray) -> np.ndarray:
    """Baseline GrabCut with a plain inset rectangle (last-resort path)."""
    h, w = bgr.shape[:2]
    margin_x = max(2, int(w * 0.04))
    margin_y = max(2, int(h * 0.04))
    rect = (margin_x, margin_y, w - 2 * margin_x, h - 2 * margin_y)
    mask = np.zeros((h, w), np.uint8)
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(bgr, mask, rect, bgd, fgd, 4, cv2.GC_INIT_WITH_RECT)
    return np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)


def _fill_polygon(labels: np.ndarray, polygon: np.ndarray, value: int, keep_max: bool = True) -> None:
    region = np.zeros(labels.shape, np.uint8)
    cv2.fillPoly(region, [polygon.astype(np.int32)], 255)
    if keep_max:
        labels[region > 0] = np.maximum(labels[region > 0], value)
    else:
        labels[region > 0] = value


def _face_priors(labels: np.ndarray, face: object) -> None:
    h, w = labels.shape[:2]
    fx, fy, fw, fh = face.x, face.y, face.w, face.h  # type: ignore[attr-defined]
    cx, cy = face.cx, face.cy  # type: ignore[attr-defined]
    # Keep the head prior tight to the face. A wide ellipse around an
    # oversized Haar box drags dark background into the mask and turns the
    # silhouette into a bulbous helmet.
    center_x = (cx + w * 0.5) / 2.0
    center_y = cy - fh * 0.14

    # Head: probable foreground around the face and hair. The actual face is
    # seeded separately below; the hair around it is recovered by GrabCut.
    head = np.zeros((h, w), np.uint8)
    cv2.ellipse(
        head,
        (int(center_x), int(center_y)),
        (max(2, int(fw * 0.54)), max(2, int(fh * 0.60))),
        0,
        0,
        360,
        255,
        -1,
    )
    labels[head > 0] = np.maximum(labels[head > 0], cv2.GC_PR_FGD)

    # A small central ellipse is definite foreground: eyes, cheeks and nose.
    core = np.zeros((h, w), np.uint8)
    cv2.ellipse(
        core,
        (int(center_x), int(center_y)),
        (max(2, int(fw * 0.32)), max(2, int(fh * 0.36))),
        0,
        0,
        360,
        255,
        -1,
    )
    labels[core > 0] = cv2.GC_FGD

    # Body column: a trapezoid below the face. It starts near the chin so the
    # wall beside the face is not swept in, then widens towards the shoulders.
    top_y = min(h - 1, int(fy + fh * 0.82))
    top_half = max(fw * 0.55, w * 0.13)
    bottom_half = max(fw * 1.45, w * 0.32)
    poly = np.array(
        [
            [center_x - top_half, top_y],
            [center_x + top_half, top_y],
            [center_x + bottom_half, h - 1],
            [center_x - bottom_half, h - 1],
        ]
    )
    _fill_polygon(labels, poly, cv2.GC_PR_FGD)

    # Definite background in the upper corners. This is what stops GrabCut
    # from following a skin-toned wall or a bright sky into the subject.
    corner_w = int(w * 0.14)
    corner_h = int(h * 0.2)
    if cx > corner_w:
        labels[:corner_h, :corner_w] = cv2.GC_BGD
    if cx < w - corner_w:
        labels[:corner_h, w - corner_w :] = cv2.GC_BGD


def _central_priors(labels: np.ndarray) -> None:
    h, w = labels.shape[:2]
    ellipse = np.zeros((h, w), np.uint8)
    cv2.ellipse(
        ellipse,
        (int(w * 0.5), int(h * 0.55)),
        (int(w * 0.46), int(h * 0.45)),
        0,
        0,
        360,
        255,
        -1,
    )
    labels[ellipse > 0] = np.maximum(labels[ellipse > 0], cv2.GC_PR_FGD)
    # Keep the actual centre as a definite foreground seed.
    labels[
        int(h * 0.44) : int(h * 0.66),
        int(w * 0.42) : int(w * 0.58),
    ] = cv2.GC_FGD
    # A lower corridor keeps legs/chests that widen towards the bottom edge.
    poly = np.array(
        [
            [int(w * 0.26), int(h * 0.62)],
            [int(w * 0.74), int(h * 0.62)],
            [int(w * 0.94), h - 1],
            [int(w * 0.06), h - 1],
        ]
    )
    _fill_polygon(labels, poly, cv2.GC_PR_FGD)


def _prior_grabcut(image: np.ndarray, faces: list) -> tuple[np.ndarray, np.ndarray | None]:
    bgr = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    labels = np.full((h, w), cv2.GC_PR_BGD, np.uint8)

    border = max(2, int(round(min(h, w) * 0.025)))
    labels[:border, :] = cv2.GC_BGD
    labels[-border:, :] = cv2.GC_BGD
    labels[:, :border] = cv2.GC_BGD
    labels[:, -border:] = cv2.GC_BGD

    face = None
    if faces:
        face = max(faces, key=lambda box: box.area)
        _face_priors(labels, face)
    else:
        _central_priors(labels)

    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(bgr, labels, None, bgd, fgd, 5, cv2.GC_INIT_WITH_MASK)
    binary = np.where((labels == cv2.GC_FGD) | (labels == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    return binary, None


def _grabcut_mask(image: np.ndarray, faces: list) -> np.ndarray:
    h, w = image.shape[:2]
    # GrabCut is O(n) in pixels; run it on a reduced copy for speed.
    work_scale = min(1.0, 640.0 / max(h, w))
    if work_scale < 1.0:
        small = cv2.resize(
            image, (round(w * work_scale), round(h * work_scale)), interpolation=cv2.INTER_AREA
        )
    else:
        small = image.copy()

    scaled_faces = []
    for face in faces:
        scaled_faces.append(
            type(face)(
                int(round(face.x * work_scale)),
                int(round(face.y * work_scale)),
                max(1, int(round(face.w * work_scale))),
                max(1, int(round(face.h * work_scale))),
            )
        )

    try:
        binary, _ = _prior_grabcut(small, scaled_faces)
    except cv2.error:
        binary = _rectangle_grabcut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR))

    binary = clean_mask(binary, kernel_ratio=0.006)
    binary = keep_largest_component(binary)
    binary = fill_holes(binary)
    coverage = float(np.count_nonzero(binary)) / float(binary.size)
    if not 0.02 <= coverage <= 0.97:
        try:
            binary = _rectangle_grabcut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR))
        except cv2.error:
            binary = np.full((small.shape[0], small.shape[1]), 255, np.uint8)
        binary = clean_mask(keep_largest_component(fill_holes(binary)), kernel_ratio=0.006)

    if work_scale < 1.0:
        binary = cv2.resize(binary, (w, h), interpolation=cv2.INTER_NEAREST)
    return binary


def _rembg_mask(image: np.ndarray) -> np.ndarray | None:
    try:
        from rembg import remove  # type: ignore
    except Exception:  # noqa: BLE001 - optional dependency
        return None
    try:
        from PIL import Image

        rgba = np.array(remove(Image.fromarray(image)).convert("RGBA"))
        alpha = rgba[:, :, 3]
        mask = (alpha > 16).astype(np.uint8) * 255
        return clean_mask(keep_largest_component(fill_holes(mask)), kernel_ratio=0.004)
    except Exception:  # noqa: BLE001 - model download/offline failures fall back
        return None


def _valid_mask(mask: np.ndarray) -> bool:
    coverage = float(np.count_nonzero(mask)) / float(mask.size)
    return 0.02 <= coverage <= 0.97


def _extract_object_masks(image: np.ndarray, primary_mask: np.ndarray) -> list[np.ndarray]:
    """Detect distinct foreground objects as separate binary masks.

    When an image contains multiple separated objects (e.g. a still life,
    multiple shapes, or a logo), GrabCut's largest-component filter keeps only
    one object. Here we sample the border colour in Lab space and combine it
    with edge-closed contours to recover multiple distinct objects.
    """
    h, w = image.shape[:2]
    image_area = float(h * w)

    # Sample border pixels to estimate background colour in Lab space.
    lab = cv2.cvtColor(image, cv2.COLOR_RGB2LAB).astype(np.float32)
    border_pixels = np.concatenate(
        [lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]], axis=0
    )
    bg_median = np.median(border_pixels, axis=0)
    dist = np.linalg.norm(lab - bg_median, axis=2)

    # Adaptive threshold based on border colour variance.
    border_dist = np.linalg.norm(border_pixels - bg_median, axis=1)
    thresh = max(18.0, float(np.percentile(border_dist, 95)) * 1.35)
    fg = (dist > thresh).astype(np.uint8) * 255
    fg = clean_mask(fg, kernel_ratio=0.005)

    n, labels, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    objects: list[tuple[int, np.ndarray]] = []
    for label in range(1, n):
        area = int(stats[label, cv2.CC_STAT_AREA])
        ratio = area / image_area
        if 0.006 <= ratio <= 0.85:
            comp = np.where(labels == label, 255, 0).astype(np.uint8)
            comp = fill_holes(comp)
            objects.append((area, comp))

    objects.sort(key=lambda item: item[0], reverse=True)
    if len(objects) >= 2:
        return [comp for _, comp in objects[:12]]

    # Fall back to connected components of the primary mask.
    n_p, labels_p, stats_p, _ = cv2.connectedComponentsWithStats(
        (primary_mask > 0).astype(np.uint8), connectivity=8
    )
    prim_objs: list[tuple[int, np.ndarray]] = []
    for label in range(1, n_p):
        area = int(stats_p[label, cv2.CC_STAT_AREA])
        if area / image_area >= 0.006:
            prim_objs.append((area, np.where(labels_p == label, 255, 0).astype(np.uint8)))
    prim_objs.sort(key=lambda item: item[0], reverse=True)
    if prim_objs:
        return [comp for _, comp in prim_objs[:12]]
    return [primary_mask]


def segment(context: Context) -> Context:
    """Attach a subject mask and per-object masks to ``context``. Never raises."""
    info = analysis(context)
    requested = config.SEGMENTER
    mask: np.ndarray | None = None
    backend = "full-frame"
    object_masks: list[np.ndarray] = []
    object_classes: list[str] = []

    if requested in ("auto", "yolo"):
        yolo_res = _yolo_seg_masks(context.image)
        if yolo_res is not None:
            object_masks, object_classes = yolo_res
            union_mask = np.zeros((context.height, context.width), np.uint8)
            for obj_m in object_masks:
                union_mask = cv2.bitwise_or(union_mask, obj_m)
            if _valid_mask(union_mask):
                mask, backend = union_mask, "yolov8-seg"

    if mask is None and requested in ("auto", "rembg"):
        candidate = _rembg_mask(context.image)
        if candidate is not None and _valid_mask(candidate):
            mask, backend = candidate, "rembg"

    if mask is None:
        candidate = _grabcut_mask(context.image, info["faces"])
        if candidate is not None and _valid_mask(candidate):
            mask, backend = candidate, "grabcut"

    if mask is None:
        # No reliable subject: fall back to the whole frame (generic pipeline).
        mask = np.full((context.height, context.width), 255, np.uint8)

    if not object_masks:
        object_masks = _extract_object_masks(context.image, mask)
        if len(object_masks) >= 2 and backend == "grabcut" and not info["faces"]:
            union_mask = np.zeros_like(mask)
            for obj_m in object_masks:
                union_mask = cv2.bitwise_or(union_mask, obj_m)
            if _valid_mask(union_mask):
                mask = union_mask

    context.meta["segmentation"] = backend
    context.meta["object_masks"] = object_masks
    context.meta["object_classes"] = object_classes
    context.mask = mask
    return context
