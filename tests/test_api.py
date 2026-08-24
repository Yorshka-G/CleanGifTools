from __future__ import annotations

import io
import json
import shutil
import time
import uuid
from pathlib import Path

from PIL import Image

from backend.app import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def make_png() -> bytes:
    image = Image.new("RGB", (24, 16), "orange")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_job_lifecycle_and_result_headers() -> None:
    runtime = PROJECT_ROOT / ".runtime" / "test" / uuid.uuid4().hex
    runtime.mkdir(parents=True)
    app = create_app(runtime_root=runtime, dist_root=PROJECT_ROOT / "dist")
    client = app.test_client()
    try:
        assert client.get("/api/health").get_json()["ok"] is True
        response = client.post(
            "/api/jobs",
            data={
                "file": (io.BytesIO(make_png()), "sample.png"),
                "manifest": json.dumps({"version": 1, "operations": [], "compression": None}),
            },
            content_type="multipart/form-data",
        )
        assert response.status_code == 202
        job_id = response.get_json()["id"]

        status = None
        for _ in range(100):
            status = client.get(f"/api/jobs/{job_id}").get_json()
            if status["state"] in {"completed", "failed"}:
                break
            time.sleep(0.02)
        assert status is not None and status["state"] == "completed"

        result = client.get(f"/api/jobs/{job_id}/result")
        assert result.status_code == 200
        assert result.data.startswith(b"\x89PNG")
        assert result.headers["X-Output-Width"] == "24"
        assert result.headers["X-Output-Frames"] == "1"
        assert "sample_mosaic" in result.headers["Content-Disposition"]
    finally:
        app.extensions["job_manager"].shutdown()
        shutil.rmtree(runtime, ignore_errors=True)


def test_invalid_manifest_is_rejected() -> None:
    runtime = PROJECT_ROOT / ".runtime" / "test" / uuid.uuid4().hex
    runtime.mkdir(parents=True)
    app = create_app(runtime_root=runtime, dist_root=PROJECT_ROOT / "dist")
    client = app.test_client()
    try:
        response = client.post(
            "/api/jobs",
            data={"file": (io.BytesIO(make_png()), "x.png"), "manifest": "{}"},
            content_type="multipart/form-data",
        )
        assert response.status_code == 400
        assert response.get_json()["error"]["code"] == "invalid_manifest"
    finally:
        app.extensions["job_manager"].shutdown()
        shutil.rmtree(runtime, ignore_errors=True)
