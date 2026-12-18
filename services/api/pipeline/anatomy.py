"""Turn a mask plus detection anchors into an artist-friendly construction plan.

The goal is not anatomical accuracy from a model; it is a believable mannequin
that a learner can recognise: head oval, ribcage, pelvis, limb centre lines,
animal head/muzzle/ears and a landscape horizon. Every number is clamped to the
photo so unusual crops still produce drawable shapes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .analysis import Box, analysis, mask_bbox, mask_profile, row_extent
from .context import Context, Point
from .imageops import chaikin, simplify_points
from .landmarks_mp import mp_landmarks

PointList = list[Point]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _subject_box(context: Context) -> tuple[int, int, int, int]:
    if context.mask is None:
        return 0, 0, context.width, context.height
    coverage = float(np.count_nonzero(context.mask)) / float(context.mask.size)
    if coverage > 0.97:
        margin_x = int(context.width * 0.08)
        margin_y = int(context.height * 0.08)
        return margin_x, margin_y, context.width - margin_x, context.height - margin_y
    return context.subject_bbox()


@dataclass
class PersonPlan:
    mode: str
    bbox: tuple[int, int, int, int]
    face: Box | None
    head: tuple[float, float, float, float]  # cx, cy, rx, ry
    head_top: float
    chin: float
    eye_y: float
    nose_y: float
    mouth_y: float
    shoulder_y: float
    shoulder_l: Point
    shoulder_r: Point
    torso: PointList
    chest: tuple[float, float, float, float]
    pelvis: tuple[float, float, float, float] | None = None
    hip_l: Point | None = None
    hip_r: Point | None = None
    arm_l: PointList = field(default_factory=list)
    arm_r: PointList = field(default_factory=list)
    leg_l: PointList = field(default_factory=list)
    leg_r: PointList = field(default_factory=list)
    limb_radii: tuple[float, float, float] = (0.0, 0.0, 0.0)


def _median(values: list[float], fallback: float) -> float:
    return float(np.median(values)) if values else float(fallback)


def _head_band(context: Context, box: tuple[int, int, int, int], face: Box | None) -> tuple[float, float]:
    """Measure head width and centre from the top band of the subject mask.

    The Haar box includes hair and background and is often offset, so it is
    only used as a sanity check. The silhouette tells us where the head
    actually is: at the top of a subject, the widest row is the head/hair.
    """
    x0, y0, x1, y1 = box
    bbox_w = max(1.0, x1 - x0)
    bbox_h = max(1.0, y1 - y0)
    mask = context.mask
    widths: list[float] = []
    centers: list[float] = []
    if mask is not None:
        band_end = y0 + min(bbox_h * 0.24, face.h * 0.55 if face is not None else bbox_h * 0.2)
        rows = np.linspace(y0 + bbox_h * 0.035, max(y0 + bbox_h * 0.045, band_end), 7)
        for row in rows:
            left, right = row_extent(mask, int(round(row)))
            width = float(right - left)
            if width > 2:
                widths.append(width)
                centers.append((left + right) / 2.0)
    fallback = face.w * 1.12 if face is not None else bbox_w * 0.32
    head_width = _median(widths, fallback)
    head_cx = _median(centers, face.cx if face is not None else (x0 + x1) / 2.0)
    if face is not None:
        # Blend towards the detector only a little; it anchors the face even
        # when the mask has picked up a shoulder or a lock of hair.
        head_cx = head_cx * 0.85 + face.cx * 0.15
        head_width = max(head_width, face.w * 0.82)
    head_width = _clamp(head_width, bbox_w * 0.16, bbox_w * 0.72)
    return head_width, head_cx


def person_plan(context: Context) -> PersonPlan:
    x0, y0, x1, y1 = _subject_box(context)
    bbox_w = max(1.0, x1 - x0)
    bbox_h = max(1.0, y1 - y0)
    info = analysis(context)
    face = info["faces"][0] if info["faces"] else None
    mask = context.mask
    people = info["people"]
    # A confident HOG body box is a reliable head anchor when the face is
    # turned away, small or obscured. It also tells us the figure is standing
    # even when a held prop stretches the mask's bounding box.
    hog_box = None
    if face is None and people and people[0][1] >= 0.6:
        candidate = people[0][0]
        if candidate.w > context.width * 0.08 and candidate.h > context.height * 0.2:
            hog_box = candidate

    tall = bbox_h / max(1.0, bbox_w)
    if face is not None:
        visible_body = bbox_h - face.y
        mode = "portrait" if face.h / bbox_h >= 0.24 or visible_body < face.h * 2.4 else "full"
    else:
        mode = "full" if tall > 1.45 and bbox_h > context.height * 0.55 else "portrait"

    head_width, head_cx = _head_band(context, (x0, y0, x1, y1), face)
    head_top = float(y0)
    if mode == "portrait" and face is not None:
        # The Haar box is oversized but its centre tracks the face well; the
        # mask's top band can drift onto a wall or a held object.
        head_cx = face.cx
    if hog_box is not None:
        head_width = _clamp(hog_box.w * 0.26, bbox_w * 0.1, bbox_w * 0.5)
        head_cx = hog_box.cx
        head_top = max(float(y0), hog_box.y + hog_box.h * 0.05)
        if hog_box.h > hog_box.w * 1.45 and hog_box.h > context.height * 0.42:
            mode = "full"
    if mode == "portrait":
        head_height = head_width * 1.08
        if face is not None:
            head_height = max(head_height, face.h * 1.04)
        head_height = _clamp(head_height, bbox_h * 0.18, bbox_h * 0.48)
    else:
        head_height = _clamp(head_width * 1.24, bbox_h / 9.0, bbox_h / 5.8)
    head_height = min(head_height, (y1 - head_top) * 0.8)
    chin = head_top + head_height
    head_cy = head_top + head_height / 2.0
    head_rx = head_width / 2.0
    head_ry = head_height / 2.0
    head_w = head_width
    head_h = head_height

    eye_y = head_top + head_h * 0.47
    nose_y = head_top + head_h * 0.67
    mouth_y = head_top + head_h * 0.81

    mp_face, mp_pose = mp_landmarks(context)
    if mp_face is not None:
        fx0, fy0, fx1, fy1 = mp_face.bbox
        fw = max(8.0, fx1 - fx0)
        fh = max(8.0, fy1 - fy0)
        head_cx = mp_face.center[0]
        head_top = max(0.0, fy0 - fh * 0.14)
        chin = min(float(y1), fy1)
        head_w = fw * 1.08
        head_h = max(12.0, chin - head_top)
        head_rx = head_w / 2.0
        head_ry = head_h / 2.0
        head_cy = head_top + head_ry
        if mp_face.left_eye and mp_face.right_eye:
            eye_y = float(np.mean([p[1] for p in mp_face.left_eye + mp_face.right_eye]))
        if mp_face.nose_bridge:
            nose_y = mp_face.nose_bridge[-1][1]
        if mp_face.lips_part:
            mouth_y = float(np.mean([p[1] for p in mp_face.lips_part]))

    # A head that leaves less than 4 head-heights of body below it is a
    # portrait/crop, not a full figure, regardless of what the detector said.
    if mode == "full" and (y1 - chin) < head_h * 3.0:
        mode = "portrait"

    if mode == "portrait":
        shoulder_y = min(y1 - bbox_h * 0.09, chin + head_h * 0.28)
        if mask is not None:
            left, right = row_extent(mask, int(shoulder_y), inset=0.02)
        else:
            left, right = int(x0), int(x1)
        if right - left < head_w * 1.2:
            mid = (left + right) / 2.0
            left, right = mid - head_w * 0.75, mid + head_w * 0.75
        shoulder_l = (float(left + (right - left) * 0.035), float(shoulder_y))
        shoulder_r = (float(right - (right - left) * 0.035), float(shoulder_y))
        torso_bottom = y1 - bbox_h * 0.01
        body_cx = (shoulder_l[0] + shoulder_r[0]) / 2.0

        levels = [0.0, 0.18, 0.38, 0.62, 0.82, 1.0]
        lefts: list[Point] = []
        rights: list[Point] = []
        for t in levels:
            row = shoulder_y + (torso_bottom - shoulder_y) * t
            if mask is not None:
                row_l, row_r = row_extent(mask, int(round(row)), inset=0.03)
            else:
                row_l, row_r = left, right
            lefts.append((float(row_l), float(row)))
            rights.append((float(row_r), float(row)))
        # A bust is not a rectangle: the top edge rises to the neck, then
        # slopes down to each shoulder.
        neck_half = head_w * 0.3
        neck_y = shoulder_y - head_h * 0.055
        top_curve: list[Point] = [
            shoulder_l,
            (body_cx - neck_half * 1.45, shoulder_y - head_h * 0.025),
            (body_cx - neck_half, neck_y),
            (body_cx, neck_y - head_h * 0.012),
            (body_cx + neck_half, neck_y),
            (body_cx + neck_half * 1.45, shoulder_y - head_h * 0.025),
            shoulder_r,
        ]
        torso = top_curve + rights[1:] + list(reversed(lefts[1:]))
        torso = chaikin(torso, iterations=2, closed=True)

        chest = (
            body_cx,
            shoulder_y + (torso_bottom - shoulder_y) * 0.5,
            (shoulder_r[0] - shoulder_l[0]) * 0.38,
            (torso_bottom - shoulder_y) * 0.36,
        )
        return PersonPlan(
            mode=mode,
            bbox=(x0, y0, x1, y1),
            face=face,
            head=(head_cx, head_cy, head_rx, head_ry),
            head_top=head_top,
            chin=chin,
            eye_y=eye_y,
            nose_y=nose_y,
            mouth_y=mouth_y,
            shoulder_y=shoulder_y,
            shoulder_l=shoulder_l,
            shoulder_r=shoulder_r,
            torso=torso,
            chest=chest,
        )

    # Full figure: build on standard 7.5-head proportions fitted to the box.
    shoulder_y = min(y1 - bbox_h * 0.06, chin + head_h * 0.26)
    hip_y = min(y1 - bbox_h * 0.14, head_top + head_h * 3.85)
    hip_y = max(hip_y, shoulder_y + head_h * 1.15)
    if mask is not None:
        s_left, s_right = row_extent(mask, int(shoulder_y), inset=0.02)
    else:
        s_left, s_right = int(x0), int(x1)
    shoulder_span = _clamp(s_right - s_left, head_w * 1.35, head_w * 2.35)
    body_cx = (s_left + s_right) / 2.0
    # Keep the shoulders centred on the head when the mask row also includes
    # an outstretched arm or a held prop.
    body_cx = body_cx * 0.55 + head_cx * 0.45
    if hog_box is not None:
        body_cx = hog_box.cx
        shoulder_span = min(shoulder_span, hog_box.w * 0.82)
    shoulder_l = (body_cx - shoulder_span / 2.0, shoulder_y)
    shoulder_r = (body_cx + shoulder_span / 2.0, shoulder_y)

    hip_span = shoulder_span * 0.82
    if mask is not None:
        h_left, h_right = row_extent(mask, int(hip_y), inset=0.03)
        hip_span = _clamp(h_right - h_left, head_w * 1.05, shoulder_span * 1.02)
        hip_cx = (h_left + h_right) / 2.0 * 0.6 + body_cx * 0.4
    else:
        hip_cx = body_cx
    hip_l = (hip_cx - hip_span / 2.0, hip_y)
    hip_r = (hip_cx + hip_span / 2.0, hip_y)

    chest = (
        body_cx,
        shoulder_y + (hip_y - shoulder_y) * 0.42,
        shoulder_span * 0.46,
        (hip_y - shoulder_y) * 0.56,
    )
    pelvis = (
        hip_cx,
        hip_y,
        hip_span * 0.44,
        head_h * 0.44,
    )

    bottom = y1 - bbox_h * 0.015
    knee_y = hip_y + (bottom - hip_y) * 0.52
    ankle_y = bottom
    leg_radius = head_w * 0.18
    knee_radius = head_w * 0.135
    ankle_radius = head_w * 0.09
    hip_offset = hip_span * 0.26
    leg_l = [
        (hip_cx - hip_offset, hip_y),
        (hip_cx - hip_offset - head_w * 0.035, knee_y),
        (hip_cx - hip_offset - head_w * 0.01, ankle_y),
    ]
    leg_r = [
        (hip_cx + hip_offset, hip_y),
        (hip_cx + hip_offset + head_w * 0.035, knee_y),
        (hip_cx + hip_offset + head_w * 0.01, ankle_y),
    ]

    elbow_y = shoulder_y + head_h * 1.35
    wrist_y = min(hip_y + head_h * 0.3, bottom - head_h * 0.1)
    arm_l = [
        shoulder_l,
        (shoulder_l[0] - head_w * 0.18, elbow_y),
        (shoulder_l[0] - head_w * 0.05, wrist_y),
    ]
    arm_r = [
        shoulder_r,
        (shoulder_r[0] + head_w * 0.18, elbow_y),
        (shoulder_r[0] + head_w * 0.05, wrist_y),
    ]

    return PersonPlan(
        mode=mode,
        bbox=(x0, y0, x1, y1),
        face=face,
        head=(head_cx, head_cy, head_rx, head_ry),
        head_top=head_top,
        chin=chin,
        eye_y=eye_y,
        nose_y=nose_y,
        mouth_y=mouth_y,
        shoulder_y=shoulder_y,
        shoulder_l=shoulder_l,
        shoulder_r=shoulder_r,
        torso=[],
        chest=chest,
        pelvis=pelvis,
        hip_l=hip_l,
        hip_r=hip_r,
        arm_l=arm_l,
        arm_r=arm_r,
        leg_l=leg_l,
        leg_r=leg_r,
        limb_radii=(leg_radius, knee_radius, ankle_radius),
    )


@dataclass
class AnimalPlan:
    mode: str  # "head" or "full"
    bbox: tuple[int, int, int, int]
    head: tuple[float, float, float, float]
    head_top: float
    chin: float
    muzzle: tuple[float, float, float, float]
    ears: list[PointList]
    eye_left: Point
    eye_right: Point
    nose: Point
    chest: tuple[float, float, float, float] | None = None
    body: tuple[float, float, float, float] | None = None
    legs: list[PointList] = field(default_factory=list)
    tail: PointList = field(default_factory=list)
    facing: int = -1


def animal_plan(context: Context) -> AnimalPlan:
    x0, y0, x1, y1 = _subject_box(context)
    bbox_w = max(1.0, x1 - x0)
    bbox_h = max(1.0, y1 - y0)
    mask = context.mask
    area_ratio = 0.0
    if mask is not None:
        area_ratio = float(np.count_nonzero(mask)) / max(1.0, bbox_w * bbox_h)
    info = analysis(context)
    cat = info["cat_faces"][0] if info["cat_faces"] else None
    close_up = area_ratio > 0.62 and bbox_h > context.height * 0.5
    if cat is not None and cat.area > context.height * context.width * 0.02:
        close_up = True

    if close_up:
        head_w = bbox_w * 0.64
        head_h = min(bbox_h * 0.86, head_w * 1.16)
        _, band_cx = _head_band(context, (x0, y0, x1, y1), None)
        head_cx = band_cx * 0.4 + (x0 + x1) / 2.0 * 0.6
        head_top = float(y0)
        head_cy = head_top + head_h / 2.0
        head_rx = head_w / 2.0
        head_ry = head_h / 2.0
        chin = head_cy + head_ry
        eye_y = head_cy - head_ry * 0.08

        if cat is not None:
            # Pointed cat-like ears.
            ears = [
                [
                    (head_cx - head_rx * 0.62, head_cy - head_ry * 0.42),
                    (head_cx - head_rx * 0.92, head_top + head_ry * 0.1),
                    (head_cx - head_rx * 0.38, head_top - head_ry * 0.04),
                ],
                [
                    (head_cx + head_rx * 0.62, head_cy - head_ry * 0.42),
                    (head_cx + head_rx * 0.92, head_top + head_ry * 0.1),
                    (head_cx + head_rx * 0.38, head_top - head_ry * 0.04),
                ],
            ]
        else:
            # Floppy ears hug the sides of the skull and hang below the eyes.
            if mask is not None:
                row_l, row_r = row_extent(mask, int(round(eye_y)))
            else:
                row_l, row_r = int(x0), int(x1)
            outer_l = max(float(row_l) + context.width * 0.005, head_cx - head_rx * 1.5)
            outer_r = min(float(row_r) - context.width * 0.005, head_cx + head_rx * 1.5)
            ears = [
                [
                    (head_cx - head_rx * 0.78, head_cy - head_ry * 0.42),
                    (outer_l, head_cy - head_ry * 0.22),
                    (outer_l + head_rx * 0.06, head_cy + head_ry * 0.28),
                    (head_cx - head_rx * 0.66, head_cy + head_ry * 0.4),
                ],
                [
                    (head_cx + head_rx * 0.78, head_cy - head_ry * 0.42),
                    (outer_r, head_cy - head_ry * 0.22),
                    (outer_r - head_rx * 0.06, head_cy + head_ry * 0.28),
                    (head_cx + head_rx * 0.66, head_cy + head_ry * 0.4),
                ],
            ]
        muzzle = (
            head_cx,
            head_cy + head_ry * 0.38,
            head_rx * 0.5,
            head_ry * 0.34,
        )
        return AnimalPlan(
            mode="head",
            bbox=(x0, y0, x1, y1),
            head=(head_cx, head_cy, head_rx, head_ry),
            head_top=head_top,
            chin=chin,
            muzzle=muzzle,
            ears=ears,
            eye_left=(head_cx - head_rx * 0.36, eye_y),
            eye_right=(head_cx + head_rx * 0.36, eye_y),
            nose=(head_cx, muzzle[1] - muzzle[3] * 0.55),
            facing=-1,
        )

    # Full / side view. The higher shoulder tells us which end holds the head.
    facing = -1
    if mask is not None:
        ys, xs = np.nonzero(mask)
        if len(xs):
            top_x = float(xs[np.argmin(ys)])
            # A head/ear is usually the highest point; choose that side.
            facing = -1 if top_x < (x0 + x1) / 2.0 else 1

    head_r = _clamp(bbox_h * 0.16, bbox_h * 0.1, bbox_w * 0.2)
    head_cx = x0 + bbox_w * (0.2 if facing < 0 else 0.8)
    head_cy = y0 + bbox_h * 0.24
    head = (head_cx, head_cy, head_r, head_r * 0.92)
    head_top = head_cy - head[3]
    chin = head_cy + head[3]
    muzzle = (
        head_cx + facing * head_r * 0.62,
        head_cy + head_r * 0.16,
        head_r * 0.38,
        head_r * 0.26,
    )
    ears = [
        [
            (head_cx - head_r * 0.55, head_cy - head_r * 0.5),
            (head_cx - head_r * 0.95, head_top + head_r * 0.1),
            (head_cx - head_r * 0.35, head_top - head_r * 0.05),
        ],
        [
            (head_cx + head_r * 0.1, head_cy - head_r * 0.5),
            (head_cx + head_r * 0.5, head_top - head_r * 0.05),
            (head_cx + head_r * 0.55, head_cy - head_r * 0.4),
        ],
    ]

    body_cx = (x0 + x1) / 2.0 - facing * head_r * 0.4
    body_cy = y0 + bbox_h * 0.56
    body_rx = min(bbox_w * 0.34, bbox_w * 0.5 - head_r * 0.4)
    body_ry = bbox_h * 0.25
    body = (body_cx, body_cy, body_rx, body_ry)

    leg_bottom = y1 - bbox_h * 0.01
    leg_top = body_cy + body_ry * 0.55
    front_x = body_cx - facing * body_rx * 0.55
    back_x = body_cx + facing * body_rx * 0.55
    leg_w = max(3.0, head_r * 0.25)
    legs = [
        [(front_x - leg_w * 0.9, leg_top), (front_x - leg_w * 1.15, leg_bottom)],
        [(front_x + leg_w * 0.9, leg_top), (front_x + leg_w * 1.1, leg_bottom)],
        [(back_x - leg_w * 0.9, leg_top), (back_x - leg_w * 1.15, leg_bottom)],
        [(back_x + leg_w * 0.9, leg_top), (back_x + leg_w * 1.1, leg_bottom)],
    ]
    tail_root = (body_cx - facing * body_rx * 0.92, body_cy - body_ry * 0.12)
    tail = [
        tail_root,
        (tail_root[0] - facing * head_r * 0.55, tail_root[1] - head_r * 0.45),
        (tail_root[0] - facing * head_r * 0.9, tail_root[1] - head_r * 0.05),
    ]

    return AnimalPlan(
        mode="full",
        bbox=(x0, y0, x1, y1),
        head=head,
        head_top=head_top,
        chin=chin,
        muzzle=muzzle,
        ears=ears,
        eye_left=(head_cx + facing * head_r * 0.22, head_cy - head_r * 0.12),
        eye_right=(head_cx + facing * head_r * 0.48, head_cy - head_r * 0.12),
        nose=(muzzle[0] + muzzle[2] * 0.7, muzzle[1] - muzzle[3] * 0.55),
        body=body,
        legs=legs,
        tail=tail,
        facing=facing,
    )


@dataclass
class PlacePlan:
    bbox: tuple[int, int, int, int]
    horizon_y: float
    skyline: PointList
    reflection: PointList
    vanishing: Point
    ridge_peak: Point


def _smooth_series(series: np.ndarray, width: int = 9) -> np.ndarray:
    if series.size == 0:
        return series
    kernel = np.ones(width) / float(width)
    padded = np.pad(series, (width // 2, width // 2), mode="edge")
    return np.convolve(padded, kernel, mode="valid")[: series.size]


def place_plan(context: Context) -> PlacePlan:
    info = analysis(context)
    h, w = context.height, context.width
    horizon = float(info["horizon_y"])
    skyline = info["skyline"]

    skyline_points: PointList = []
    if skyline is not None:
        valid = np.isfinite(skyline)
        if valid.mean() > 0.55:
            xs = np.arange(w)
            filtered = skyline.copy()
            if not valid.all():
                filtered[~valid] = np.interp(xs[~valid], xs[valid], skyline[valid])
            filtered = _smooth_series(filtered, 21)
            # The ridge must sit above the waterline. Sky pixels can reach the
            # horizon in a flat scene; clamping keeps the two lines separate.
            filtered = np.clip(filtered, h * 0.03, max(h * 0.05, horizon - h * 0.025))
            # Sample every few columns, then simplify so the construction line
            # stays a confident ridge rather than a noisy row of pixels.
            step = max(4, w // 48)
            sampled = [(float(x), float(filtered[x])) for x in range(0, w, step)]
            if sampled:
                sampled.append((float(w - 1), float(filtered[w - 1])))
                skyline_points = simplify_points(np.array(sampled), 2.0)
                skyline_points = chaikin(skyline_points, iterations=1)

    if not skyline_points:
        # Fallback: a shallow mountain ridge across the upper third.
        base = h * 0.3
        skyline_points = [
            (0.0, base + h * 0.05),
            (w * 0.2, base - h * 0.09),
            (w * 0.4, base + h * 0.01),
            (w * 0.58, base - h * 0.12),
            (w * 0.78, base + h * 0.03),
            (float(w), base + h * 0.08),
        ]

    horizon = _clamp(horizon, h * 0.32, h * 0.86)
    # Keep a readable gap between the ridge and the waterline.
    ridge_bottom = max(y for _, y in skyline_points)
    if horizon < ridge_bottom + h * 0.04:
        horizon = min(h * 0.9, ridge_bottom + h * 0.14)
    ridge_peak = max(skyline_points, key=lambda p: -p[1])

    # Reflection: mirror the ridge across the waterline. This is the strongest
    # secondary shape in a lake scene and reads as a deliberate construction
    # line, unlike an arbitrary arc near the bottom of the frame.
    reflection: PointList = []
    depth = 0.82
    for x, y in skyline_points:
        mirrored = horizon + (horizon - y) * depth
        reflection.append((float(x), float(_clamp(mirrored, horizon + 2.0, h * 0.97))))

    vanish = (w * 0.5, horizon)
    return PlacePlan(
        bbox=(0, 0, w - 1, h - 1),
        horizon_y=horizon,
        skyline=skyline_points,
        reflection=reflection,
        vanishing=vanish,
        ridge_peak=ridge_peak,
    )


def plan(context: Context) -> PersonPlan | AnimalPlan | PlacePlan | None:
    """Return (and cache) the construction plan for the current subject."""
    cached = context.meta.get("_construction_plan")
    if isinstance(cached, (PersonPlan, AnimalPlan, PlacePlan)):
        return cached
    if context.subject_type == "person":
        built = person_plan(context)
    elif context.subject_type == "animal":
        built = animal_plan(context)
    elif context.subject_type == "place":
        built = place_plan(context)
    else:
        built = None
    context.meta["_construction_plan"] = built
    return built
