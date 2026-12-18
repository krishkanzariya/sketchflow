"""MediaPipe Face & Pose landmark detection for accurate organ and joint placement."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .context import Context, Point

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
FACE_MODEL = MODELS_DIR / "face_landmarker.task"
POSE_MODEL = MODELS_DIR / "pose_landmarker_lite.task"

FACE_OVAL_IDX = [
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288,
    397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136,
    172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109,
]
LEFT_EYE_IDX = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
RIGHT_EYE_IDX = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
LEFT_BROW_IDX = [70, 63, 105, 66, 107]
RIGHT_BROW_IDX = [300, 293, 334, 296, 336]
NOSE_BRIDGE_IDX = [168, 6, 197, 195, 5, 4]
NOSE_BASE_IDX = [98, 97, 2, 326, 327]
LIPS_OUTER_IDX = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
LIPS_PART_IDX = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308]


@dataclass
class FaceLandmarks:
    oval: list[Point]
    left_eye: list[Point]
    right_eye: list[Point]
    left_brow: list[Point]
    right_brow: list[Point]
    nose_bridge: list[Point]
    nose_base: list[Point]
    lips_outer: list[Point]
    lips_part: list[Point]
    bbox: tuple[float, float, float, float]
    center: Point


@dataclass
class PoseLandmarks:
    nose: Point | None
    shoulder_l: Point | None
    shoulder_r: Point | None
    elbow_l: Point | None
    elbow_r: Point | None
    wrist_l: Point | None
    wrist_r: Point | None
    hip_l: Point | None
    hip_r: Point | None
    knee_l: Point | None
    knee_r: Point | None
    ankle_l: Point | None
    ankle_r: Point | None


def _pts(lms, indices: list[int], w: int, h: int) -> list[Point]:
    return [(float(lms[i].x * w), float(lms[i].y * h)) for i in indices if i < len(lms)]


def detect_face_landmarks(image: np.ndarray) -> FaceLandmarks | None:
    if not FACE_MODEL.exists():
        return None
    try:
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
    except Exception:  # noqa: BLE001
        return None

    h, w = image.shape[:2]
    mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(image))
    opts = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(FACE_MODEL)),
        num_faces=1,
        min_face_detection_confidence=0.45,
        min_face_presence_confidence=0.45,
    )
    try:
        with vision.FaceLandmarker.create_from_options(opts) as landmarker:
            res = landmarker.detect(mp_img)
    except Exception:  # noqa: BLE001
        return None

    if not res.face_landmarks:
        return None
    lms = res.face_landmarks[0]
    oval = _pts(lms, FACE_OVAL_IDX, w, h)
    if not oval:
        return None
    xs = [p[0] for p in oval]
    ys = [p[1] for p in oval]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    return FaceLandmarks(
        oval=oval,
        left_eye=_pts(lms, LEFT_EYE_IDX, w, h),
        right_eye=_pts(lms, RIGHT_EYE_IDX, w, h),
        left_brow=_pts(lms, LEFT_BROW_IDX, w, h),
        right_brow=_pts(lms, RIGHT_BROW_IDX, w, h),
        nose_bridge=_pts(lms, NOSE_BRIDGE_IDX, w, h),
        nose_base=_pts(lms, NOSE_BASE_IDX, w, h),
        lips_outer=_pts(lms, LIPS_OUTER_IDX, w, h),
        lips_part=_pts(lms, LIPS_PART_IDX, w, h),
        bbox=(x0, y0, x1, y1),
        center=((x0 + x1) / 2.0, (y0 + y1) / 2.0),
    )


def detect_pose_landmarks(image: np.ndarray) -> PoseLandmarks | None:
    if not POSE_MODEL.exists():
        return None
    try:
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
    except Exception:  # noqa: BLE001
        return None

    h, w = image.shape[:2]
    mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(image))
    opts = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(POSE_MODEL)),
        num_poses=1,
        min_pose_detection_confidence=0.45,
        min_pose_presence_confidence=0.45,
    )
    try:
        with vision.PoseLandmarker.create_from_options(opts) as landmarker:
            res = landmarker.detect(mp_img)
    except Exception:  # noqa: BLE001
        return None

    if not res.pose_landmarks:
        return None
    lms = res.pose_landmarks[0]

    def pt(idx: int, min_vis: float = 0.35) -> Point | None:
        if idx >= len(lms):
            return None
        lm = lms[idx]
        vis = getattr(lm, "visibility", 1.0)
        if vis is not None and vis < min_vis:
            return None
        return (float(lm.x * w), float(lm.y * h))

    return PoseLandmarks(
        nose=pt(0),
        shoulder_l=pt(11),
        shoulder_r=pt(12),
        elbow_l=pt(13),
        elbow_r=pt(14),
        wrist_l=pt(15),
        wrist_r=pt(16),
        hip_l=pt(23),
        hip_r=pt(24),
        knee_l=pt(25),
        knee_r=pt(26),
        ankle_l=pt(27),
        ankle_r=pt(28),
    )


def mp_landmarks(context: Context) -> tuple[FaceLandmarks | None, PoseLandmarks | None]:
    """Detect and cache MediaPipe face and pose landmarks on the context."""
    cached = context.meta.get("_mp_landmarks")
    if isinstance(cached, tuple) and len(cached) == 2:
        return cached
    face = detect_face_landmarks(context.image)
    pose = detect_pose_landmarks(context.image)
    context.meta["_mp_landmarks"] = (face, pose)
    return face, pose
