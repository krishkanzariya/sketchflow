"""Turn a mask plus detection anchors into an artist-friendly construction plan.

The goal is not anatomical accuracy from a model; it is a believable mannequin
that a learner can recognise: head oval, ribcage, pelvis, limb centre lines,
animal head/muzzle/ears and a landscape horizon. Every number is clamped to the
photo so unusual crops still produce drawable shapes.
"""

from __future__ import annotations

import math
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
    head_tilt_deg: float = 0.0
    head_yaw: float = 0.0  # -1..1 (negative=turned left, positive=turned right)
    # Measured facial landmarks (idealised into clean construction lines later).
    face_oval: PointList = field(default_factory=list)
    eye_l: Point | None = None
    eye_r: Point | None = None
    brow_l: Point | None = None
    brow_r: Point | None = None
    nose_l: Point | None = None
    nose_r: Point | None = None
    nose_center: Point | None = None
    mouth_l: Point | None = None
    mouth_r: Point | None = None
    mouth_center: Point | None = None
    chin_pt: Point | None = None
    face_cx: float = 0.0
    face_cy: float = 0.0
    face_rx: float = 0.0
    face_ry: float = 0.0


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


def _shoulder_points(
    mask: np.ndarray | None,
    box: tuple[int, int, int, int],
    chin: float,
    head_cx: float,
    head_rx: float,
    fallback_y: float,
    head_h: float,
) -> tuple[Point, Point]:
    """Find where the shoulders leave the neck on the left and right.

    The top of the torso silhouette on each side of the head is the real
    shoulder line. A tilted or three-quarter portrait has a sloped shoulder
    line; using one horizontal row makes the block-in read as a rectangle.
    """
    x0, y0, x1, y1 = box
    if mask is not None:
        ys, xs = np.nonzero(mask)
        if len(xs):
            y_min = max(float(y0), chin - head_h * 0.10)
            below = ys >= y_min
            head_band = max(1.0, head_rx * 0.80)
            left_mask = below & (xs < head_cx - head_band)
            right_mask = below & (xs > head_cx + head_band)
            if left_mask.any() and right_mask.any():
                lxs, lys = xs[left_mask], ys[left_mask]
                rxs, rys = xs[right_mask], ys[right_mask]
                ltop = float(lys.min())
                rtop = float(rys.min())
                tol = max(2.0, head_h * 0.04)
                lx = float(np.median(lxs[lys <= ltop + tol]))
                rx = float(np.median(rxs[rys <= rtop + tol]))
                margin = max(2.0, head_rx * 0.08)
                return (lx + margin, ltop), (rx - margin, rtop)
    if mask is not None:
        left, right = row_extent(mask, int(round(fallback_y)), inset=0.02)
    else:
        left, right = x0, x1
    span = float(right - left)
    return (float(left + span * 0.035), float(fallback_y)), (
        float(right - span * 0.035),
        float(fallback_y),
    )


def _fit_head_ellipse(
    mask: np.ndarray | None, box: tuple[int, int, int, int], band_ratio: float = 0.55
) -> tuple[float, float, float, float] | None:
    """Fit an upright cranium oval to the top band of an animal mask."""
    if mask is None:
        return None
    x0, y0, x1, y1 = box
    ys, xs = np.nonzero(mask)
    if len(xs) < 50:
        return None
    band_end = y0 + max(1.0, (y1 - y0) * band_ratio)
    keep = ys <= band_end
    if int(keep.sum()) < 50:
        return None
    pts = np.column_stack([xs[keep], ys[keep]]).astype(np.float32)
    try:
        (cx, cy), (w, h), angle = cv2.fitEllipse(pts)
    except cv2.error:
        return None
    if not all(math.isfinite(v) for v in (cx, cy, w, h, angle)) or w < 4 or h < 4:
        return None
    a, b = w / 2.0, h / 2.0
    theta = math.radians(angle)
    # Axis-aligned half-extents of the rotated fitted ellipse.
    rx = math.hypot(a * math.cos(theta), b * math.sin(theta))
    ry = math.hypot(a * math.sin(theta), b * math.cos(theta))
    return float(cx), float(cy), float(rx), float(ry)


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
    head_h = head_height
    head_w = head_width

    eye_y = head_top + head_h * 0.47
    nose_y = head_top + head_h * 0.67
    mouth_y = head_top + head_h * 0.81
    head_tilt_deg = 0.0
    head_yaw = 0.0
    face_oval: PointList = []
    eye_l: Point | None = None
    eye_r: Point | None = None
    brow_l: Point | None = None
    brow_r: Point | None = None
    nose_l: Point | None = None
    nose_r: Point | None = None
    nose_center: Point | None = None
    mouth_l: Point | None = None
    mouth_r: Point | None = None
    mouth_center: Point | None = None
    chin_pt: Point | None = None
    face_cx = face.cx if face is not None else head_cx
    face_cy = face.cy if face is not None else head_top + head_h * 0.52
    face_rx = (face.w * 0.46) if face is not None else head_w * 0.42
    face_ry = (face.h * 0.46) if face is not None else head_h * 0.42

    def _centroid(points: list[Point] | None) -> Point | None:
        if not points:
            return None
        return (
            float(np.mean([p[0] for p in points])),
            float(np.mean([p[1] for p in points])),
        )

    mp_face, mp_pose = mp_landmarks(context)
    if mp_face is not None:
        fx0, fy0, fx1, fy1 = mp_face.bbox
        fh = max(8.0, fy1 - fy0)
        # MediaPipe's oval starts at the hairline. The Loomis cranium sits over
        # the whole hair mass, so use the mask crown when it is plausible.
        forehead_top = max(0.0, fy0 - fh * 0.14)
        crown_limit = max(0.0, fy0 - fh * 0.62)
        crown = float(y0)
        if crown < crown_limit or crown > forehead_top:
            crown = forehead_top
        head_top = crown
        chin = min(float(y1), max(fy1, max(p[1] for p in mp_face.oval)))
        # Keep the skull centred on the mask's head band; only nudge it
        # toward the face so a tilted 3/4 head does not drift off the hair.
        head_cx = head_cx * 0.85 + mp_face.center[0] * 0.15

        eye_l = _centroid(mp_face.left_eye)
        eye_r = _centroid(mp_face.right_eye)
        if eye_l is not None and eye_r is not None and eye_l[0] > eye_r[0]:
            eye_l, eye_r = eye_r, eye_l
        if eye_l is not None and eye_r is not None:
            dx = eye_r[0] - eye_l[0]
            dy = eye_r[1] - eye_l[1]
            head_tilt_deg = _clamp(math.degrees(math.atan2(dy, dx)), -70.0, 70.0)
            eye_y = (eye_l[1] + eye_r[1]) / 2.0
        else:
            head_tilt_deg = 0.0

        rad = math.radians(head_tilt_deg)
        xax = np.array([math.cos(rad), math.sin(rad)])
        yax = np.array([-math.sin(rad), math.cos(rad)])
        origin = np.array(mp_face.center)
        face_cx, face_cy = float(origin[0]), float(origin[1])
        face_oval = [(float(p[0]), float(p[1])) for p in mp_face.oval]
        if face_oval:
            oval_arr = np.asarray(face_oval, dtype=np.float32)
            local = (oval_arr - origin) @ np.column_stack([xax, yax])
            face_rx = float((local[:, 0].max() - local[:, 0].min()) / 2.0)
            face_ry = float((local[:, 1].max() - local[:, 1].min()) / 2.0)
            chin_pt = (
                float(oval_arr[int(np.argmax(local[:, 1])), 0]),
                float(oval_arr[int(np.argmax(local[:, 1])), 1]),
            )
        # The skull oval is slightly wider than the measured face mask.
        head_w = max(head_width, face_rx * 2.0 * 1.16)
        head_w = _clamp(head_w, bbox_w * 0.16, bbox_w * 0.78)
        head_width = head_w
        chin = max(chin, face_cy + face_ry)
        chin = min(float(y1), chin)
        head_h = max(12.0, chin - head_top)
        head_ry = head_h / 2.0
        head_cy = head_top + head_ry

        def _extreme_x(points: list[Point] | None) -> tuple[Point | None, Point | None]:
            if not points:
                return None, None
            ordered = sorted(points, key=lambda p: float(np.dot(np.array(p) - origin, xax)))
            return _centroid([ordered[0]]), _centroid([ordered[-1]])

        brow_l = _centroid(mp_face.left_brow)
        brow_r = _centroid(mp_face.right_brow)
        if brow_l is not None and brow_r is not None and float(
            np.dot(np.array(brow_r) - np.array(brow_l), xax)
        ) < 0:
            brow_l, brow_r = brow_r, brow_l

        nose_l, nose_r = _extreme_x(mp_face.nose_base)
        nose_center = _centroid(mp_face.nose_base)
        if nose_center is not None:
            nose_y = nose_center[1]
            nose_local = np.array(nose_center) - origin
            head_yaw = _clamp(
                float(np.dot(nose_local, xax) / max(1.0, face_rx * 0.65)), -0.75, 0.75
            )
        mouth_l, mouth_r = _extreme_x(mp_face.lips_outer)
        mouth_center = _centroid(mp_face.lips_outer)
        if mouth_center is not None:
            mouth_y = mouth_center[1]

    if eye_l is None or eye_r is None:
        eye_l = (face_cx - face_rx * 0.44, eye_y)
        eye_r = (face_cx + face_rx * 0.44, eye_y)
    if brow_l is None or brow_r is None:
        brow_l = (face_cx - face_rx * 0.58, eye_y - face_ry * 0.28)
        brow_r = (face_cx + face_rx * 0.58, eye_y - face_ry * 0.28)
    if nose_center is None:
        nose_center = (face_cx, nose_y)
    if nose_l is None or nose_r is None:
        nose_l = (face_cx - face_rx * 0.18, nose_y + face_ry * 0.08)
        nose_r = (face_cx + face_rx * 0.18, nose_y - face_ry * 0.08)
    if mouth_center is None:
        mouth_center = (face_cx, mouth_y)
    if mouth_l is None or mouth_r is None:
        mouth_l = (face_cx - face_rx * 0.34, mouth_y + face_ry * 0.06)
        mouth_r = (face_cx + face_rx * 0.34, mouth_y - face_ry * 0.06)
    if chin_pt is None:
        chin_pt = (head_cx, chin)
    head_rx = head_width / 2.0
    head_cy = head_top + head_h / 2.0
    head_ry = head_h / 2.0

    # A head that leaves less than 4 head-heights of body below it is a
    # portrait/crop, not a full figure, unless pose landmarks show hips/legs.
    has_pose_hips = mp_pose is not None and mp_pose.hip_l is not None and mp_pose.hip_r is not None
    if mode == "full" and (y1 - chin) < head_h * 3.0 and not has_pose_hips:
        mode = "portrait"
    elif mode == "portrait" and has_pose_hips and (y1 - chin) >= head_h * 2.5:
        mode = "full"

    if mode == "portrait":
        if mp_pose is not None and mp_pose.shoulder_l is not None and mp_pose.shoulder_r is not None:
            sl, sr = mp_pose.shoulder_l, mp_pose.shoulder_r
            if sl[0] > sr[0]:
                sl, sr = sr, sl
            shoulder_l, shoulder_r = sl, sr
            shoulder_y = (sl[1] + sr[1]) / 2.0
        else:
            shoulder_y = min(y1 - bbox_h * 0.09, chin + head_h * 0.28)
            shoulder_l, shoulder_r = _shoulder_points(
                mask,
                (x0, y0, x1, y1),
                chin,
                head_cx,
                head_rx,
                shoulder_y,
                head_h,
            )
            if abs(shoulder_r[0] - shoulder_l[0]) < head_w * 1.2:
                mid = (shoulder_l[0] + shoulder_r[0]) / 2.0
                shoulder_l = (mid - head_w * 0.75, shoulder_l[1])
                shoulder_r = (mid + head_w * 0.75, shoulder_r[1])
            shoulder_y = max(shoulder_l[1], shoulder_r[1])
        torso_bottom = y1 - bbox_h * 0.01
        body_cx = (shoulder_l[0] + shoulder_r[0]) / 2.0

        # Measure the torso's visible width from the mask so the ribcage oval
        # covers the actual body mass instead of a generic narrow trapezoid.
        torso_centers: list[float] = []
        torso_widths: list[float] = []
        torso_h = max(1.0, torso_bottom - shoulder_y)
        if mask is not None:
            for frac in (0.14, 0.30, 0.46, 0.62, 0.78):
                row = int(round(shoulder_y + torso_h * frac))
                left, right = row_extent(mask, row, inset=0.02)
                if right - left > head_w * 1.05:
                    torso_centers.append((left + right) / 2.0)
                    torso_widths.append(float(right - left))
        if torso_widths:
            body_cx = _median(torso_centers, body_cx)
            torso_w = _median(torso_widths, bbox_w * 0.75)
        else:
            torso_w = bbox_w * 0.78

        # Extract visible arms from MediaPipe pose even in portrait/half-body crops
        arm_l: list[Point] = []
        arm_r: list[Point] = []
        if mp_pose is not None:
            l_pts = [p for p in (mp_pose.shoulder_l, mp_pose.elbow_l, mp_pose.wrist_l) if p is not None]
            r_pts = [p for p in (mp_pose.shoulder_r, mp_pose.elbow_r, mp_pose.wrist_r) if p is not None]
            if len(l_pts) >= 2:
                arm_l = l_pts
            if len(r_pts) >= 2:
                arm_r = r_pts

        chest = (
            body_cx,
            shoulder_y + torso_h * 0.52,
            _clamp(torso_w * 0.44, head_w * 0.55, bbox_w * 0.62),
            _clamp(torso_h * 0.47, head_h * 0.4, bbox_h * 0.45),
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
            torso=[],
            chest=chest,
            arm_l=arm_l,
            arm_r=arm_r,
            limb_radii=(head_w * 0.16, head_w * 0.12, head_w * 0.09),
            head_tilt_deg=head_tilt_deg,
            head_yaw=head_yaw,
            face_oval=face_oval,
            eye_l=eye_l,
            eye_r=eye_r,
            brow_l=brow_l,
            brow_r=brow_r,
            nose_l=nose_l,
            nose_r=nose_r,
            nose_center=nose_center,
            mouth_l=mouth_l,
            mouth_r=mouth_r,
            mouth_center=mouth_center,
            chin_pt=chin_pt,
            face_cx=face_cx,
            face_cy=face_cy,
            face_rx=face_rx,
            face_ry=face_ry,
        )

    # Full / 3-4 figure: prefer MediaPipe Pose joints when available, else 7.5-head proportions.
    if mp_pose is not None and mp_pose.shoulder_l is not None and mp_pose.shoulder_r is not None:
        sl, sr = mp_pose.shoulder_l, mp_pose.shoulder_r
        if sl[0] > sr[0]:
            sl, sr = sr, sl
        shoulder_l, shoulder_r = sl, sr
        shoulder_y = (sl[1] + sr[1]) / 2.0
        shoulder_span = max(head_w * 1.1, math.hypot(sr[0] - sl[0], sr[1] - sl[1]))
        body_cx = (sl[0] + sr[0]) / 2.0
    else:
        shoulder_y = min(y1 - bbox_h * 0.06, chin + head_h * 0.26)
        if mask is not None:
            s_left, s_right = row_extent(mask, int(shoulder_y), inset=0.02)
        else:
            s_left, s_right = int(x0), int(x1)
        shoulder_span = _clamp(s_right - s_left, head_w * 1.35, head_w * 2.35)
        body_cx = ((s_left + s_right) / 2.0) * 0.55 + head_cx * 0.45
        if hog_box is not None:
            body_cx = hog_box.cx
            shoulder_span = min(shoulder_span, hog_box.w * 0.82)
        shoulder_l = (body_cx - shoulder_span / 2.0, shoulder_y)
        shoulder_r = (body_cx + shoulder_span / 2.0, shoulder_y)

    if mp_pose is not None and mp_pose.hip_l is not None and mp_pose.hip_r is not None:
        hl, hr = mp_pose.hip_l, mp_pose.hip_r
        if hl[0] > hr[0]:
            hl, hr = hr, hl
        hip_l, hip_r = hl, hr
        hip_y = (hl[1] + hr[1]) / 2.0
        hip_cx = (hl[0] + hr[0]) / 2.0
        hip_span = max(head_w * 0.9, math.hypot(hr[0] - hl[0], hr[1] - hl[1]))
    else:
        hip_y = min(y1 - bbox_h * 0.14, head_top + head_h * 3.85)
        hip_y = max(hip_y, shoulder_y + head_h * 1.15)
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
        (body_cx + hip_cx) / 2.0,
        shoulder_y + (hip_y - shoulder_y) * 0.38,
        shoulder_span * 0.44,
        max(head_h * 0.4, (hip_y - shoulder_y) * 0.48),
    )
    pelvis = (
        hip_cx,
        hip_y,
        hip_span * 0.50,
        head_h * 0.42,
    )

    bottom = y1 - bbox_h * 0.015
    leg_radius = head_w * 0.18
    knee_radius = head_w * 0.135
    ankle_radius = head_w * 0.09

    if mp_pose is not None and (mp_pose.knee_l is not None or mp_pose.knee_r is not None):
        leg_l = [p for p in (hip_l, mp_pose.knee_l, mp_pose.ankle_l) if p is not None]
        leg_r = [p for p in (hip_r, mp_pose.knee_r, mp_pose.ankle_r) if p is not None]
    else:
        knee_y = hip_y + (bottom - hip_y) * 0.52
        ankle_y = bottom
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

    if mp_pose is not None and (mp_pose.elbow_l is not None or mp_pose.elbow_r is not None):
        arm_l = [p for p in (shoulder_l, mp_pose.elbow_l, mp_pose.wrist_l) if p is not None]
        arm_r = [p for p in (shoulder_r, mp_pose.elbow_r, mp_pose.wrist_r) if p is not None]
    else:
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
        head_tilt_deg=head_tilt_deg,
        head_yaw=head_yaw,
        face_oval=face_oval,
        eye_l=eye_l,
        eye_r=eye_r,
        brow_l=brow_l,
        brow_r=brow_r,
        nose_l=nose_l,
        nose_r=nose_r,
        nose_center=nose_center,
        mouth_l=mouth_l,
        mouth_r=mouth_r,
        mouth_center=mouth_center,
        chin_pt=chin_pt,
        face_cx=face_cx,
        face_cy=face_cy,
        face_rx=face_rx,
        face_ry=face_ry,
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


def _floppy_ears(
    context: Context,
    mask: np.ndarray | None,
    box: tuple[int, int, int, int],
    head: tuple[float, float, float, float],
    head_top: float,
    chin: float,
) -> list[PointList]:
    """Build floppy ear shapes that follow the mask's outer ear lobes.

    Each ear is one clean closed lobe: the outer edge is sampled from the
    silhouette between the top and bottom attachments, and the inner edge is a
    short arc of the skull ellipse. Three or four measured points per side read
    as a deliberate ear shape rather than a traced fur outline.
    """
    x0, y0, x1, y1 = box
    hx, hy, hrx, hry = head
    head_h = max(1.0, chin - head_top)
    y_start = max(head_top + head_h * 0.09, hy - hry * 0.66)
    y_end = min(chin - head_h * 0.04, hy + hry * 0.58)

    def fallback(side: str) -> PointList:
        if mask is not None:
            l, r = row_extent(mask, int(round(hy)), inset=0.01)
        else:
            l, r = int(x0), int(x1)
        if side == "left":
            outer = max(float(l) + 1.0, hx - hrx * 1.55)
            return [
                (hx - hrx * 0.70, hy - hry * 0.44),
                (outer, hy - hry * 0.18),
                (outer + hrx * 0.04, hy + hry * 0.30),
                (hx - hrx * 0.62, hy + hry * 0.44),
            ]
        outer = min(float(r) - 1.0, hx + hrx * 1.55)
        return [
            (hx + hrx * 0.70, hy - hry * 0.44),
            (outer, hy - hry * 0.18),
            (outer - hrx * 0.04, hy + hry * 0.30),
            (hx + hrx * 0.62, hy + hry * 0.44),
        ]

    if mask is None or y_end <= y_start + 4:
        return [fallback("left"), fallback("right")]

    ears: list[PointList] = []
    for side in ("left", "right"):
        outer: PointList = []
        rows = np.linspace(y_start, y_end, 7)
        for yv in rows:
            row = int(round(float(yv)))
            xs = np.where(mask[max(0, min(mask.shape[0] - 1, row))] > 0)[0]
            if len(xs) == 0:
                continue
            x = float(xs.min()) + 2.0 if side == "left" else float(xs.max()) - 2.0
            outer.append((x, float(yv)))
        if len(outer) < 3:
            ears.append(fallback(side))
            continue
        # Collapse near-duplicate rows so the lobe stays a simple shape.
        outer_simple = simplify_points(np.asarray(outer, dtype=np.float32).reshape(-1, 1, 2), 3.0)
        if len(outer_simple) < 2:
            outer_simple = outer
        if side == "left":
            angles = (140.0, 154.0, 168.0, 182.0, 198.0, 212.0)
        else:
            angles = (40.0, 26.0, 12.0, -2.0, -18.0, -32.0)
        inner: PointList = []
        for deg in angles:
            th = math.radians(deg)
            inner.append(
                (
                    hx + hrx * 0.95 * math.cos(th),
                    hy + hry * 0.95 * math.sin(th),
                )
            )
        ears.append(list(outer_simple) + inner)
    return ears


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
        head_top = float(y0)
        head_w = bbox_w * 0.64
        head_bottom = min(float(y1), y0 + bbox_h * 0.72)

        # Find where the head/ear silhouette narrows into the neck. That row
        # is the real lower edge of the head mass, so the head oval stops on
        # the animal's jaw instead of stretching down over the chest.
        if mask is not None:
            step = max(3, int(round(bbox_h / 48.0)))
            widths: list[tuple[int, float]] = []
            for row in range(int(y0), int(y1), step):
                xs = np.where(mask[row] > 0)[0]
                if len(xs) >= 2:
                    widths.append((row, float(xs.max() - xs.min())))
            if widths:
                peak_index = int(np.argmax([w for _, w in widths]))
                peak_y = widths[peak_index][0]
                after = [
                    (row, w)
                    for row, w in widths
                    if row > peak_y + bbox_h * 0.04 and row < y0 + bbox_h * 0.86
                ]
                if after:
                    neck_y, _ = min(after, key=lambda item: item[1])
                    head_bottom = min(
                        float(y1), max(y0 + bbox_h * 0.42, neck_y + bbox_h * 0.085)
                    )
        head_h = max(bbox_h * 0.42, min(bbox_h * 0.86, head_bottom - head_top))
        _, band_cx = _head_band(context, (x0, y0, x1, y1), None)
        head_cx = band_cx * 0.4 + (x0 + x1) / 2.0 * 0.6
        head_cy = head_top + head_h / 2.0
        head_rx = head_w / 2.0
        head_ry = head_h / 2.0
        chin = head_cy + head_ry
        head = (head_cx, head_cy, head_rx, head_ry)

        eye_mid_x = head_cx - head_rx * 0.11
        eye_y = head_cy - head_ry * 0.33
        eye_half = head_rx * 0.44
        eye_left = (eye_mid_x - eye_half, eye_y)
        eye_right = (eye_mid_x + eye_half, eye_y)

        muzzle = (
            head_cx + head_rx * 0.04,
            head_cy + head_ry * 0.48,
            head_rx * 0.48,
            head_ry * 0.35,
        )
        nose = (muzzle[0], muzzle[1] - muzzle[3] * 0.55)

        if cat is not None:
            # Pointed cat-like ears placed on the measured crown.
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
            ears = _floppy_ears(context, mask, (x0, y0, x1, y1), head, head_top, chin)

        # Neck/shoulder mass below a head close-up, measured from the mask.
        chest = None
        if mask is not None and y1 > chin + bbox_h * 0.05:
            ys, xs = np.nonzero(mask)
            below = ys >= chin
            if int(below.sum()) > 500:
                bx, by = xs[below], ys[below]
                chest_w = float(bx.max() - bx.min())
                chest_top = float(by.min())
                chest_bottom = float(by.max())
                chest = (
                    float(bx.min() + bx.max()) / 2.0,
                    (chest_top + chest_bottom) / 2.0,
                    max(head_rx * 0.6, chest_w * 0.44),
                    max(head_ry * 0.22, (chest_bottom - chest_top) * 0.55),
                )

        return AnimalPlan(
            mode="head",
            bbox=(x0, y0, x1, y1),
            head=head,
            head_top=head_top,
            chin=chin,
            muzzle=muzzle,
            ears=ears,
            eye_left=eye_left,
            eye_right=eye_right,
            nose=nose,
            chest=chest,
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
    perspective_kind: str = "organic"
    vanishing_points: list[Point] = field(default_factory=list)
    has_reflection: bool = False
    layer_boxes: list[tuple[float, float, float, float]] = field(default_factory=list)


def _smooth_series(series: np.ndarray, width: int = 9) -> np.ndarray:
    if series.size == 0:
        return series
    kernel = np.ones(width) / float(width)
    padded = np.pad(series, (width // 2, width // 2), mode="edge")
    return np.convolve(padded, kernel, mode="valid")[: series.size]


def place_plan(context: Context) -> PlacePlan:
    from .perspective import detect_perspective

    info = analysis(context)
    h, w = context.height, context.width
    persp = detect_perspective(context, float(info["horizon_y"]))
    horizon = persp.horizon_y if persp.kind != "organic" else float(info["horizon_y"])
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
    # Keep a readable gap between the ridge and the waterline when organic.
    ridge_bottom = max(y for _, y in skyline_points)
    if persp.kind == "organic" and horizon < ridge_bottom + h * 0.04:
        horizon = min(h * 0.9, ridge_bottom + h * 0.14)
    ridge_peak = max(skyline_points, key=lambda p: -p[1])

    # Detect water reflection by vertical mirror correlation across the horizon.
    gray = cv2.cvtColor(context.image, cv2.COLOR_RGB2GRAY).astype(np.float32)
    band = min(int(horizon), int(h - horizon), max(20, h // 5))
    has_reflection = False
    if persp.kind == "organic" and band >= 20:
        above = gray[int(horizon) - band : int(horizon), :]
        below = gray[int(horizon) : int(horizon) + band, :][::-1, :]
        if above.shape == below.shape and above.std() > 1e-3 and below.std() > 1e-3:
            corr = float(np.corrcoef(above.ravel(), below.ravel())[0, 1])
            has_reflection = corr > 0.25

    reflection: PointList = []
    if has_reflection:
        depth = 0.82
        for x, y in skyline_points:
            mirrored = horizon + (horizon - y) * depth
            reflection.append((float(x), float(_clamp(mirrored, horizon + 2.0, h * 0.97))))

    # Extract up to 4 major foreground/midground structural blocks from detected
    # object masks or contour regions so buildings/trees are blocked as primitives.
    layer_boxes: list[tuple[float, float, float, float]] = []
    obj_masks: list[np.ndarray] = context.meta.get("object_masks") or []
    for obj_m in obj_masks[:4]:
        if obj_m is None or not obj_m.any():
            continue
        ys_m, xs_m = np.nonzero(obj_m)
        bx0, by0, bx1, by1 = float(xs_m.min()), float(ys_m.min()), float(xs_m.max()), float(ys_m.max())
        if (bx1 - bx0) * (by1 - by0) < w * h * 0.85:
            layer_boxes.append((bx0, by0, bx1, by1))

    vanish = persp.vanishing_points[0] if persp.vanishing_points else (w * 0.5, horizon)
    return PlacePlan(
        bbox=(0, 0, w - 1, h - 1),
        horizon_y=horizon,
        skyline=skyline_points,
        reflection=reflection,
        vanishing=vanish,
        ridge_peak=ridge_peak,
        perspective_kind=persp.kind,
        vanishing_points=persp.vanishing_points,
        has_reflection=has_reflection,
        layer_boxes=layer_boxes,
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
