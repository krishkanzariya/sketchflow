from __future__ import annotations

import time

from fastapi.testclient import TestClient

import storage
from main import app


def _create(client: TestClient, portrait_bytes: bytes, **overrides):
    data = {
        "subject_type": "person",
        "step_count": "10",
        "style": "pencil",
        "include_colour": "true",
    }
    data.update(overrides)
    return client.post(
        "/api/projects",
        files={"file": ("portrait.jpg", portrait_bytes, "image/jpeg")},
        data=data,
    )


def _wait_for(client: TestClient, project_id: str, timeout: float = 60.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/api/projects/{project_id}").json()
        if body.get("status") in ("done", "error"):
            return body
        time.sleep(0.2)
    raise AssertionError(f"Project {project_id} did not finish in {timeout}s")


def test_health():
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_full_project_flow(portrait_bytes: bytes):
    with TestClient(app) as client:
        response = _create(client, portrait_bytes)
        assert response.status_code == 202, response.text
        project_id = response.json()["id"]
        project = _wait_for(client, project_id)
        assert project["status"] == "done", project
        assert project["error"] is None

        detail = client.get(f"/api/projects/{project_id}")
        assert detail.status_code == 200
        body = detail.json()
        assert body["subjectType"] == "person"
        assert len(body["steps"]) == 10
        assert body["palette"]

        steps_response = client.get(f"/api/projects/{project_id}/steps")
        assert steps_response.status_code == 200
        steps = steps_response.json()["steps"]
        assert steps[0]["kind"] == "reference"
        assert steps[-1]["svgUrl"].endswith(".svg")

        svg = client.get(steps[2]["svgUrl"])
        assert svg.status_code == 200
        assert svg.headers["content-type"].startswith("image/svg")
        png = client.get(steps[-1]["pngUrl"])
        assert png.status_code == 200
        assert png.headers["content-type"].startswith("image/png")

        for fmt, magic in (("pdf", b"%PDF"), ("zip", b"PK"), ("gif", b"GIF8")):
            exported = client.get(f"/api/projects/{project_id}/export?format={fmt}")
            assert exported.status_code == 200, exported.text
            assert exported.content.startswith(magic)
            assert exported.headers["content-disposition"].startswith("attachment;")

        listed = client.get("/api/projects")
        assert listed.status_code == 200
        assert any(item["id"] == project_id for item in listed.json()["projects"])

        deleted = client.delete(f"/api/projects/{project_id}")
        assert deleted.status_code == 204
        assert client.get(f"/api/projects/{project_id}").status_code == 404
        assert not storage.project_dir(project_id).exists()


def test_project_options_are_persisted(portrait_bytes: bytes):
    with TestClient(app) as client:
        response = _create(
            client,
            portrait_bytes,
            subject_type="animal",
            step_count="6",
            style="ink",
            include_colour="false",
        )
        assert response.status_code == 202
        project_id = response.json()["id"]
        project = _wait_for(client, project_id)
        assert project["status"] == "done", project
        assert project["subjectType"] == "animal"
        assert project["style"] == "ink"
        assert project["includeColour"] is False
        assert len(project["steps"]) == 6
        client.delete(f"/api/projects/{project_id}")


def test_validation_errors(portrait_bytes: bytes):
    with TestClient(app) as client:
        assert _create(client, portrait_bytes, step_count="7").status_code == 422
        assert _create(client, portrait_bytes, style="watercolour").status_code == 422
        assert _create(client, portrait_bytes, subject_type="robot").status_code == 422
        bad = client.post(
            "/api/projects",
            files={"file": ("bad.jpg", b"this is not an image", "image/jpeg")},
        )
        assert bad.status_code == 422
        assert client.get("/api/projects/00000000-0000-0000-0000-000000000000").status_code == 404
        assert client.get("/api/projects/../../etc/passwd").status_code == 404


def test_steps_endpoint_requires_finished_project(portrait_bytes: bytes):
    # Directly seed a queued project to exercise the 409 branch.
    directory = storage.create_project(
        requestedSubjectType="person",
        subjectType="person",
        style="pencil",
        includeColour=True,
        stepCount=10,
    )
    with TestClient(app) as client:
        response = client.get(f"/api/projects/{directory['id']}/steps")
        assert response.status_code == 409
        assert response.json()["detail"]["status"] == "queued"
        client.delete(f"/api/projects/{directory['id']}")
