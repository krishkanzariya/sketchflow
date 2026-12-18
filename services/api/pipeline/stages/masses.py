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


def _rot_pt(center: Point, offset: Point, angle_deg: float) -> Point:
    import math

    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (
        center[0] + offset[0] * c - offset[1] * s,
        center[1] + offset[0] * s + offset[1] * c,
    )


def _person_primary(person: PersonPlan, width: float) -> list[Stroke]:
    """Step 4 Primitives: Loomis cranium sphere, sliced side-plane, jaw wedge, and torso block."""
    hx, hy, hrx, hry = person.head
    tilt = person.head_tilt_deg
    yaw = person.head_yaw

    # 1. Cranium sphere (centered slightly higher than full head height)
    cran_r = hrx * 0.96
    cran_center = (hx, person.head_top + cran_r * 0.98)
    strokes = [_oval(cran_center, (cran_r, cran_r * 1.02), width, "primary", angle=tilt)]

    # 2. Loomis sliced side plane (ellipse on the near side of the head)
    side_sign = -1.0 if yaw >= 0 else 1.0
    side_cx_off = side_sign * cran_r * (0.48 - 0.14 * abs(yaw))
    side_center = _rot_pt(cran_center, (side_cx_off, cran_r * 0.04), tilt)
    side_rx = cran_r * max(0.24, 0.56 - 0.25 * abs(yaw))
    side_ry = cran_r * 0.64
    strokes.append(_oval(side_center, (side_rx, side_ry), width * 0.8, "primary", angle=tilt))

    # 3. Jaw wedge from the cheek/side-plane down to the chin
    jaw_l = _rot_pt(cran_center, (-hrx * 0.86, cran_r * 0.36), tilt)
    jaw_r = _rot_pt(cran_center, (hrx * 0.86, cran_r * 0.36), tilt)
    chin_pt = _rot_pt(cran_center, (yaw * hrx * 0.25, hry * 1.02), tilt)
    chin_l = (chin_pt[0] - hrx * 0.22, chin_pt[1])
    chin_r = (chin_pt[0] + hrx * 0.22, chin_pt[1])
    strokes.append(_stroke([jaw_l, chin_l, chin_r, jaw_r], width * 0.9, "primary", closed=False, smooth=False))

    cx, cy, rx, ry = person.chest
    strokes.append(_oval((cx, cy), (rx, ry), width * 0.95, "primary"))

    if person.mode == "portrait":
        x0, _, x1, y1 = person.bbox
        sl, sr = person.shoulder_l, person.shoulder_r
        bottom_l = (float(x0 + (sl[0] - x0) * 0.25), float(y1))
        bottom_r = (float(x1 - (x1 - sr[0]) * 0.25), float(y1))
        strokes.append(
            _stroke([sl, sr, bottom_r, bottom_l], width * 0.9, "primary", closed=True, smooth=False)
        )
    elif person.pelvis:
        px, py, prx, pry = person.pelvis
        strokes.append(_oval((px, py), (prx, pry), width * 0.95, "primary"))

    # Tapered limb cylinders for all visible arms & legs (both portrait crops & full body)
    radii = person.limb_radii
    limb_width = width * 0.78
    for limb in (person.arm_l, person.arm_r, person.leg_l, person.leg_r):
        if len(limb) >= 2:
            strokes.append(_tube(limb, list(radii), limb_width, "primary"))
    return strokes


def _person_secondary(person: PersonPlan, width: float) -> list[Stroke]:
    """Step 5 Construction: Loomis face cross-contours (centre, brow, nose, mouth), neck, and shoulders."""
    hx, hy, hrx, hry = person.head
    tilt = person.head_tilt_deg
    yaw = person.head_yaw
    cran_r = hrx * 0.96
    cran_center = (hx, person.head_top + cran_r * 0.98)

    strokes: list[Stroke] = []

    # Curved facial centre line (wrapped over the sphere from hairline to chin)
    face_x = yaw * hrx * 0.35
    centre_pts = [
        _rot_pt(cran_center, (face_x * 0.6, -cran_r * 0.96), tilt),
        _rot_pt(cran_center, (face_x, person.eye_y - cran_center[1]), tilt),
        _rot_pt(cran_center, (face_x * 1.05, person.nose_y - cran_center[1]), tilt),
        _rot_pt(cran_center, (face_x * 0.85, hry * 1.02), tilt),
    ]
    strokes.append(_stroke(centre_pts, width * 0.72, "secondary", smooth=True))

    # Brow, eye, nose, and mouth cross-contour lines wrapped around the face
    for y_val, span_ratio in (
        (person.eye_y - hry * 0.10, 0.92),  # brow line
        (person.nose_y, 0.78),              # nose line
        (person.mouth_y, 0.64),             # mouth line
    ):
        dy = y_val - cran_center[1]
        bow = -hry * 0.04  # gentle upward/downward wrap
        pts = [
            _rot_pt(cran_center, (-hrx * span_ratio, dy - bow), tilt),
            _rot_pt(cran_center, (face_x, dy), tilt),
            _rot_pt(cran_center, (hrx * span_ratio, dy - bow), tilt),
        ]
        strokes.append(_stroke(pts, width * 0.68, "secondary", smooth=True))

    # Neck: a short tapered cylinder from the chin into the shoulder line.
    neck_top = (hx, person.chin - hry * 0.08)
    neck_bottom = ((person.shoulder_l[0] + person.shoulder_r[0]) / 2.0, person.shoulder_y + hry * 0.08)
    strokes.append(
        _tube([neck_top, neck_bottom], [hrx * 0.22, hrx * 0.28], width * 0.82, "secondary")
    )
    # Shoulder / clavicle line + ribcage cross-contour + hip tilt line
    shoulder_mid = (neck_bottom[0], person.shoulder_y - hry * 0.04)
    strokes.append(
        _stroke(
            [person.shoulder_l, shoulder_mid, person.shoulder_r],
            width * 0.85,
            "secondary",
        )
    )
    cx, cy, rx, ry = person.chest
    strokes.append(
        _stroke(
            [(cx - rx * 0.92, cy), (cx, cy + ry * 0.14), (cx + rx * 0.92, cy)],
            width * 0.65,
            "secondary",
            smooth=True,
        )
    )
    if person.hip_l and person.hip_r:
        strokes.append(_stroke([person.hip_l, person.hip_r], width * 0.78, "secondary", smooth=False))
    return strokes


def _person_landmarks(person: PersonPlan, width: float, context: Context | None = None) -> list[Stroke]:
    """Step 6 Landmarks: idealised short marks & proportions (never raw 478-pt polygons)."""
    hx, hy, hrx, hry = person.head
    tick = max(3.0, min(hrx, hry) * 0.16)
    strokes: list[Stroke] = []
    mp_face, mp_pose = mp_landmarks(context) if context is not None else (None, None)

    if mp_face is not None:
        # Idealise each facial feature to a clean 3-point arc or 2-point tick
        # positioned at the measured landmark coordinates.
        for eye_pts in (mp_face.left_eye, mp_face.right_eye):
            if eye_pts:
                ex = float(np.mean([p[0] for p in eye_pts]))
                ey = float(np.mean([p[1] for p in eye_pts]))
                ew = max(4.0, (max(p[0] for p in eye_pts) - min(p[0] for p in eye_pts)) * 0.5)
                eh = max(2.5, ew * 0.42)
                strokes.append(_oval((ex, ey), (ew, eh), width * 0.72, "landmarks", angle=person.head_tilt_deg))
        for brow_pts in (mp_face.left_brow, mp_face.right_brow):
            if len(brow_pts) >= 3:
                mid = brow_pts[len(brow_pts) // 2]
                strokes.append(_stroke([brow_pts[0], mid, brow_pts[-1]], width * 0.72, "landmarks", smooth=True))
        if mp_face.nose_base:
            nb = mp_face.nose_base
            strokes.append(_stroke([nb[0], nb[len(nb) // 2], nb[-1]], width * 0.72, "landmarks", smooth=True))
        if mp_face.lips_outer:
            lx0 = min(p[0] for p in mp_face.lips_outer)
            lx1 = max(p[0] for p in mp_face.lips_outer)
            ly = float(np.mean([p[1] for p in mp_face.lips_outer]))
            strokes.append(_stroke([(lx0, ly), ((lx0 + lx1) / 2.0, ly), (lx1, ly)], width * 0.72, "landmarks"))
    else:
        for eye_x in (hx - hrx * 0.3, hx + hrx * 0.3):
            strokes.append(
                _oval((eye_x, person.eye_y), (hrx * 0.085, hry * 0.055), width * 0.6, "landmarks")
            )
        strokes.append(_stroke([(hx - hrx * 0.14, person.nose_y), (hx + hrx * 0.14, person.nose_y)], width * 0.55, "landmarks"))
        strokes.append(_stroke([(hx - hrx * 0.24, person.mouth_y), (hx + hrx * 0.24, person.mouth_y)], width * 0.55, "landmarks"))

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
    strokes: list[Stroke] = []
    # Block major detected buildings / trees / foreground objects as boxes
    for bx0, by0, bx1, by1 in place.layer_boxes:
        strokes.append(
            _stroke(
                [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)],
                width * 0.95,
                "primary",
                closed=True,
                smooth=False,
            )
        )
    # Block the main land/ridge mass down to the horizon
    if place.skyline:
        base = place.horizon_y
        right = place.skyline[-1][0]
        left = place.skyline[0][0]
        points = list(place.skyline) + [(right, base), (left, base)]
        strokes.append(_stroke(points, width * 1.0, "primary", closed=True, smooth=False))
    return strokes


def _place_secondary(place: PlacePlan, width: float) -> list[Stroke]:
    strokes: list[Stroke] = []
    # Only draw a water reflection when the scene actually has calm water below horizon
    if place.has_reflection and place.reflection:
        strokes.append(_stroke(place.reflection, width * 0.85, "secondary", smooth=True))
    # Foreground / midground depth divider in the lower third
    _, _, x1, y1 = place.bbox
    fg_y = place.horizon_y + (y1 - place.horizon_y) * 0.55
    strokes.append(_stroke([(0.0, fg_y), (float(x1), fg_y)], width * 0.7, "secondary", smooth=False))
    return strokes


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
        contour = [_stroke(plan_value.skyline, width * 1.2, "contour")]
        if plan_value.has_reflection and plan_value.reflection:
            contour.append(_stroke(plan_value.reflection, width * 1.0, "contour"))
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
