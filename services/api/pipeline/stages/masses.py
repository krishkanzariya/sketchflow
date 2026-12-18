"""Mass blocking: subject-aware head, torso, limb and landscape shapes."""

from __future__ import annotations

import cv2
import numpy as np

from ..anatomy import AnimalPlan, PersonPlan, PlacePlan, plan
from ..context import Context, Point, Stroke
from ..imageops import ellipse_points, estimate_line_width, simplify_points
from ..landmarks_mp import mp_landmarks
from ..primitives import fit_best_primitive, primitive_to_stroke


def _stroke(
    points: list[Point],
    width: float,
    group: str,
    *,
    closed: bool = False,
    smooth: bool = False,
) -> Stroke:
    return Stroke(id="", points=points, width=width, closed=closed, smooth=smooth, group=group)


def _oval(
    center: tuple[float, float],
    radii: tuple[float, float],
    width: float,
    group: str,
    angle: float = 0.0,
) -> Stroke:
    return _stroke(ellipse_points(center, radii, angle), width, group, closed=True, smooth=False)


def _tube(
    points: list[Point],
    radii: list[float],
    width: float,
    group: str,
) -> Stroke:
    """A tapered limb mass around a 2- or 3-point centre line."""
    if len(points) < 2:
        return _stroke(points, width, group, closed=True)
    pts = np.asarray(points, dtype=np.float32)
    normals: list[np.ndarray] = []
    for i in range(len(pts)):
        if i == 0:
            d = pts[1] - pts[0]
        elif i == len(pts) - 1:
            d = pts[-1] - pts[-2]
        else:
            d = pts[i + 1] - pts[i - 1]
        n = np.array([-d[1], d[0]], dtype=np.float32)
        norm = float(np.hypot(n[0], n[1]))
        normals.append(n / norm if norm > 1e-6 else np.array([0.0, 1.0], dtype=np.float32))
    rs = [max(1.0, float(r)) for r in radii[: len(pts)]]
    while len(rs) < len(pts):
        rs.append(rs[-1])
    left = [tuple(pts[i] + normals[i] * rs[i]) for i in range(len(pts))]
    right = [tuple(pts[i] - normals[i] * rs[i]) for i in range(len(pts))]
    return _stroke(left + list(reversed(right)), width, group, closed=True, smooth=True)


def _outer_contour(context: Context, width: float, group: str) -> list[Stroke]:
    if context.mask is None:
        return []
    binary = (context.mask > 0).astype(np.uint8) * 255
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return []
    largest = max(contours, key=cv2.contourArea)
    perimeter = cv2.arcLength(largest, True)
    points = simplify_points(largest, 0.009 * perimeter)
    if len(points) < 3:
        return []
    return [_stroke(points, width, group, closed=True, smooth=True)]


def _head_outline(
    center: tuple[float, float], radii: tuple[float, float], tip: float = 0.82
) -> list[Point]:
    """An egg-shaped head: round cranium, slightly tapered jaw and chin."""
    import math

    cx, cy = center
    rx, ry = max(radii[0], 1e-3), max(radii[1], 1e-3)
    points: list[Point] = []
    for i in range(64):
        angle = 2.0 * math.pi * i / 64
        unit_x = math.sin(angle)
        unit_y = -math.cos(angle)
        if unit_y > 0:
            unit_x *= 1.0 - (1.0 - tip) * unit_y
        points.append((cx + rx * unit_x, cy + ry * unit_y))
    return points


def _person_primary(person: PersonPlan, width: float) -> list[Stroke]:
    hx, hy, hrx, hry = person.head
    strokes = [
        _stroke(
            _head_outline((hx, hy), (hrx, hry)),
            width,
            "primary",
            closed=True,
            smooth=False,
        )
    ]
    if person.mode == "portrait":
        # Clean geometric trapezoid for the shoulder/torso block instead of a
        # wobbly mask-sampled spline.
        x0, _, x1, y1 = person.bbox
        sl, sr = person.shoulder_l, person.shoulder_r
        bottom_l = (float(x0 + (sl[0] - x0) * 0.25), float(y1))
        bottom_r = (float(x1 - (x1 - sr[0]) * 0.25), float(y1))
        strokes.append(
            _stroke([sl, sr, bottom_r, bottom_l], width * 0.95, "primary", closed=True, smooth=False)
        )
    else:
        cx, cy, rx, ry = person.chest
        strokes.append(_oval((cx, cy), (rx, ry), width, "primary"))
        if person.pelvis:
            px, py, prx, pry = person.pelvis
            strokes.append(_oval((px, py), (prx, pry), width, "primary"))
    return strokes


def _person_secondary(person: PersonPlan, width: float) -> list[Stroke]:
    hx, hy, hrx, hry = person.head
    strokes: list[Stroke] = []
    # Neck: a short tapered tube from the chin into the shoulder line.
    neck_top = (hx, person.chin - hry * 0.08)
    neck_bottom = ((person.shoulder_l[0] + person.shoulder_r[0]) / 2.0, person.shoulder_y + hry * 0.08)
    strokes.append(
        _tube([neck_top, neck_bottom], [hrx * 0.22, hrx * 0.28], width * 0.85, "secondary")
    )
    # Shoulder / clavicle line with a relaxed curve through the neck base.
    shoulder_mid = (neck_bottom[0], person.shoulder_y - hry * 0.04)
    strokes.append(
        _stroke(
            [person.shoulder_l, shoulder_mid, person.shoulder_r],
            width * 0.9,
            "secondary",
        )
    )
    if person.mode == "portrait":
        # The torso mass already includes the chest; an extra oval here would
        # read as a second body inside the first one.
        pass
    else:
        radii = person.limb_radii
        limb_width = width * 0.75
        strokes.append(_tube(person.arm_l, list(radii), limb_width, "secondary"))
        strokes.append(_tube(person.arm_r, list(radii), limb_width, "secondary"))
        strokes.append(_tube(person.leg_l, list(radii), limb_width, "secondary"))
        strokes.append(_tube(person.leg_r, list(radii), limb_width, "secondary"))
    return strokes


def _person_landmarks(person: PersonPlan, width: float, context: Context | None = None) -> list[Stroke]:
    hx, hy, hrx, hry = person.head
    tick = max(3.0, min(hrx, hry) * 0.16)
    strokes: list[Stroke] = []
    mp_face, mp_pose = mp_landmarks(context) if context is not None else (None, None)

    if mp_face is not None:
        # Actual detected facial organs from MediaPipe FaceLandmarker
        for pts, closed in (
            (mp_face.left_brow, False),
            (mp_face.right_brow, False),
            (mp_face.left_eye, True),
            (mp_face.right_eye, True),
            (mp_face.nose_bridge, False),
            (mp_face.nose_base, False),
            (mp_face.lips_outer, True),
            (mp_face.lips_part, False),
        ):
            if len(pts) >= 2:
                strokes.append(_stroke(pts, width * 0.75, "landmarks", closed=closed, smooth=False))
    else:
        # Fallback face cross and feature anchors.
        strokes.append(_stroke([(hx, person.head_top), (hx, person.chin)], width * 0.6, "landmarks"))
        for y, half in (
            (person.eye_y, hrx * 0.62),
            (person.nose_y, hrx * 0.28),
            (person.mouth_y, hrx * 0.38),
        ):
            strokes.append(_stroke([(hx - half, y), (hx + half, y)], width * 0.5, "landmarks"))
        for eye_x in (hx - hrx * 0.3, hx + hrx * 0.3):
            strokes.append(
                _oval((eye_x, person.eye_y), (hrx * 0.085, hry * 0.055), width * 0.6, "landmarks")
            )

    # Joint anchors; prefer real MediaPipe pose joints when detected.
    points: list[Point] = []
    if mp_pose is not None:
        for jp in (mp_pose.shoulder_l, mp_pose.shoulder_r, mp_pose.elbow_l, mp_pose.elbow_r, mp_pose.hip_l, mp_pose.hip_r):
            if jp is not None:
                points.append(jp)
    if not points:
        points = [person.shoulder_l, person.shoulder_r]
        if person.hip_l and person.hip_r:
            points += [person.hip_l, person.hip_r]
    for x, y in points:
        strokes.append(_stroke([(x - tick, y), (x + tick, y)], width * 0.55, "landmarks"))
        strokes.append(_stroke([(x, y - tick), (x, y + tick)], width * 0.55, "landmarks"))
    return strokes


def _animal_primary(animal: AnimalPlan, width: float) -> list[Stroke]:
    hx, hy, hrx, hry = animal.head
    strokes = [_oval((hx, hy), (hrx, hry), width, "primary")]
    if animal.mode == "head" and animal.chest:
        cx, cy, rx, ry = animal.chest
        strokes.append(_oval((cx, cy), (rx, ry), width * 0.9, "primary"))
    if animal.body:
        cx, cy, rx, ry = animal.body
        strokes.append(_oval((cx, cy), (rx, ry), width, "primary"))
    return strokes


def _animal_secondary(animal: AnimalPlan, width: float) -> list[Stroke]:
    strokes: list[Stroke] = []
    for ear in animal.ears:
        strokes.append(_stroke(ear, width * 0.85, "secondary", closed=True, smooth=True))
    mx, my, mrx, mry = animal.muzzle
    strokes.append(_oval((mx, my), (mrx, mry), width * 0.85, "secondary"))
    if animal.mode == "head" and animal.chest:
        strokes.append(
            _tube(
                [(animal.head[0], animal.chin - animal.head[3] * 0.05), (animal.head[0], animal.chin + animal.head[3] * 0.2)],
                [animal.head[2] * 0.38, animal.head[2] * 0.5],
                width * 0.75,
                "secondary",
            )
        )
    for leg in animal.legs:
        strokes.append(_tube(leg, [animal.head[2] * 0.11, animal.head[2] * 0.08], width * 0.7, "secondary"))
    if animal.tail:
        strokes.append(_stroke(animal.tail, width * 0.8, "secondary"))
    return strokes


def _animal_landmarks(animal: AnimalPlan, width: float) -> list[Stroke]:
    hx, hy, hrx, hry = animal.head
    strokes: list[Stroke] = []
    eye_y = animal.eye_left[1]
    strokes.append(_stroke([(hx - hrx * 0.62, eye_y), (hx + hrx * 0.62, eye_y)], width * 0.5, "landmarks"))
    for eye in (animal.eye_left, animal.eye_right):
        strokes.append(_oval(eye, (hrx * 0.075, hry * 0.055), width * 0.55, "landmarks"))
    nx, ny = animal.nose
    strokes.append(_oval((nx, ny), (hrx * 0.09, hry * 0.065), width * 0.6, "landmarks"))
    strokes.append(_stroke([(hx, animal.nose[1]), (hx, animal.muzzle[1] + animal.muzzle[3] * 0.5)], width * 0.45, "landmarks"))
    tick = max(3.0, hrx * 0.12)
    if animal.mode == "full" and animal.body:
        bcx, bcy, brx, bry = animal.body
        for x, y in ((bcx - brx * 0.55, bcy), (bcx + brx * 0.55, bcy)):
            strokes.append(_stroke([(x - tick, y), (x + tick, y)], width * 0.5, "landmarks"))
            strokes.append(_stroke([(x, y - tick), (x, y + tick)], width * 0.5, "landmarks"))
    return strokes


def _place_primary(place: PlacePlan, width: float) -> list[Stroke]:
    # Block the whole land mass: the ridge plus its base at the waterline.
    base = place.horizon_y
    right = place.skyline[-1][0] if place.skyline else 0.0
    left = place.skyline[0][0] if place.skyline else 0.0
    points = list(place.skyline) + [(right, base), (left, base)]
    return [_stroke(points, width * 1.05, "primary", closed=True)]


def _place_secondary(place: PlacePlan, width: float) -> list[Stroke]:
    # Mirror the ridge into the water. Drawing the reflection as one calm line
    # teaches the learner to simplify the ripples instead of copying them.
    return [
        _stroke(place.reflection, width * 0.85, "secondary"),
    ]


def _place_landmarks(context: Context, place: PlacePlan, width: float) -> list[Stroke]:
    vx, vy = place.vanishing
    tick = max(4.0, min(context.size) * 0.012)
    px, py = place.ridge_peak
    strokes = [
        _stroke([(vx - tick, vy), (vx + tick, vy)], width * 0.6, "landmarks"),
        _stroke([(vx, vy - tick), (vx, vy + tick)], width * 0.6, "landmarks"),
        _stroke([(px - tick, py), (px + tick, py)], width * 0.5, "landmarks"),
        _stroke([(px, py - tick), (px, py + tick)], width * 0.5, "landmarks"),
    ]
    for x in (0.25, 0.5, 0.75):
        y = place.horizon_y
        strokes.append(
            _stroke(
                [(context.width * (x - 0.01), y - tick), (context.width * (x + 0.01), y + tick)],
                width * 0.4,
                "landmarks",
            )
        )
    return strokes


def _generic_masses(context: Context, width: float) -> dict[str, list[Stroke]]:
    object_masks: list[np.ndarray] = context.meta.get("object_masks") or []
    masks = object_masks if object_masks else ([context.mask] if context.mask is not None else [])
    if not masks:
        return {"primary": [], "secondary": []}

    image_area = float(context.width * context.height)
    primary: list[Stroke] = []
    secondary: list[Stroke] = []

    for obj_mask in masks:
        if obj_mask is None or not obj_mask.any():
            continue
        prim = fit_best_primitive(obj_mask)
        if prim is not None:
            primary.append(primitive_to_stroke(prim, width, "primary"))

        binary = (obj_mask > 0).astype(np.uint8) * 255
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        largest = max(contours, key=cv2.contourArea)
        if cv2.contourArea(largest) > image_area * 0.005:
            perimeter = cv2.arcLength(largest, True)
            refined = simplify_points(largest, max(2.0, 0.012 * perimeter))
            if len(refined) >= 3:
                secondary.append(_stroke(refined, width * 0.85, "secondary", closed=True, smooth=False))

    return {"primary": primary[:12], "secondary": secondary[:12]}


def build_masses(context: Context) -> dict[str, list[Stroke]]:
    width = estimate_line_width(context, context.style) * 0.88
    plan_value = plan(context)
    object_masks: list[np.ndarray] = context.meta.get("object_masks") or []
    multi_object = len(object_masks) >= 2 and context.subject_type not in ("person", "place")
    if isinstance(plan_value, PersonPlan):
        return {
            "primary": _person_primary(plan_value, width),
            "secondary": _person_secondary(plan_value, width),
        }
    if isinstance(plan_value, AnimalPlan) and not multi_object:
        return {
            "primary": _animal_primary(plan_value, width),
            "secondary": _animal_secondary(plan_value, width),
        }
    if isinstance(plan_value, PlacePlan):
        return {
            "primary": _place_primary(plan_value, width),
            "secondary": _place_secondary(plan_value, width),
        }
    return _generic_masses(context, width)


def build_structure(context: Context) -> dict[str, list[Stroke]]:
    width = estimate_line_width(context, context.style) * 0.55
    plan_value = plan(context)
    object_masks: list[np.ndarray] = context.meta.get("object_masks") or []
    multi_object = len(object_masks) >= 2 and context.subject_type not in ("person", "place")
    landmarks: list[Stroke] = []
    contour: list[Stroke] = []
    if isinstance(plan_value, PersonPlan):
        landmarks = _person_landmarks(plan_value, width, context)
        contour = _outer_contour(context, width * 1.4, "contour")
    elif isinstance(plan_value, AnimalPlan) and not multi_object:
        landmarks = _animal_landmarks(plan_value, width)
        contour = _outer_contour(context, width * 1.4, "contour")
    elif isinstance(plan_value, PlacePlan):
        landmarks = _place_landmarks(context, plan_value, width)
        contour = [
            _stroke(plan_value.skyline, width * 1.2, "contour"),
            _stroke(plan_value.reflection, width * 1.0, "contour"),
        ]
    else:
        masks = object_masks if object_masks else ([context.mask] if context.mask is not None else [])
        tick = max(4.0, min(context.size) * 0.012)
        for obj_mask in masks[:12]:
            if obj_mask is None or not obj_mask.any():
                continue
            binary = (obj_mask > 0).astype(np.uint8) * 255
            contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                largest = max(contours, key=cv2.contourArea)
                perimeter = cv2.arcLength(largest, True)
                pts = simplify_points(largest, max(1.5, 0.005 * perimeter))
                if len(pts) >= 3:
                    contour.append(_stroke(pts, width * 1.35, "contour", closed=True, smooth=False))
            ys, xs = np.nonzero(obj_mask)
            if len(xs):
                cx = float(xs.mean())
                cy = float(ys.mean())
                landmarks.append(_stroke([(cx - tick, cy), (cx + tick, cy)], width, "landmarks"))
                landmarks.append(_stroke([(cx, cy - tick), (cx, cy + tick)], width, "landmarks"))
    return {"landmarks": landmarks, "contour": contour}
