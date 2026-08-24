from __future__ import annotations

import json
import os
import threading
import webbrowser
from pathlib import Path

from flask import Flask, jsonify, request, send_file, send_from_directory
from werkzeug.serving import make_server

from backend.jobs import JobManager
from backend.processing import ProcessingError, validate_manifest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DIST_ROOT = PROJECT_ROOT / "dist"
RUNTIME_ROOT = PROJECT_ROOT / ".runtime"
MAX_UPLOAD_BYTES = 250 * 1024 * 1024


def create_app(runtime_root: Path | None = None, dist_root: Path | None = None) -> Flask:
    runtime = (runtime_root or RUNTIME_ROOT).resolve()
    distribution = (dist_root or DIST_ROOT).resolve()
    runtime.mkdir(parents=True, exist_ok=True)

    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    manager = JobManager(runtime)
    app.extensions["job_manager"] = manager

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Cache-Control"] = "no-store" if request.path.startswith("/api/") else "no-cache"
        return response

    @app.get("/api/health")
    def health():
        return jsonify(
            {
                "ok": True,
                "service": "GIF Mosaic Studio",
                "version": 7,
                "mp4": True,
                "compression": "lossy-lzw-with-explicit-scaling-v6",
            }
        )

    @app.post("/api/jobs")
    def create_job():
        upload = request.files.get("file")
        manifest_value = request.form.get("manifest")
        if upload is None or manifest_value is None:
            return _error("missing_fields", "请选择图片并提供任务参数。", 400)
        try:
            manifest = validate_manifest(json.loads(manifest_value))
        except json.JSONDecodeError:
            return _error("invalid_manifest", "任务参数不是有效 JSON。", 400)
        except ProcessingError as exc:
            return _error(exc.code, exc.message, 400)

        data = upload.read(MAX_UPLOAD_BYTES + 1)
        if not data:
            return _error("empty_file", "图片文件为空。", 400)
        if len(data) > MAX_UPLOAD_BYTES:
            return _error("file_too_large", "单个文件不能超过 250 MB。", 413)

        filename = Path(upload.filename or "image").name
        job = manager.create(filename, data, manifest)
        return jsonify(job.public()), 202

    @app.get("/api/jobs/<job_id>")
    def get_job(job_id: str):
        job = manager.get(job_id)
        if not job:
            return _error("job_not_found", "任务不存在或已经过期。", 404)
        return jsonify(job.public())

    @app.delete("/api/jobs/<job_id>")
    def cancel_job(job_id: str):
        if not manager.cancel(job_id):
            return _error("job_not_found", "任务不存在或已经过期。", 404)
        return jsonify({"ok": True})

    @app.get("/api/jobs/<job_id>/result")
    def get_result(job_id: str):
        job = manager.get(job_id)
        if not job:
            return _error("job_not_found", "任务不存在或已经过期。", 404)
        if job.state != "completed" or not job.result or not job.output_path.exists():
            return _error("result_not_ready", "任务尚未完成。", 409)
        response = send_file(
            job.output_path,
            mimetype=job.result.mime_type,
            as_attachment=True,
            download_name=job.result_name,
            conditional=False,
            max_age=0,
        )
        response.headers["X-Output-Bytes"] = str(len(job.result.data))
        response.headers["X-Output-Width"] = str(job.result.width)
        response.headers["X-Output-Height"] = str(job.result.height)
        response.headers["X-Output-Frames"] = str(job.result.frame_count)
        if job.result.target_reached is not None:
            response.headers["X-Target-Reached"] = "true" if job.result.target_reached else "false"
        return response

    @app.get("/")
    def index():
        if not (distribution / "index.html").exists():
            return (
                "<h1>隐格尚未构建 / Yinge has not been built</h1>"
                "<p>请运行 build_tool.ps1 后重新启动。 / Run build_tool.ps1, then start the application again.</p>",
                503,
                {"Content-Type": "text/html; charset=utf-8"},
            )
        return send_from_directory(distribution, "index.html")

    @app.get("/<path:path>")
    def assets(path: str):
        candidate = distribution / path
        if candidate.is_file():
            return send_from_directory(distribution, path)
        return send_from_directory(distribution, "index.html")

    return app


def _error(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status


def main() -> None:
    os.chdir(PROJECT_ROOT)
    app = create_app()
    requested_port = int(os.environ.get("GIF_TOOL_PORT", "0"))
    server = make_server("127.0.0.1", requested_port, app, threaded=True)
    port = server.server_port
    url = f"http://127.0.0.1:{port}"
    print("\n隐格已启动 / Yinge is running")
    print(f"地址 / URL: {url}")
    print("关闭此窗口或按 Ctrl+C 即可停止。 / Close this window or press Ctrl+C to stop.\n")
    if os.environ.get("GIF_TOOL_NO_BROWSER") != "1":
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.extensions["job_manager"].shutdown()


if __name__ == "__main__":
    main()
