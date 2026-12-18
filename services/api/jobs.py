"""Project processing job: runs the pipeline and records progress."""

from __future__ import annotations

import logging
from pathlib import Path

import storage
from pipeline.preprocess import decode_image
from pipeline.runner import run_pipeline

logger = logging.getLogger("sketchhelper.jobs")

STAGE_LABELS = {
    "queued": "Waiting to start",
    "preprocess": "Preparing the photo",
    "segment": "Finding the subject",
    "classify": "Reading the subject",
    "guides": "Setting up construction lines",
    "lineart": "Drawing the line sketch",
    "tone": "Shading the values",
    "colour": "Mixing the palette",
    "render": "Rendering the steps",
    "done": "Done",
    "error": "Something went wrong",
}


def process_project(project_id: str) -> None:
    """Blocking job entry point. Called in a background task / worker."""
    try:
        meta = storage.load_project(project_id)
        directory = storage.project_dir(project_id)
        input_path = directory / "input.jpg"
        if not input_path.exists():
            raise FileNotFoundError("Uploaded photo is missing")

        storage.update_project(
            project_id,
            status="processing",
            error=None,
            progress={"stage": "preprocess", "percent": 3, "label": STAGE_LABELS["preprocess"]},
        )

        def progress(stage: str, percent: int) -> None:
            storage.update_project(
                project_id,
                progress={
                    "stage": stage,
                    "percent": int(percent),
                    "label": STAGE_LABELS.get(stage, stage.replace("_", " ").title()),
                },
            )

        image = decode_image(input_path.read_bytes())
        context, steps = run_pipeline(
            image,
            directory,
            subject_type=meta.get("requestedSubjectType", "auto"),
            style=meta.get("style", "pencil"),
            include_colour=bool(meta.get("includeColour", True)),
            step_count=int(meta.get("stepCount", 10)),
            progress=progress,
        )

        public_steps = []
        for step in steps:
            public_steps.append(
                {
                    "index": step["index"],
                    "stage": step["stage"],
                    "phase": step["phase"],
                    "kind": step["kind"],
                    "title": step["title"],
                    "instruction": step["instruction"],
                    "svgUrl": f"/files/{project_id}/{step['svgFile']}",
                    "pngUrl": f"/files/{project_id}/{step['pngFile']}",
                    "newStrokeIds": step["newStrokeIds"],
                    "strokeCount": step["strokeCount"],
                    "newStrokeCount": step["newStrokeCount"],
                    "fillCount": step["fillCount"],
                }
            )

        storage.update_project(
            project_id,
            status="done",
            subjectType=context.subject_type,
            palette=context.palette,
            width=context.width,
            height=context.height,
            segmentation=context.meta.get("segmentation"),
            strokeCount=context.meta.get("stroke_count", 0),
            steps=public_steps,
            progress={"stage": "done", "percent": 100, "label": STAGE_LABELS["done"]},
        )
    except Exception as exc:  # noqa: BLE001 - job boundary must never crash the server
        logger.exception("Project %s failed", project_id)
        try:
            storage.update_project(
                project_id,
                status="error",
                error="We could not draw this photo. Try a sharper single-subject picture.",
                progress={"stage": "error", "percent": 100, "label": STAGE_LABELS["error"]},
            )
        except Exception:  # noqa: BLE001 - project may have been deleted mid-run
            logger.warning("Could not record failure for project %s", project_id)
