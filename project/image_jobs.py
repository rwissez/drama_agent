# -*- coding: utf-8 -*-
"""Persistent, non-destructive image generation job records."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Dict, Iterable
import uuid


SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
TRANSITIONS = {
    "queued": {"running", "failed", "cancelled"},
    "running": {"succeeded", "failed"},
    "succeeded": set(), "failed": set(), "cancelled": set(),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ImageGenerationJobStore:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, job_id: str) -> Path:
        if not SAFE_ID.fullmatch(str(job_id or "")):
            raise ValueError("invalid image job id")
        return self.root / f"{job_id}.json"

    def _write(self, job: Dict[str, Any]) -> Dict[str, Any]:
        path = self._path(job["id"])
        handle, temporary_name = tempfile.mkstemp(prefix=".image-job-", suffix=".tmp", dir=self.root)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(job, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, path)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)
        return dict(job)

    def create(self, payload: Dict[str, Any], *, attempt: int = 1, parent_job_id: str = "") -> Dict[str, Any]:
        job_id = "imgjob-" + uuid.uuid4().hex
        now = _now()
        job = {
            "id": job_id, **dict(payload), "status": "queued", "attempt": int(attempt),
            "parent_job_id": parent_job_id, "asset_ids": [], "error": "",
            "created_at": now, "updated_at": now, "started_at": "", "finished_at": "",
        }
        return self._write(job)

    def get(self, job_id: str) -> Dict[str, Any]:
        path = self._path(job_id)
        if not path.is_file():
            raise KeyError(job_id)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("id") != job_id:
            raise ValueError("invalid image job record")
        return data

    def list(self) -> Iterable[Dict[str, Any]]:
        for path in sorted(self.root.glob("imgjob-*.json")):
            yield self.get(path.stem)

    def transition(self, job_id: str, status: str, *, asset_ids=None, error: str = "") -> Dict[str, Any]:
        job = self.get(job_id)
        current = str(job.get("status") or "")
        if status not in TRANSITIONS.get(current, set()):
            raise ValueError(f"不允许的生图任务状态转换：{current} → {status}")
        now = _now()
        job["status"] = status
        job["updated_at"] = now
        if status == "running":
            job["started_at"] = now
        if status in {"succeeded", "failed", "cancelled"}:
            job["finished_at"] = now
        if status == "succeeded":
            job["asset_ids"] = list(asset_ids or [])
            job["error"] = ""
        elif status == "failed":
            job["error"] = str(error or "图片生成失败")
        return self._write(job)

    def retry(self, job_id: str) -> Dict[str, Any]:
        previous = self.get(job_id)
        if previous.get("status") not in {"failed", "cancelled"}:
            raise ValueError("只有失败或已取消的任务可以重试")
        payload = {key: value for key, value in previous.items() if key not in {
            "id", "status", "attempt", "parent_job_id", "asset_ids", "error",
            "created_at", "updated_at", "started_at", "finished_at",
        }}
        return self.create(payload, attempt=int(previous.get("attempt") or 1) + 1, parent_job_id=job_id)

    def recover_interrupted(self, active_job_ids=()) -> list[Dict[str, Any]]:
        """Turn orphaned queued/running records into visible, retryable failures."""
        active = set(active_job_ids or ())
        recovered = []
        for job in list(self.list()):
            if job["id"] in active or job.get("status") not in {"queued", "running"}:
                continue
            recovered.append(self.transition(job["id"], "failed", error="程序中断，任务未完成；可创建非破坏式重试任务"))
        return recovered
