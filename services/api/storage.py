"""Filesystem-backed project storage.

Projects live in ``DATA_DIR/projects/<uuid>/`` with a ``project.json`` metadata
file alongside the uploaded photo and rendered steps. Writes are atomic so the
polling frontend never reads a half-written JSON document.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config

PROJECT_ID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return str(uuid.uuid4())


def is_valid_id(project_id: str) -> bool:
    return bool(PROJECT_ID_RE.match(project_id))


def project_dir(project_id: str) -> Path:
    if not is_valid_id(project_id):
        raise ValueError("Invalid project id")
    return config.PROJECTS_DIR / project_id


def _meta_path(project_id: str) -> Path:
    return project_dir(project_id) / "project.json"


def save_project(meta: dict) -> dict:
    directory = project_dir(meta["id"])
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "project.json"
    temp = directory / "project.json.tmp"
    temp.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    os.replace(temp, target)
    return meta


def load_project(project_id: str) -> dict:
    path = _meta_path(project_id)
    if not path.exists():
        raise FileNotFoundError(project_id)
    return json.loads(path.read_text(encoding="utf-8"))


def create_project(**fields) -> dict:
    project_id = fields.pop("id", None) or new_id()
    meta = {
        "id": project_id,
        "status": "queued",
        "createdAt": now_iso(),
        "updatedAt": now_iso(),
        "progress": {"stage": "queued", "percent": 0},
        "steps": [],
        "error": None,
        **fields,
    }
    project_dir(project_id).mkdir(parents=True, exist_ok=True)
    return save_project(meta)


def update_project(project_id: str, **fields) -> dict:
    meta = load_project(project_id)
    meta.update(fields)
    meta["updatedAt"] = now_iso()
    return save_project(meta)


def delete_project(project_id: str) -> bool:
    directory = project_dir(project_id)
    if not directory.exists():
        return False
    shutil.rmtree(directory)
    return True


def list_projects(limit: int = 40) -> list[dict]:
    if not config.PROJECTS_DIR.exists():
        return []
    projects: list[dict] = []
    for directory in config.PROJECTS_DIR.iterdir():
        if not directory.is_dir() or not is_valid_id(directory.name):
            continue
        try:
            projects.append(load_project(directory.name))
        except (FileNotFoundError, json.JSONDecodeError):
            continue
    projects.sort(key=lambda meta: meta.get("createdAt", ""), reverse=True)
    return projects[:limit]


def cleanup_expired(retention_hours: float | None = None) -> int:
    """Delete projects older than the retention window."""
    hours = config.RETENTION_HOURS if retention_hours is None else retention_hours
    if hours <= 0 or not config.PROJECTS_DIR.exists():
        return 0
    cutoff = datetime.now(timezone.utc).timestamp() - hours * 3600
    removed = 0
    for directory in config.PROJECTS_DIR.iterdir():
        if not directory.is_dir() or not is_valid_id(directory.name):
            continue
        try:
            mtime = (directory / "project.json").stat().st_mtime
        except OSError:
            mtime = directory.stat().st_mtime
        if mtime < cutoff:
            shutil.rmtree(directory, ignore_errors=True)
            removed += 1
    return removed
