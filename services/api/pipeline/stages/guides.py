"""Construction guides: frame, centre axis, proportion ticks and gesture."""

from __future__ import annotations

import cv2
import numpy as np

from ..anatomy import AnimalPlan, PersonPlan, PlacePlan, plan
from ..context import Context, Point, Stroke
from ..imageops import estimate_line_width, simplify_points
from ..primitives import fit_best_primitive


def _line(a: Point, b: Point, width: float, group: str) -> Stroke:
    return Stroke(id="", points=[a, b], width=width, smooth=False, group=group)


def _open(points: PointList, width: float, group: str) -> Stroke:
    return Stroke(id="", points=points, width=width, smooth=False, group=group)


PointList = list[Point]


def _frame(
    context: Context, plan_value: PersonPlan | AnimalPlan | PlacePlan | None, width: float
) -> list[Stroke]:
    if isinstance(plan_value, PlacePlan):
        pad_x = context.width * 0.02
        pad_y = context.height * 0.02
        x0, y0, x1, y1 = pad_x, pad_y, context.width - pad_x, context.height - pad_y
    elif plan_value is not None:
        x0, y0, x1, y1 = plan_value.bbox
        pad_x = max(4.0, (x1 - x0) * 0.02)
        pad_y = max(4.0, (y1 - y0) * 0.02)
        x0, y0, x1, y1 = x0 - pad_x, y0 - pad_y, x1 + pad_x, y1 + pad_y
    else:
        x0, y0, x1, y1 = context.subject_bbox()
    # Keep the frame inside the canvas: a bbox that touches the edge would
    # draw three of its four sides off-screen.
    margin = max(4.0, min(context.size) * 0.018)
    x0 = max(margin, float(x0))
    y0 = max(margin, float(y0))
    x1 = min(context.width - margin, float(x1))
    y1 = min(context.height - margin, float(y1))
    return [
        Stroke(
            id="",
            points=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            width=width,
            closed=True,
            smooth=False,
            group="bbox",
        )
    ]


def _person_guides(context: Context, person: PersonPlan, width: float) -> dict[str, list[Stroke]]:
    hx, hy, _, _ = person.head
    torso_bottom = person.bbox[3]
    axis_points = [
        (hx, person.head_top),
        (hx, person.chin),
        (person.chest[0], person.shoulder_y),
        (person.chest[0], torso_bottom),
    ]
    axis = [_open(axis_points, width * 0.9, "axis")]

    # Head-height ticks on the left edge: the classic proportion check.
    head_h = person.head[3] * 2.0
    divisions: list[Stroke] = []
    tick = max(5.0, (person.bbox[2] - person.bbox[0]) * 0.022)
    x0 = person.bbox[0] - tick * 0.15
    count = min(8, max(1, int((torso_bottom - person.head_top) / max(1.0, head_h))))
    for i in range(1, count + 1):
        y = person.head_top + head_h * i
        if y >= torso_bottom - head_h * 0.12:
            break
        divisions.append(_line((x0 - tick, y), (x0 + tick, y), width * 0.7, "divisions"))
    # Shoulder anchors double as proportion checks on every ladder length.
    for point in (person.shoulder_l, person.shoulder_r):
        divisions.append(
            _line((point[0] - tick, point[1]), (point[0] + tick, point[1]), width * 0.6, "divisions")
        )
    if person.hip_l and person.hip_r:
        for point in (person.hip_l, person.hip_r):
            divisions.append(
                _line((point[0] - tick, point[1]), (point[0] + tick, point[1]), width * 0.6, "divisions")
            )

    if person.mode == "portrait":
        gesture_points = [
            (hx, person.head_top),
            (hx, person.chin),
            (person.chest[0], person.shoulder_y),
            (person.chest[0], torso_bottom),
        ]
    else:
        bottom_x = (person.leg_l[-1][0] + person.leg_r[-1][0]) / 2.0
        gesture_points = [
            (hx, person.head_top),
            (person.chest[0], person.shoulder_y),
            (person.chest[0], person.chest[1]),
            (person.hip_l[0] if person.hip_l else person.chest[0], person.hip_l[1] if person.hip_l else person.chest[1]),
            (bottom_x, person.bbox[3]),
        ]
    return {
        "axis": axis,
        "divisions": divisions,
        "gesture": [_open(gesture_points, width * 1.25, "gesture")],
    }


def _animal_guides(
    context: Context, animal: AnimalPlan, width: float
) -> dict[str, list[Stroke]]:
    hx, hy, hrx, hry = animal.head
    if animal.mode == "head":
        axis = [
            _open(
                [
                    (hx, animal.head_top),
                    (hx, animal.muzzle[1] - animal.muzzle[3] * 0.4),
                    (hx, animal.muzzle[1] + animal.muzzle[3]),
                ],
                width * 0.9,
                "axis",
            )
        ]
        divisions: list[Stroke] = []
        gesture = [
            _open(
                [
                    (hx, animal.head_top),
                    (hx, animal.muzzle[1] - animal.muzzle[3] * 0.3),
                    (hx, animal.chin + hry * 0.12),
                ],
                width * 1.25,
                "gesture",
            )
        ]
    else:
        facing = animal.facing
        body = animal.body
        if body is None:
            axis, divisions, gesture = [], [], []
        else:
            bcx, bcy, brx, bry = body
            axis = [
                _open(
                    [
                        (hx, hy),
                        ((hx + bcx) / 2.0, (hy + bcy) / 2.0),
                        (bcx, bcy),
                        (bcx + facing * brx * 0.6, bcy + bry * 0.25),
                    ],
                    width * 0.9,
                    "axis",
                )
            ]
            divisions = []
            head_d = hrx * 2.0
            x = animal.bbox[0] + head_d
            tick = max(4.0, (animal.bbox[3] - animal.bbox[1]) * 0.014)
            while x < animal.bbox[2] and len(divisions) < 8:
                divisions.append(
                    _line(
                        (x, animal.bbox[1] - tick),
                        (x, animal.bbox[1] + tick),
                        width * 0.6,
                        "divisions",
                    )
                )
                x += head_d
            gesture = [
                _open(
                    [
                        (hx, hy - hry * 0.2),
                        ((hx + bcx) / 2.0, min(hy, bcy) - hry * 0.1),
                        (bcx, bcy),
                        (bcx + facing * brx * 0.95, bcy - bry * 0.2),
                    ],
                    width * 1.25,
                    "gesture",
                )
            ]
    return {"axis": axis, "divisions": divisions, "gesture": gesture}


def _place_guides(
    context: Context, place: PlacePlan, width: float
) -> dict[str, list[Stroke]]:
    h, w = float(context.height), float(context.width)
    horizon = [
        _line((0.0, place.horizon_y), (w, place.horizon_y), width * 1.0, "horizon")
    ]
    axis = [
        _line(
            (w * 0.5, place.horizon_y * 0.2),
            (w * 0.5, h),
            width * 0.6,
            "axis",
        )
    ]

    perspective: list[Stroke] = []
    if place.perspective_kind != "organic" and place.vanishing_points:
        # Draw converging perspective guide rays from each VP to frame edges
        for vp in place.vanishing_points:
            vx = max(-w * 2.0, min(w * 3.0, vp[0]))
            vy = place.horizon_y
            for target_x, target_y in (
                (0.0, 0.0),
                (w, 0.0),
                (0.0, h),
                (w, h),
            ):
                perspective.append(_line((vx, vy), (target_x, target_y), width * 0.55, "perspective"))

    # Step 3 gesture: a simplified ridge sweep (<= 10 vertices) for organic scenes,
    # or the main diagonal/perspective sweep for architectural scenes.
    if place.perspective_kind != "organic" and place.vanishing_points:
        vp = place.vanishing_points[0]
        gesture = [_line((0.0, h * 0.15), (w, h * 0.85), width * 1.05, "gesture")]
        if len(place.vanishing_points) == 1:
            gesture = [
                _line((0.0, 0.0), vp, width * 1.0, "gesture"),
                _line((w, h), vp, width * 1.0, "gesture"),
            ]
    else:
        arr = np.asarray(place.skyline, dtype=np.float32).reshape(-1, 1, 2)
        if len(arr) > 8:
            approx = cv2.approxPolyDP(arr, max(6.0, context.width * 0.025), False)
            simple_ridge = [(float(x), float(y)) for x, y in approx.reshape(-1, 2)]
        else:
            simple_ridge = list(place.skyline)
        gesture = [_open(simple_ridge, width * 1.15, "gesture")]

    return {
        "axis": axis,
        "divisions": [],
        "gesture": gesture,
        "horizon": horizon,
        "perspective": perspective,
    }


def build_guides(context: Context) -> dict[str, list[Stroke]]:
    width = max(1.0, estimate_line_width(context, context.style) * 0.55)
    plan_value = plan(context)
    groups: dict[str, list[Stroke]] = {
        "bbox": _frame(context, plan_value, width * 1.05),
        "axis": [],
        "divisions": [],
        "gesture": [],
        "horizon": [],
        "perspective": [],
    }
    object_masks: list[np.ndarray] = context.meta.get("object_masks") or []
    multi_object = len(object_masks) >= 2 and context.subject_type not in ("person", "place")
    if isinstance(plan_value, PersonPlan):
        groups.update(_person_guides(context, plan_value, width))
    elif isinstance(plan_value, AnimalPlan) and not multi_object:
        groups.update(_animal_guides(context, plan_value, width))
    elif isinstance(plan_value, PlacePlan):
        groups.update(_place_guides(context, plan_value, width))
    else:
        # Generic / multi-object: per-object bounding boxes + major/minor axis lines.
        masks = object_masks if object_masks else ([context.mask] if context.mask is not None else [])
        bboxes: list[Stroke] = []
        axes: list[Stroke] = []
        gestures: list[Stroke] = []
        for obj_mask in masks:
            prim = fit_best_primitive(obj_mask)
            if prim is None:
                continue
            bx0, by0, bx1, by1 = prim.bbox
            bboxes.append(
                Stroke(
                    id="",
                    points=[(float(bx0), float(by0)), (float(bx1), float(by0)), (float(bx1), float(by1)), (float(bx0), float(by1))],
                    width=width * 0.95,
                    closed=True,
                    smooth=False,
                    group="bbox",
                )
            )
            axes.append(_line(prim.minor_axis[0], prim.minor_axis[1], width * 0.85, "axis"))
            gestures.append(_line(prim.axes[0], prim.axes[1], width * 1.15, "gesture"))
        if bboxes:
            groups["bbox"] = bboxes
        if axes:
            groups["axis"] = axes
        if gestures:
            groups["gesture"] = gestures
    return groups
