# -*- coding: utf-8 -*-
"""本地 JSON 项目仓库。"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Dict, List, Optional


SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
ARTIFACT_KINDS = {
    "elaborations",
    "scene_plans",
    "storyboard_reviews",
    "enriched_scenes",
    "compiled_prompts",
    "shot_asset_bindings",
}
DOCUMENT_NAMES = {"story_bible": "story_bible.json", "preprocess": "preprocess.json"}
ROUTE_STAGES = {
    "macro_analysis",
    "script_elaboration",
    "scene_beats",
    "coarse_storyboard",
    "storyboard_review",
    "storyboard_rewrite",
    "shot_enrichment",
    "shot_revision",
}


class ProjectRepository:
    def __init__(self, root="projects"):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _validate_id(value: str, label="id") -> str:
        if not value or not SAFE_ID.fullmatch(str(value)):
            raise ValueError(f"invalid {label}")
        return str(value)

    def _project_dir(self, project_id: str) -> Path:
        return self.root / self._validate_id(project_id, "project_id")

    def project_directory(self, project_id: str) -> Path:
        """Return an existing project's validated root for binary asset/package services."""
        self.get(project_id)
        return self._project_dir(project_id)

    @staticmethod
    def _atomic_text(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(prefix=".write-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(text)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def _atomic_json(self, path: Path, data: Dict) -> None:
        self._atomic_text(path, json.dumps(data, ensure_ascii=False, indent=2))

    def create(self, script: str, mode: str, initial: Optional[Dict] = None) -> Dict:
        now = dt.datetime.now().astimezone()
        project_id = now.strftime("p%Y%m%d%H%M%S%f-") + uuid.uuid4().hex[:10]
        directory = self._project_dir(project_id)
        directory.mkdir(parents=True, exist_ok=False)
        for name in ARTIFACT_KINDS | {"revisions"}:
            (directory / name).mkdir()
        (directory / "assets" / "files").mkdir(parents=True)
        (directory / "packages").mkdir()
        initial = dict(initial or {})
        metadata = {
            "project_id": project_id,
            "title": initial.pop("title", "未命名项目"),
            "mode": mode,
            "schema_version": "2.0",
            "status": "created",
            "created_at": now.isoformat(timespec="seconds"),
            "updated_at": now.isoformat(timespec="seconds"),
            "selected_art_direction_id": None,
            "scene_statuses": {},
            "route_snapshot": {},
            "knowledge_selection": {"mode": "single", "pack_ids": []},
            "route_overrides": {},
            "last_error": "",
        }
        metadata.update(initial)
        self._atomic_json(directory / "project.json", metadata)
        self._atomic_text(directory / "source_script.txt", script)
        return metadata

    def get(self, project_id: str) -> Dict:
        path = self._project_dir(project_id) / "project.json"
        if not path.is_file():
            raise FileNotFoundError(project_id)
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("project_id") != project_id:
            raise ValueError("project metadata id mismatch")
        return data

    def save(self, project_id: str, metadata: Dict) -> Dict:
        current = self.get(project_id)
        merged = dict(current)
        merged.update(metadata)
        merged["project_id"] = project_id
        merged["updated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        self._atomic_json(self._project_dir(project_id) / "project.json", merged)
        return merged

    def delete(self, project_id: str) -> None:
        """永久删除项目目录（含脚本、分镜、Prompt 与全部历史修订）。"""
        safe_id = self._validate_id(project_id, "project_id")
        directory = self.root / safe_id
        if not directory.is_dir():
            raise FileNotFoundError(project_id)
        shutil.rmtree(directory)

    def read_script(self, project_id: str) -> str:
        self.get(project_id)
        return (self._project_dir(project_id) / "source_script.txt").read_text(encoding="utf-8")

    def get_configuration(self, project_id: str) -> Dict:
        metadata = self.get(project_id)
        return {
            "knowledge_selection": dict(metadata.get("knowledge_selection") or {"mode": "single", "pack_ids": []}),
            "route_overrides": dict(metadata.get("route_overrides") or {}),
        }

    def save_configuration(self, project_id: str, data: Dict) -> Dict:
        current = self.get_configuration(project_id)
        selection = dict(data.get("knowledge_selection", current["knowledge_selection"]) or {})
        mode = selection.get("mode", "single")
        if mode not in {"single", "parallel"}:
            raise ValueError("knowledge selection mode must be single or parallel")
        pack_ids = []
        for value in selection.get("pack_ids") or []:
            safe = self._validate_id(value, "knowledge_pack_id")
            if safe not in pack_ids:
                pack_ids.append(safe)
        if mode == "single" and len(pack_ids) > 1:
            raise ValueError("single mode accepts at most one knowledge pack")
        if mode == "parallel" and len(pack_ids) < 2:
            raise ValueError("parallel mode requires at least two knowledge packs")
        overrides = data.get("route_overrides", current["route_overrides"]) or {}
        normalized_routes = {}
        for stage, route in overrides.items():
            if stage not in ROUTE_STAGES:
                raise ValueError(f"unknown route override stage: {stage}")
            primary = self._validate_id((route or {}).get("primary_profile_id"), "primary_profile_id")
            fallback = str((route or {}).get("fallback_profile_id") or "")
            if fallback:
                fallback = self._validate_id(fallback, "fallback_profile_id")
            normalized_routes[stage] = {"primary_profile_id": primary, "fallback_profile_id": fallback}
        result = {"knowledge_selection": {"mode": mode, "pack_ids": pack_ids}, "route_overrides": normalized_routes}
        self.save(project_id, result)
        return result

    def list_projects(self) -> List[Dict]:
        projects = []
        for path in self.root.iterdir():
            if not path.is_dir() or not SAFE_ID.fullmatch(path.name):
                continue
            try:
                projects.append(self.get(path.name))
            except (OSError, ValueError, json.JSONDecodeError):
                projects.append({"project_id": path.name, "status": "needs_repair", "title": "项目文件损坏"})
        return sorted(projects, key=lambda item: item.get("created_at", ""), reverse=True)

    def _artifact_path(self, project_id: str, kind: str, entity_id: str) -> Path:
        if kind not in ARTIFACT_KINDS:
            raise ValueError("invalid artifact kind")
        self.get(project_id)
        return self._project_dir(project_id) / kind / f"{self._validate_id(entity_id, 'entity_id')}.json"

    def write_artifact(self, project_id: str, kind: str, entity_id: str, data: Dict, snapshot=False) -> None:
        path = self._artifact_path(project_id, kind, entity_id)
        if snapshot and path.is_file():
            previous = json.loads(path.read_text(encoding="utf-8"))
            revision = previous.get("revision", 0)
            stamp = dt.datetime.now().strftime("%Y%m%d%H%M%S%f")
            snap = self._project_dir(project_id) / "revisions" / f"{stamp}-{entity_id}-r{revision}.json"
            self._atomic_json(snap, previous)
        self._atomic_json(path, data)

    def read_artifact(self, project_id: str, kind: str, entity_id: str) -> Optional[Dict]:
        path = self._artifact_path(project_id, kind, entity_id)
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def delete_artifact(self, project_id: str, kind: str, entity_id: str) -> None:
        path = self._artifact_path(project_id, kind, entity_id)
        if path.is_file():
            path.unlink()

    def write_document(self, project_id: str, name: str, data: Dict) -> None:
        if name not in DOCUMENT_NAMES:
            raise ValueError("invalid document name")
        self.get(project_id)
        self._atomic_json(self._project_dir(project_id) / DOCUMENT_NAMES[name], data)

    def read_document(self, project_id: str, name: str) -> Optional[Dict]:
        if name not in DOCUMENT_NAMES:
            raise ValueError("invalid document name")
        self.get(project_id)
        path = self._project_dir(project_id) / DOCUMENT_NAMES[name]
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
