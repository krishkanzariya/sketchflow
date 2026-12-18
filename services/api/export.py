"""Export a finished project as PDF, ZIP or animated GIF."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import zipfile

import cairosvg
from PIL import Image
from pypdf import PdfWriter

from pipeline.render import PAPER


def _step_paths(directory: Path, steps: list[dict], suffix: str) -> list[Path]:
    key = "svgUrl" if suffix == "svg" else "pngUrl"
    return [
        directory / Path(step[key]).name
        for step in steps
        if (directory / Path(step[key]).name).exists()
    ]


def _copy_step_files(archive: zipfile.ZipFile, directory: Path, steps: list[dict]) -> None:
    for step in steps:
        for key in ("svgUrl", "pngUrl"):
            path = directory / Path(step[key]).name
            if path.exists():
                archive.write(path, arcname=f"steps/{path.name}")


def build_pdf(directory: Path, steps: list[dict]) -> bytes:
    writer = PdfWriter()
    for svg_path in _step_paths(directory, steps, "svg"):
        pdf_bytes = cairosvg.svg2pdf(bytestring=svg_path.read_bytes())
        writer.append(BytesIO(pdf_bytes))
    if len(writer.pages) == 0:
        raise ValueError("Project has no rendered steps")
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def build_zip(directory: Path, project: dict) -> bytes:
    out = BytesIO()
    steps = project.get("steps", [])
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        _copy_step_files(archive, directory, steps)
        input_path = directory / "input.jpg"
        if input_path.exists():
            archive.write(input_path, arcname="reference.jpg")
        archive.writestr(
            "steps.json",
            __import__("json").dumps(
                {
                    "projectId": project.get("id"),
                    "subjectType": project.get("subjectType"),
                    "style": project.get("style"),
                    "includeColour": project.get("includeColour"),
                    "stepCount": len(steps),
                    "palette": project.get("palette", []),
                    "steps": [
                        {
                            "index": step["index"],
                            "stage": step["stage"],
                            "title": step["title"],
                            "instruction": step["instruction"],
                            "strokeCount": step["strokeCount"],
                        }
                        for step in steps
                    ],
                },
                indent=2,
            ),
        )
        archive.writestr(
            "README.txt",
            "SketchHelper drawing set\n"
            "========================\n\n"
            "Each numbered SVG/PNG is one cumulative drawing step. The last file is\n"
            "the finished drawing. Draw along in order: construction first, tone next,\n"
            "colour last.\n",
        )
    return out.getvalue()


def build_gif(directory: Path, steps: list[dict], max_width: int = 720) -> bytes:
    frames: list[Image.Image] = []
    for png_path in _step_paths(directory, steps, "png"):
        frame = Image.open(png_path).convert("RGB")
        if frame.width > max_width:
            height = round(frame.height * max_width / frame.width)
            frame = frame.resize((max_width, height), Image.Resampling.LANCZOS)
        frames.append(frame)
    if not frames:
        raise ValueError("Project has no rendered steps")

    # Hold the reference and final frames a little longer.
    durations = [1200] + [800] * max(0, len(frames) - 2) + [1600]
    out = BytesIO()
    frames[0].save(
        out,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations[: len(frames)],
        loop=0,
        optimize=True,
    )
    return out.getvalue()


__all__ = ["build_pdf", "build_zip", "build_gif", "PAPER"]
