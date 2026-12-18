"""Render the vector model to SVG and PNG."""

from __future__ import annotations

from pathlib import Path

import cairosvg

from .context import Context, Fill, Point, Step, Stroke

PAPER = "#fbfaf7"
PENCIL_OLD = "#a8a29e"
PENCIL_INK = "#57534e"
INK_OLD = "#d6d3d1"
INK_INK = "#09090b"
ACCENT = "#1d4ed8"
INK_ACCENT = "#1d4ed8"


def _fmt(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _polygon_path(points: list[Point], closed: bool = True) -> str:
    if not points:
        return ""
    commands = [f"M {_fmt(points[0][0])} {_fmt(points[0][1])}"]
    for x, y in points[1:]:
        commands.append(f"L {_fmt(x)} {_fmt(y)}")
    if closed:
        commands.append("Z")
    return " ".join(commands)


def _smooth_path(points: list[Point], closed: bool = False) -> str:
    """Catmull-Rom spline converted to cubic Bezier commands."""
    if len(points) < 3:
        return _polygon_path(points, closed)
    pts = list(points)
    if closed:
        pts = pts + [pts[0]]
    commands = [f"M {_fmt(pts[0][0])} {_fmt(pts[0][1])}"]
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i > 0 else pts[i]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        c1x, c1y = p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0
        c2x, c2y = p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0
        commands.append(
            f"C {_fmt(c1x)} {_fmt(c1y)} {_fmt(c2x)} {_fmt(c2y)} {_fmt(p2[0])} {_fmt(p2[1])}"
        )
    if closed:
        commands.append("Z")
    return " ".join(commands)


def _stroke_path(stroke: Stroke) -> str:
    if stroke.smooth and len(stroke.points) >= 3:
        return _smooth_path(stroke.points, stroke.closed)
    return _polygon_path(stroke.points, stroke.closed)


def _fill_path(fill: Fill) -> str:
    parts = [_polygon_path(fill.points, True)]
    for hole in fill.holes:
        parts.append(_polygon_path(hole, True))
    return " ".join(parts)


def _grid(width: int, height: int, color: str = "#ffffff", opacity: float = 0.55, width_px: float = 1.4) -> str:
    lines = []
    for fraction in (1 / 3, 2 / 3):
        x = width * fraction
        y = height * fraction
        lines.append(
            f'<line x1="{_fmt(x)}" y1="0" x2="{_fmt(x)}" y2="{height}" stroke="{color}" '
            f'stroke-opacity="{opacity}" stroke-width="{_fmt(width_px)}"/>'
        )
        lines.append(
            f'<line x1="0" y1="{_fmt(y)}" x2="{width}" y2="{_fmt(y)}" stroke="{color}" '
            f'stroke-opacity="{opacity}" stroke-width="{_fmt(width_px)}"/>'
        )
    return "".join(lines)


def build_svg(context: Context, step: Step, *, highlight: bool = True) -> str:
    width, height = context.size
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
    ]

    if step.kind == "reference":
        photo = context.meta.get("photo_gray_data_uri") or context.meta.get("photo_data_uri")
        if photo:
            parts.append(
                f'<image xlink:href="{photo}" x="0" y="0" width="{width}" height="{height}" '
                f'opacity="0.72" preserveAspectRatio="xMidYMid slice"/>'
            )
        parts.append(_grid(width, height))
        # Subject bounding box
        bx0, by0, bx1, by1 = context.subject_bbox()
        parts.append(
            f'<rect x="{_fmt(bx0)}" y="{_fmt(by0)}" width="{_fmt(max(1, bx1 - bx0))}" '
            f'height="{_fmt(max(1, by1 - by0))}" fill="none" stroke="{ACCENT}" '
            f'stroke-opacity="0.85" stroke-width="2" stroke-dasharray="6 4"/>'
        )
        # Light direction arrow in the top-left / top-right corner
        light = context.meta.get("light") or {"azimuth_deg": 315.0}
        import math

        az = math.radians(float(light.get("azimuth_deg", 315.0)))
        cx = width * 0.12
        cy = height * 0.10
        r = min(width, height) * 0.045
        # Arrow points in the direction light travels (from source toward subject)
        x1 = cx - math.cos(az) * r
        y1 = cy - math.sin(az) * r
        x2 = cx + math.cos(az) * r
        y2 = cy + math.sin(az) * r
        head = r * 0.42
        a1 = az + math.radians(150)
        a2 = az - math.radians(150)
        parts.append(
            f'<circle cx="{_fmt(x1)}" cy="{_fmt(y1)}" r="{_fmt(r * 0.28)}" fill="#facc15" stroke="#111" stroke-width="1.2"/>'
        )
        parts.append(
            f'<line x1="{_fmt(x1)}" y1="{_fmt(y1)}" x2="{_fmt(x2)}" y2="{_fmt(y2)}" '
            f'stroke="#111" stroke-width="2.2" stroke-linecap="round"/>'
        )
        parts.append(
            f'<polyline points="{_fmt(x2 + math.cos(a1) * head)},{_fmt(y2 + math.sin(a1) * head)} '
            f'{_fmt(x2)},{_fmt(y2)} {_fmt(x2 + math.cos(a2) * head)},{_fmt(y2 + math.sin(a2) * head)}" '
            f'fill="none" stroke="#111" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        parts.append(
            f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" fill="none" '
            f'stroke="#0c0a09" stroke-opacity="0.22" stroke-width="1"/>'
        )
        parts.append("</svg>")
        return "".join(parts)

    for fill in step.fills:
        path = _fill_path(fill)
        if not path:
            continue
        parts.append(
            f'<path d="{path}" fill="{fill.color}" fill-opacity="{fill.opacity:.2f}" '
            f'fill-rule="evenodd" stroke="none"/>'
        )

    stroke_map = context.stroke_map()
    is_ink = step.ink
    old_color = INK_INK if context.style == "ink" else PENCIL_INK
    faded_color = INK_OLD if context.style == "ink" else PENCIL_OLD
    accent = INK_ACCENT if context.style == "ink" else ACCENT

    for stroke_id in step.stroke_ids:
        stroke = stroke_map.get(stroke_id)
        if stroke is None or not stroke.points:
            continue
        is_new = highlight and stroke_id in step.new_stroke_ids
        is_pencil = context.style == "pencil"
        is_construction = stroke.kind in ("guide", "primitive", "landmark")
        if is_new:
            color, opacity, factor = accent, (0.88 if is_pencil else 1.0), (1.08 if is_pencil else 1.25)
        elif is_construction and step.kind in ("lineart", "tone", "colour"):
            # Keep construction strokes lightly visible as H/HB underdrawing (never deleted).
            color = faded_color
            opacity = min(0.28, stroke.opacity * 0.65)
            factor = 0.78
        elif is_ink:
            color = old_color
            opacity = (0.80 if is_pencil else 1.0) * min(1.0, stroke.opacity if is_construction else 1.0)
            factor = 0.90 if is_pencil else 1.22
        else:
            color = faded_color
            opacity = (0.58 if is_pencil else 0.52) * (0.85 if is_construction else 1.0)
            factor = 0.88 if is_pencil else 1.05
        d = _stroke_path(stroke)
        if not d:
            continue
        parts.append(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-opacity="{opacity:.2f}" '
            f'stroke-width="{_fmt(stroke.width * factor)}" stroke-linecap="round" '
            f'stroke-linejoin="round"/>'
        )

    if step.include_grid:
        parts.append(_grid(width, height, color="#78716c", opacity=0.25, width_px=1.0))

    parts.append("</svg>")
    return "".join(parts)


def render_steps(context: Context, directory: Path) -> list[dict]:
    directory.mkdir(parents=True, exist_ok=True)
    metadata: list[dict] = []
    for step in context.steps:
        svg = build_svg(context, step)
        svg_name = f"step_{step.index:02d}.svg"
        png_name = f"step_{step.index:02d}.png"
        (directory / svg_name).write_text(svg, encoding="utf-8")
        cairosvg.svg2png(
            bytestring=svg.encode("utf-8"),
            write_to=str(directory / png_name),
            output_width=context.width,
            output_height=context.height,
            background_color=PAPER,
        )
        metadata.append(
            {
                "index": step.index,
                "stage": step.stage,
                "phase": step.phase,
                "kind": step.kind,
                "title": step.title,
                "instruction": step.instruction,
                "svgFile": svg_name,
                "pngFile": png_name,
                "newStrokeIds": step.new_stroke_ids,
                "strokeCount": len(step.stroke_ids),
                "newStrokeCount": len(step.new_stroke_ids),
                "fillCount": len(step.fills),
            }
        )
    return metadata


__all__ = ["build_svg", "render_steps", "PAPER", "ACCENT"]
