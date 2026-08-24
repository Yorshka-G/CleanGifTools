from __future__ import annotations

import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .processing import (
    JobCancelled,
    ProcessResult,
    ProcessingError,
    build_output_name,
    process_image,
)


JOB_TTL_SECONDS = 30 * 60


@dataclass
class Job:
    job_id: str
    directory: Path
    filename: str
    manifest: dict[str, Any]
    state: str = "queued"
    phase: str = "等待处理"
    progress: float = 0.0
    warnings: list[str] = field(default_factory=list)
    error: dict[str, str] | None = None
    result: ProcessResult | None = None
    result_name: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event)

    @property
    def input_path(self) -> Path:
        return self.directory / "input.bin"

    @property
    def output_path(self) -> Path:
        return self.directory / "output.bin"

    def public(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.job_id,
            "state": self.state,
            "phase": self.phase,
            "progress": round(self.progress, 4),
            "warnings": self.warnings,
        }
        if self.error:
            payload["error"] = self.error
        if self.result:
            payload["result"] = {
                "filename": self.result_name,
                "bytes": len(self.result.data),
                "width": self.result.width,
                "height": self.result.height,
                "frames": self.result.frame_count,
                "targetReached": self.result.target_reached,
                "mimeType": self.result.mime_type,
            }
        return payload


class JobManager:
    def __init__(self, runtime_root: Path) -> None:
        self.runtime_root = runtime_root.resolve()
        self.jobs_root = (self.runtime_root / "jobs").resolve()
        self.jobs_root.mkdir(parents=True, exist_ok=True)
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gif-tool")
        self.cleanup_stale(force_disk=True)

    def create(self, filename: str, data: bytes, manifest: dict[str, Any]) -> Job:
        self.cleanup_stale()
        job_id = uuid.uuid4().hex
        directory = (self.jobs_root / job_id).resolve()
        if self.jobs_root not in directory.parents:
            raise RuntimeError("Invalid runtime path")
        directory.mkdir(parents=False, exist_ok=False)
        job = Job(job_id=job_id, directory=directory, filename=filename, manifest=manifest)
        job.input_path.write_bytes(data)
        with self._lock:
            self._jobs[job_id] = job
        self._executor.submit(self._run, job)
        return job

    def get(self, job_id: str) -> Job | None:
        self.cleanup_stale()
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.updated_at = time.time()
            return job

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            job.cancel_event.set()
            if job.state == "queued":
                job.state = "cancelled"
                job.phase = "已取消"
            job.updated_at = time.time()
            return True

    def _run(self, job: Job) -> None:
        if job.cancel_event.is_set():
            return
        job.state = "running"
        job.phase = "正在开始"
        job.updated_at = time.time()

        def update(phase: str, progress: float) -> None:
            with self._lock:
                job.phase = phase
                job.progress = progress
                job.updated_at = time.time()

        try:
            data = job.input_path.read_bytes()
            result = process_image(
                data,
                job.manifest,
                update,
                job.cancel_event.is_set,
                filename=job.filename,
                input_path=job.input_path,
            )
            if job.cancel_event.is_set():
                raise JobCancelled()
            job.output_path.write_bytes(result.data)
            compressed = job.manifest.get("compression") is not None
            has_operations = bool(job.manifest.get("operations"))
            converted = Path(job.filename).suffix.lower() == ".mp4"
            with self._lock:
                job.result = result
                job.result_name = build_output_name(
                    job.filename, result.extension, has_operations, compressed, converted
                )
                job.warnings = result.warnings
                job.state = "completed"
                job.phase = "处理完成"
                job.progress = 1.0
                job.updated_at = time.time()
        except JobCancelled:
            with self._lock:
                job.state = "cancelled"
                job.phase = "已取消"
                job.updated_at = time.time()
        except ProcessingError as exc:
            with self._lock:
                job.state = "failed"
                job.phase = "处理失败"
                job.error = {"code": exc.code, "message": exc.message}
                job.updated_at = time.time()
        except Exception:
            with self._lock:
                job.state = "failed"
                job.phase = "处理失败"
                job.error = {"code": "internal_error", "message": "处理图片时发生未知错误。"}
                job.updated_at = time.time()

    def cleanup_stale(self, force_disk: bool = False) -> None:
        now = time.time()
        stale_ids: list[str] = []
        with self._lock:
            for job_id, job in self._jobs.items():
                if job.state in {"completed", "failed", "cancelled"} and now - job.updated_at > JOB_TTL_SECONDS:
                    stale_ids.append(job_id)
            for job_id in stale_ids:
                job = self._jobs.pop(job_id)
                self._remove_directory(job.directory)

        if force_disk:
            for directory in self.jobs_root.iterdir():
                if directory.is_dir():
                    self._remove_directory(directory)

    def _remove_directory(self, directory: Path) -> None:
        resolved = directory.resolve()
        if self.jobs_root not in resolved.parents or resolved == self.jobs_root:
            return
        shutil.rmtree(resolved, ignore_errors=True)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
