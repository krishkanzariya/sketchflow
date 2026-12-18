"""Subject-type classification.

Phase 1/2 ships a dependency-free heuristic classifier with a manual override.
The MediaPipe / ONNX model version belongs to Phase 3; the interface stays the
same so it can be swapped in without touching the pipeline.
"""

from __future__ import annotations

import cv2
import numpy as np

from .analysis import analysis, mask_bbox
from .context import Context


def _mask_aspect(mask: np.ndarray) -> float:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return 0.0
    bbox_w = int(xs.max() - xs.min())
    bbox_h = int(ys.max() - ys.min())
    return bbox_w / max(1, bbox_h)


def _sky_band(image: np.ndarray) -> tuple[float, float]:
    h, w = image.shape[:2]
    top = image[: max(1, h // 4)]
    brightness = float(top.mean()) / 255.0
    hsv = cv2.cvtColor(top, cv2.COLOR_RGB2HSV)
    hue, sat, val = cv2.split(hsv)
    sky = (
        ((hue >= 82) & (hue <= 145) & (sat >= 0.10) & (val >= 0.32))
        | ((sat < 0.20) & (val > 0.55))
    )
    return brightness, float(np.count_nonzero(sky)) / float(sky.size)


def classify(context: Context) -> Context:
    """Set ``context.subject_type`` when the request asked for auto detection."""
    if context.subject_type not in ("auto", "generic", ""):
        context.meta["classifier"] = "manual"
        context.meta["detection"] = {
            "subject": context.subject_type,
            "confidence": 1.0,
            "manual": True,
        }
        if context.subject_type == "place":
            context.mask = np.full((context.height, context.width), 255, np.uint8)
            context.meta["segmentation"] = "full-frame-place"
        return context

    image = context.image
    mask = context.mask
    if mask is None:
        mask = np.full((context.height, context.width), 255, np.uint8)

    info = analysis(context)
    faces = info["faces"]
    people = info["people"]
    aspect = _mask_aspect(mask)
    coverage = float(np.count_nonzero(mask)) / float(mask.size)
    image_area = float(context.width * context.height)
    face_area = max((face.area for face in faces), default=0) / image_area
    top_brightness, top_sky = _sky_band(image)
    bx0, by0, bx1, by1 = mask_bbox(mask)
    span_x = (bx1 - bx0) / max(1.0, context.width)
    span_y = (by1 - by0) / max(1.0, context.height)
    bbox_fill = float(np.count_nonzero(mask)) / max(
        1.0, float((bx1 - bx0) * (by1 - by0))
    )

    # A face is strongest when it is large, skin-toned and sits in a subject
    # that reads as a person rather than a texture or a distant background.
    person_face = face_area >= 0.004 and info["skin_ratio"] > 0.015 and aspect < 1.05
    hog_weight = people[0][1] if people else 0.0
    person_hog = hog_weight > 0.6 and aspect < 0.9 and bbox_fill > 0.35

    # Landscapes fill the frame edge to edge. A close-up animal against the
    # sky can also be wide and bright, so the mask must reach both side edges
    # and the bottom before the scene wins over the animal plan.
    place = (
        aspect > 1.35
        and top_sky > 0.6
        and top_brightness > 0.45
        and info["horizon_confidence"] > 2.2
        and span_x > 0.9
        and span_y > 0.75
    )

    object_classes: list[str] = context.meta.get("object_classes") or []
    animal_classes = {"bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe"}
    yolo_person = "person" in object_classes
    yolo_animal = any(cls in animal_classes for cls in object_classes)

    if person_face or person_hog or (yolo_person and not yolo_animal):
        subject = "person"
        confidence = max(0.55, min(0.99, 0.45 + face_area * 2.4 + hog_weight * 0.25))
    elif place:
        subject = "place"
        confidence = max(0.55, min(0.95, 0.45 + top_sky * 0.3 + min(info["horizon_confidence"], 6.0) * 0.04))
    elif yolo_animal or (context.meta.get("segmentation") in ("grabcut", "yolov8-seg", "rembg") and 0.05 <= coverage <= 0.95):
        # A coherent foreground blob without a face or a landscape horizon is
        # most likely an animal or an object. The animal construction plan is
        # the safer generic plan; the user can always override the subject.
        subject = "animal"
        confidence = 0.85 if yolo_animal else 0.5
    else:
        subject = "generic"
        confidence = 0.4

    context.subject_type = subject
    context.meta["classifier"] = "heuristic"
    context.meta["faces_detected"] = len(faces)
    context.meta["detection"] = {
        "subject": subject,
        "confidence": round(confidence, 3),
        "faces": len(faces),
        "faceArea": round(face_area, 4),
        "hogWeight": round(hog_weight, 3),
        "skinRatio": round(info["skin_ratio"], 4),
        "skyRatio": round(top_sky, 3),
        "horizonConfidence": round(info["horizon_confidence"], 2),
        "maskAspect": round(aspect, 2),
        "maskCoverage": round(coverage, 3),
        "maskSpanX": round(span_x, 3),
        "maskSpanY": round(span_y, 3),
    }

    # A place is the whole scene, not one foreground blob. GrabCut tends to
    # select a single ridge or building, which produces almost no line art.
    if subject == "place":
        context.mask = np.full((context.height, context.width), 255, np.uint8)
        context.meta["segmentation"] = "full-frame-place"
    return context
