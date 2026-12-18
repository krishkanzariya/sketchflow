"""SketchHelper FastAPI application."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from io import BytesIO
from typing import Literal

import cv2
import numpy as np
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

import config
import export as export_module
import jobs
import storage
from pipeline.preprocess import UnreadableImageError, decode_image

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("sketchhelper.api")

config.ensure_dirs()
storage.cleanup_expired()


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.ensure_dirs()
    removed = storage.cleanup_expired()
    if removed:
        logger.info("Removed %s expired project(s)", removed)
    yield


app = FastAPI(
    title=config.APP_NAME,
    version=config.API_VERSION,
    description="Turn a photo into a step-by-step drawing lesson.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/files", StaticFiles(directory=str(config.PROJECTS_DIR)), name="files")


def _load_project(project_id: str) -> dict:
    try:
        return storage.load_project(project_id)
    except (FileNotFoundError, ValueError):
        raise HTTPException(status_code=404, detail="Project not found") from None


def _save_input(image: np.ndarray, path) -> tuple[int, int]:
    height, width = image.shape[:2]
    longest = max(height, width)
    if longest > 2048:
        scale = 2048.0 / longest
        image = cv2.resize(image, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
        height, width = image.shape[:2]
    success, buffer = cv2.imencode(
        ".jpg",
        cv2.cvtColor(image, cv2.COLOR_RGB2BGR),
        [int(cv2.IMWRITE_JPEG_QUALITY), 90],
    )
    if not success:
        raise HTTPException(status_code=422, detail="Could not store the uploaded photo")
    path.write_bytes(buffer.tobytes())
    return width, height


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "sketchhelper", "version": config.API_VERSION}


@app.get("/")
def root() -> dict:
    return {
        "service": config.APP_NAME,
        "version": config.API_VERSION,
        "docs": "/docs",
        "health": "/api/health",
    }


@app.post("/api/projects", status_code=202)
async def create_project(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    subject_type: str = Form("auto"),
    step_count: int = Form(10),
    style: str = Form("pencil"),
    include_colour: bool = Form(True),
) -> dict:
    subject_type = subject_type.lower().strip()
    style = style.lower().strip()
    if subject_type not in config.SUBJECT_TYPES:
        raise HTTPException(status_code=422, detail=f"subject_type must be one of {', '.join(config.SUBJECT_TYPES)}")
    if style not in config.STYLES:
        raise HTTPException(status_code=422, detail="style must be 'pencil' or 'ink'")
    if step_count not in config.STEP_COUNTS:
        raise HTTPException(status_code=422, detail="step_count must be 6, 10 or 14")
    if file.content_type and not file.content_type.startswith("image/"):
        raise HTTPException(status_code=415, detail="Upload an image file")

    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Photo is too large")

    try:
        image = decode_image(data)
    except UnreadableImageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    storage.cleanup_expired()
    project_id = storage.new_id()
    directory = storage.project_dir(project_id)
    directory.mkdir(parents=True, exist_ok=True)
    width, height = _save_input(image, directory / "input.jpg")

    meta = storage.create_project(
        id=project_id,
        requestedSubjectType=subject_type,
        subjectType=None if subject_type == "auto" else subject_type,
        style=style,
        includeColour=bool(include_colour),
        stepCount=step_count,
        width=width,
        height=height,
        photoUrl=f"/files/{project_id}/input.jpg",
        palette=[],
    )
    background.add_task(jobs.process_project, project_id)
    return meta


@app.get("/api/projects")
def list_projects(limit: int = 40) -> dict:
    limit = max(1, min(limit, 100))
    items = storage.list_projects(limit=limit)
    # Omit the (potentially long) steps array from list responses.
    summaries = [{key: value for key, value in item.items() if key != "steps"} for item in items]
    return {"projects": summaries}


@app.get("/api/projects/{project_id}")
def get_project(project_id: str) -> dict:
    return _load_project(project_id)


@app.get("/api/projects/{project_id}/steps")
def get_steps(project_id: str) -> dict:
    project = _load_project(project_id)
    if project.get("status") != "done":
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Project is still processing",
                "status": project.get("status"),
                "progress": project.get("progress"),
            },
        )
    return {
        "projectId": project_id,
        "subjectType": project.get("subjectType"),
        "style": project.get("style"),
        "includeColour": project.get("includeColour"),
        "stepCount": len(project.get("steps", [])),
        "palette": project.get("palette", []),
        "photoUrl": project.get("photoUrl"),
        "width": project.get("width"),
        "height": project.get("height"),
        "steps": project.get("steps", []),
    }


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: str) -> Response:
    try:
        deleted = storage.delete_project(project_id)
    except ValueError:
        deleted = False
    if not deleted:
        raise HTTPException(status_code=404, detail="Project not found")
    return Response(status_code=204)


@app.get("/api/projects/{project_id}/export")
def export_project(project_id: str, format: Literal["pdf", "zip", "gif"] = "pdf") -> Response:
    project = _load_project(project_id)
    if project.get("status") != "done":
        raise HTTPException(status_code=409, detail="Project is not finished yet")

    directory = storage.project_dir(project_id)
    steps = project.get("steps", [])
    try:
        if format == "pdf":
            data = export_module.build_pdf(directory, steps)
            media_type = "application/pdf"
        elif format == "zip":
            data = export_module.build_zip(directory, project)
            media_type = "application/zip"
        else:
            data = export_module.build_gif(directory, steps)
            media_type = "image/gif"
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    filename = f"sketchhelper-{project_id[:8]}.{format}"
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
