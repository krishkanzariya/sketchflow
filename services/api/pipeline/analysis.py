"""Subject detection shared by classification, segmentation and construction.

All detectors are CPU-only OpenCV primitives. They are deliberately cached in
``context.meta`` so a project runs each cascade/detector at most once.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .context import Context


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    w: int
    h: int

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.h / 2.0

    @property
    def area(self) -> int:
        return self.w * self.h

    def expanded(self, scale: float) -> "Box":
        dw = self.w * (scale - 1.0) / 2.0
        dh = self.h * (scale - 1.0) / 2.0
        return Box(
            int(round(self.x - dw)),
            int(round(self.y - dh)),
            int(round(self.w * scale)),
            int(round(self.h * scale)),
        )

    def as_tuple(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.w, self.h


def skin_mask(image: np.ndarray) -> np.ndarray:
    """Boolean skin-tone mask in YCrCb, robust across common skin tones."""
    ycrcb = cv2.cvtColor(image, cv2.COLOR_RGB2YCrCb)
    y_chan, cr, cb = cv2.split(ycrcb)
    return (cr > 130) & (cr < 185) & (cb > 72) & (cb < 140) & (y_chan > 35)


def skin_ratio(image: np.ndarray, box: Box | None = None) -> float:
    mask = skin_mask(image)
    if box is not None:
        x0 = max(0, box.x)
        y0 = max(0, box.y)
        x1 = min(mask.shape[1], box.x + box.w)
        y1 = min(mask.shape[0], box.y + box.h)
        if x1 <= x0 or y1 <= y0:
            return 0.0
        mask = mask[y0:y1, x0:x1]
    return float(np.count_nonzero(mask)) / float(mask.size)


def _iou(a: Box, b: Box) -> float:
    x0, y0 = max(a.x, b.x), max(a.y, b.y)
    x1, y1 = min(a.x + a.w, b.x + b.w), min(a.y + a.h, b.y + b.h)
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    union = a.area + b.area - inter
    return inter / union if union else 0.0


def _dedupe(boxes: list[Box], overlap: float = 0.35) -> list[Box]:
    kept: list[Box] = []
    for box in sorted(boxes, key=lambda b: b.area, reverse=True):
        if all(_iou(box, other) < overlap for other in kept):
            kept.append(box)
    return kept


def _cascade(name: str) -> cv2.CascadeClassifier:
    return cv2.CascadeClassifier(cv2.data.haarcascades + name)


def _detect_cascade(
    gray: np.ndarray,
    name: str,
    *,
    min_side: int,
    neighbors: int = 5,
    scale: float = 1.08,
) -> list[Box]:
    cascade = _cascade(name)
    if cascade.empty():
        return []
    found = cascade.detectMultiScale(
        gray,
        scaleFactor=scale,
        minNeighbors=neighbors,
        minSize=(min_side, min_side),
    )
    return [Box(int(x), int(y), int(w), int(h)) for x, y, w, h in found]


def human_faces(image: np.ndarray) -> list[Box]:
    """Likely human faces, largest first.

    A face candidate must have a plausible area, aspect ratio and a real skin
    region. That last gate is what keeps Haar false positives on animal faces,
    fur and textured landscapes out of the construction anchors.
    """
    h, w = image.shape[:2]
    min_side = max(24, int(min(h, w) * 0.06))
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    gray = cv2.equalizeHist(gray)

    candidates = _detect_cascade(gray, "haarcascade_frontalface_default.xml", min_side=min_side)
    candidates += _detect_cascade(
        gray, "haarcascade_frontalface_alt2.xml", min_side=min_side, neighbors=6
    )
    profile = _detect_cascade(gray, "haarcascade_profileface.xml", min_side=min_side, neighbors=6)
    # Mirror the image so right-facing profiles are found by the same cascade.
    flipped = _detect_cascade(
        cv2.flip(gray, 1), "haarcascade_profileface.xml", min_side=min_side, neighbors=6
    )
    candidates += profile + [Box(w - b.x - b.w, b.y, b.w, b.h) for b in flipped]

    image_area = float(h * w)
    accepted: list[Box] = []
    for box in candidates:
        area_ratio = box.area / image_area
        if not 0.003 <= area_ratio <= 0.6:
            continue
        aspect = box.w / max(1.0, float(box.h))
        if not 0.62 <= aspect <= 1.55:
            continue
        # Frontal faces include forehead/cheeks; 25% skin is a low bar that
        # still rejects the fur and muzzle hits we saw on animal photos.
        if skin_ratio(image, box) < 0.25:
            continue
        if box.w > image.shape[1] * 0.8 or box.h > image.shape[0] * 0.8:
            continue
        accepted.append(box)
    return _dedupe(accepted)


def cat_faces(image: np.ndarray) -> list[Box]:
    h, w = image.shape[:2]
    min_side = max(24, int(min(h, w) * 0.08))
    gray = cv2.equalizeHist(cv2.cvtColor(image, cv2.COLOR_RGB2GRAY))
    found = _detect_cascade(
        gray, "haarcascade_frontalcatface_extended.xml", min_side=min_side, neighbors=4
    )
    found += _detect_cascade(
        gray, "haarcascade_frontalcatface.xml", min_side=min_side, neighbors=5
    )
    image_area = float(h * w)
    accepted = [b for b in found if 0.002 <= b.area / image_area <= 0.5]
    return _dedupe(accepted)


def people_boxes(image: np.ndarray) -> list[tuple[Box, float]]:
    """HOG full/upper-body detections with their SVM weights, largest weight first."""
    h, w = image.shape[:2]
    # A 480px copy misses distant or low-contrast full figures; 640px with a
    # fine stride is still fast and finds people the coarse pass skips.
    scale = min(1.0, 640.0 / max(h, w))
    small = cv2.resize(image, (round(w * scale), round(h * scale))) if scale < 1.0 else image
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    hog = cv2.HOGDescriptor()
    hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
    try:
        rects, weights = hog.detectMultiScale(
            gray, winStride=(4, 4), padding=(8, 8), scale=1.03
        )
    except cv2.error:
        return []
    boxes: list[tuple[Box, float]] = []
    for (x, y, bw, bh), weight in zip(rects, weights):
        box = Box(
            int(round(x / scale)),
            int(round(y / scale)),
            int(round(bw / scale)),
            int(round(bh / scale)),
        )
        boxes.append((box, float(weight)))
    boxes.sort(key=lambda item: item[1], reverse=True)
    return boxes


def sky_info(image: np.ndarray) -> tuple[float, np.ndarray | None, np.ndarray | None]:
    """Return top-band sky coverage, a sky mask and a per-column skyline.

    The mask is built over the whole image, not just the top third: the
    skyline is the boundary between sky and mountain/tree/building, so it can
    sit well below the top third in a landscape. The skyline is ``None`` when
    the sky mask is too small to be trusted.
    """
    h, w = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_RGB2HSV)
    hue, sat, val = cv2.split(hsv)
    sky = (
        ((hue >= 82) & (hue <= 145) & (sat >= 0.10) & (val >= 0.32))
        | ((sat < 0.20) & (val > 0.55))
    ).astype(np.uint8)
    # Snow, haze and pale rock can share the sky's colour. Sky is smooth while
    # a mountain is not, so a texture gate stops the mask from leaking down a
    # snowy ridge and turns the skyline into the actual silhouette instead of
    # the treeline underneath it.
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    grad_x = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    grad_y = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    texture = cv2.GaussianBlur(cv2.magnitude(grad_x, grad_y), (7, 7), 0)
    smooth = texture < 34.0
    sky = (sky.astype(bool) & smooth).astype(np.uint8)
    top_quarter = sky[: max(1, h // 4)]
    ratio = float(np.count_nonzero(top_quarter)) / float(top_quarter.size)
    if ratio < 0.10:
        return ratio, None, None

    full = sky * 255
    # Keep the sky connected to the top edge so white walls below the horizon
    # and pale water reflections do not become part of the sky.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(full, connectivity=8)
    keep = np.zeros_like(full)
    for label in range(1, n):
        x, y, cw, ch, area = stats[label]
        if y <= 1 and area > full.size * 0.005:
            keep[labels == label] = 255
    if keep.mean() * 255 < 2:
        return ratio, None, None
    keep = cv2.morphologyEx(
        keep, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    )

    skyline = np.full(w, np.nan, np.float32)
    for x in range(w):
        rows = np.nonzero(keep[:, x])[0]
        if len(rows):
            skyline[x] = float(rows.max())
    return ratio, keep > 0, skyline


def horizon_y(image: np.ndarray) -> tuple[int, float]:
    """Detect the strongest horizontal boundary in the lower half of the frame.

    In a landscape the waterline / ground line is usually the long, soft edge
    below the mountains. Searching below mid-frame avoids mistaking a snowy
    ridge or a roofline in the upper half for the horizon.
    """
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    grad = np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
    profile = grad.mean(axis=1)
    profile = np.convolve(profile, np.ones(9) / 9.0, mode="same")
    lo, hi = int(h * 0.45), int(h * 0.9)
    band = profile[lo:hi]
    if band.size == 0:
        return h // 2, 0.0
    y = lo + int(np.argmax(band))
    confidence = float(band.max() / (profile.mean() + 1e-6))
    return y, confidence


def row_extent(mask: np.ndarray, y: int, inset: float = 0.0) -> tuple[int, int]:
    """Left/right extent of the largest run of mask pixels on a row."""
    h, w = mask.shape[:2]
    y = max(0, min(h - 1, int(round(y))))
    row = (mask[y] > 0).astype(np.uint8)
    runs = np.flatnonzero(np.diff(np.concatenate([[0], row, [0]])))
    if len(runs) < 2:
        return 0, w - 1
    starts, ends = runs[::2], runs[1::2] - 1
    idx = int(np.argmax(ends - starts))
    left, right = int(starts[idx]), int(ends[idx])
    if inset > 0:
        pad = int(round((right - left) * inset))
        left += pad
        right -= pad
    return left, right


def mask_profile(mask: np.ndarray, samples: int = 12) -> list[tuple[float, int, int, int]]:
    """(relative y, row y, left, right) samples inside the mask bounding box."""
    x0, y0, x1, y1 = mask_bbox(mask)
    out: list[tuple[float, int, int, int]] = []
    for i in range(samples):
        t = i / max(1, samples - 1)
        y = int(round(y0 + (y1 - y0) * t))
        left, right = row_extent(mask, y)
        out.append((t, y, left, right))
    return out


def mask_bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        h, w = mask.shape[:2]
        return 0, 0, w, h
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def analysis(context: Context) -> dict:
    """Detection payload cached on the context for classifier + construction."""
    cached = context.meta.get("_analysis")
    if isinstance(cached, dict):
        return cached
    image = context.image
    faces = human_faces(image)
    cats = cat_faces(image)
    people = people_boxes(image)
    skin = float(np.count_nonzero(skin_mask(image))) / float(image.shape[0] * image.shape[1])
    sky_ratio, sky_mask, skyline = sky_info(image)
    horizon, horizon_confidence = horizon_y(image)
    payload = {
        "faces": faces,
        "cat_faces": cats,
        "people": people,
        "skin_ratio": skin,
        "sky_ratio": sky_ratio,
        "sky_mask": sky_mask,
        "skyline": skyline,
        "horizon_y": horizon,
        "horizon_confidence": horizon_confidence,
    }
    context.meta["_analysis"] = payload
    return payload
