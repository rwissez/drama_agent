# -*- coding: utf-8 -*-
"""项目级素材库、镜头引用和离线缺图提示词。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any, BinaryIO, Dict, Iterable, List, Mapping, Optional
import uuid

from domain.models import StoryBible


MAX_ASSET_BYTES = 10 * 1024 * 1024
INDEX_FILENAME = "index.json"
FIXED_NEGATIVE_PROMPT = "text, watermark, logo, deformed anatomy, extra limbs, blurry"


@dataclass
class AssetRecord:
    id: str
    entity_type: str
    entity_id: str
    role: str
    view: str
    original_filename: str
    stored_filename: str
    content_type: str
    size_bytes: int
    sha256: str
    created_at: str = ""
    status: str = "candidate"
    generation_job_id: str = ""
    parent_asset_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetRecord":
        return cls(
            id=str(data.get("id") or ""),
            entity_type=str(data.get("entity_type") or ""),
            entity_id=str(data.get("entity_id") or ""),
            role=str(data.get("role") or ""),
            view=str(data.get("view") or ""),
            original_filename=str(data.get("original_filename") or ""),
            stored_filename=str(data.get("stored_filename") or ""),
            content_type=str(data.get("content_type") or ""),
            size_bytes=int(data.get("size_bytes") or 0),
            sha256=str(data.get("sha256") or ""),
            created_at=str(data.get("created_at") or ""),
            status=str(data.get("status") or "candidate"),
            generation_job_id=str(data.get("generation_job_id") or ""),
            parent_asset_id=str(data.get("parent_asset_id") or ""),
        )


@dataclass
class ShotAssetBinding:
    """The asset IDs chosen for a shot; every value intentionally permits multiple images."""

    shot_id: str
    character_asset_ids: Dict[str, List[str]] = field(default_factory=dict)
    location_asset_ids: List[str] = field(default_factory=list)
    prop_asset_ids: Dict[str, List[str]] = field(default_factory=dict)
    first_frame_asset_ids: List[str] = field(default_factory=list)
    last_frame_asset_ids: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.character_asset_ids = _id_mapping(self.character_asset_ids)
        self.location_asset_ids = _id_list(self.location_asset_ids)
        self.prop_asset_ids = _id_mapping(self.prop_asset_ids)
        self.first_frame_asset_ids = _id_list(self.first_frame_asset_ids)
        self.last_frame_asset_ids = _id_list(self.last_frame_asset_ids)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ShotAssetBinding":
        return cls(
            shot_id=str(data.get("shot_id") or ""),
            character_asset_ids=data.get("character_asset_ids") or {},
            location_asset_ids=data.get("location_asset_ids") or [],
            prop_asset_ids=data.get("prop_asset_ids") or {},
            first_frame_asset_ids=data.get("first_frame_asset_ids") or [],
            last_frame_asset_ids=data.get("last_frame_asset_ids") or [],
        )

    def remove_asset(self, asset_id: str) -> bool:
        """Remove an ID from every binding slot and report whether anything changed."""
        changed = False
        for mapping in (self.character_asset_ids, self.prop_asset_ids):
            for entity_id, values in list(mapping.items()):
                retained = [item for item in values if item != asset_id]
                if len(retained) != len(values):
                    mapping[entity_id] = retained
                    changed = True
        for field_name in ("location_asset_ids", "first_frame_asset_ids", "last_frame_asset_ids"):
            values = getattr(self, field_name)
            retained = [item for item in values if item != asset_id]
            if len(retained) != len(values):
                setattr(self, field_name, retained)
                changed = True
        return changed


@dataclass
class MissingAssetRequirement:
    entity_type: str
    entity_id: str
    role: str
    view: str
    prompt: str
    negative_prompt: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MissingAssetRequirement":
        return cls(
            entity_type=str(data.get("entity_type") or ""),
            entity_id=str(data.get("entity_id") or ""),
            role=str(data.get("role") or ""),
            view=str(data.get("view") or ""),
            prompt=str(data.get("prompt") or ""),
            negative_prompt=str(data.get("negative_prompt") or ""),
        )


def _id_list(value: Any) -> List[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    result: List[str] = []
    for item in value:
        clean = str(item or "").strip()
        if clean and clean not in result:
            result.append(clean)
    return result


def _id_mapping(value: Any) -> Dict[str, List[str]]:
    if not isinstance(value, Mapping):
        return {}
    result: Dict[str, List[str]] = {}
    for key, item in value.items():
        clean_key = str(key or "").strip()
        if clean_key:
            result[clean_key] = _id_list(item)
    return result


def _assets_dir(project_dir: str | Path) -> Path:
    directory = Path(project_dir)
    return directory / "assets"


def _asset_files_dir(project_dir: str | Path) -> Path:
    return _assets_dir(project_dir) / "files"


def _index_path(project_dir: str | Path) -> Path:
    return _assets_dir(project_dir) / INDEX_FILENAME


def _atomic_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_path = tempfile.mkstemp(prefix=".index-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)


def load_asset_index(project_dir: str | Path) -> List[AssetRecord]:
    """Read the project-local index. A project with no assets has an empty index."""
    path = _index_path(project_dir)
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("assets") if isinstance(data, Mapping) else data
    if not isinstance(rows, list):
        raise ValueError("invalid asset index")
    return [AssetRecord.from_dict(row) for row in rows if isinstance(row, Mapping)]


def save_asset_index(project_dir: str | Path, assets: Iterable[AssetRecord]) -> List[AssetRecord]:
    """Persist records atomically and return the normalized ordered list."""
    records = list(assets)
    _atomic_json(_index_path(project_dir), {
        "schema_version": "1.0",
        "assets": [item.to_dict() for item in records],
    })
    return records


def _image_type(header: bytes) -> Optional[tuple[str, str]]:
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp", ".webp"
    return None


def save_asset(
    project_dir: str | Path,
    file_stream: BinaryIO,
    filename: str,
    entity_type: str,
    entity_id: str,
    role: str,
    view: str,
    *,
    status: str = "candidate",
    generation_job_id: str = "",
    parent_asset_id: str = "",
) -> AssetRecord:
    """Validate and save one supported image under a generated internal filename."""
    if not hasattr(file_stream, "read"):
        raise TypeError("file_stream must provide read()")
    clean_entity_type = str(entity_type or "").strip()
    clean_entity_id = str(entity_id or "").strip()
    clean_role = str(role or "").strip()
    if not (clean_entity_type and clean_entity_id and clean_role):
        raise ValueError("entity_type, entity_id and role are required")

    files_dir = _asset_files_dir(project_dir)
    files_dir.mkdir(parents=True, exist_ok=True)
    handle, temporary_path = tempfile.mkstemp(prefix=".upload-", suffix=".tmp", dir=str(files_dir))
    digest = hashlib.sha256()
    size = 0
    header = b""
    try:
        with os.fdopen(handle, "wb") as target:
            while True:
                chunk = file_stream.read(64 * 1024)
                if not chunk:
                    break
                if not isinstance(chunk, bytes):
                    raise TypeError("file stream must return bytes")
                if len(header) < 12:
                    header += chunk[:12 - len(header)]
                size += len(chunk)
                if size > MAX_ASSET_BYTES:
                    raise ValueError("image exceeds 10 MB limit")
                digest.update(chunk)
                target.write(chunk)
            target.flush()
            os.fsync(target.fileno())
        image_type = _image_type(header)
        if image_type is None:
            raise ValueError("uploaded file is not a supported image")
        content_type, extension = image_type
        asset_id = "asset-" + uuid.uuid4().hex
        stored_filename = asset_id + extension
        destination = files_dir / stored_filename
        os.replace(temporary_path, destination)
        record = AssetRecord(
            id=asset_id,
            entity_type=clean_entity_type,
            entity_id=clean_entity_id,
            role=clean_role,
            view=str(view or "").strip(),
            original_filename=Path(str(filename or "")).name,
            stored_filename=stored_filename,
            content_type=content_type,
            size_bytes=size,
            sha256=digest.hexdigest(),
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            status=str(status or "candidate"),
            generation_job_id=str(generation_job_id or ""),
            parent_asset_id=str(parent_asset_id or ""),
        )
        assets = load_asset_index(project_dir)
        assets.append(record)
        save_asset_index(project_dir, assets)
        return record
    except Exception:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)
        raise


def _clean_binding(binding: Any, asset_id: str) -> None:
    if isinstance(binding, ShotAssetBinding):
        binding.remove_asset(asset_id)
    elif isinstance(binding, dict):
        normalized = ShotAssetBinding.from_dict(binding)
        normalized.remove_asset(asset_id)
        binding.clear()
        binding.update(normalized.to_dict())


def _binding_values(bindings: Any) -> Iterable[Any]:
    if isinstance(bindings, Mapping):
        return bindings.values()
    if isinstance(bindings, (list, tuple, set)):
        return bindings
    return ()


def delete_asset(project_dir: str | Path, asset_id: str, bindings: Any = None) -> AssetRecord:
    """Delete an indexed file and remove stale references from every supplied shot binding."""
    records = load_asset_index(project_dir)
    record = next((item for item in records if item.id == asset_id), None)
    if record is None:
        raise KeyError(asset_id)
    retained = [item for item in records if item.id != asset_id]
    save_asset_index(project_dir, retained)
    stored_name = Path(record.stored_filename).name
    if stored_name != record.stored_filename or not stored_name.startswith("asset-"):
        raise ValueError("unsafe stored filename")
    path = _asset_files_dir(project_dir) / stored_name
    if path.is_file():
        path.unlink()
    for binding in _binding_values(bindings):
        _clean_binding(binding, asset_id)
    return record


def set_asset_status(project_dir: str | Path, asset_id: str, status: str) -> AssetRecord:
    """Mark one version without deleting sibling candidates or generation history."""
    if status not in {"candidate", "adopted", "rejected", "needs_review"}:
        raise ValueError("invalid asset status")
    records = load_asset_index(project_dir)
    record = next((item for item in records if item.id == asset_id), None)
    if record is None:
        raise KeyError(asset_id)
    record.status = status
    save_asset_index(project_dir, records)
    return record


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _selected_art_direction(bible: StoryBible):
    selected_id = bible.selected_art_direction_id
    return next((item for item in bible.art_direction_options if item.id == selected_id), None)


def _negative_prompt(bible: StoryBible) -> str:
    art = _selected_art_direction(bible)
    terms = [art.negative_prompt.strip() if art and art.negative_prompt else "", FIXED_NEGATIVE_PROMPT]
    return ", ".join(term for term in terms if term)


def _style_prompt(bible: StoryBible) -> str:
    art = _selected_art_direction(bible)
    return art.positive_prompt.strip() if art and art.positive_prompt else "cinematic visual reference, coherent design"


def _entity_by_id(items: Iterable[Any], entity_id: str):
    return next((item for item in items if getattr(item, "id", "") == entity_id), None)


def _dedupe(values: Any) -> List[str]:
    return _id_list(values)


def _shot_subject_summary(bible: StoryBible, shot: Any) -> str:
    parts: List[str] = []
    for character_id in _dedupe(_field(shot, "visible_character_ids", [])):
        item = _entity_by_id(bible.characters, character_id)
        if item:
            parts.append(item.name)
    location_id = str(_field(shot, "location_id", "") or "")
    location = _entity_by_id(bible.locations, location_id)
    if location:
        parts.append(location.name)
    for prop_id in _dedupe(_field(shot, "prop_ids", [])):
        item = _entity_by_id(bible.props, prop_id)
        if item:
            parts.append(item.name)
    action = str(_field(shot, "primary_action", "") or "").strip()
    if action:
        parts.append(action)
    return "，".join(parts) or "the established shot subject"


def compile_missing_asset_prompts(bible: StoryBible | Mapping[str, Any], shot: Any, binding: ShotAssetBinding | Mapping[str, Any]) -> List[MissingAssetRequirement]:
    """Return stable prompts for the still-unbound references required by one shot."""
    if not isinstance(bible, StoryBible):
        bible = StoryBible.from_dict(dict(bible or {}))
    if not isinstance(binding, ShotAssetBinding):
        binding = ShotAssetBinding.from_dict(binding or {})
    shot_id = str(_field(shot, "id", binding.shot_id) or binding.shot_id)
    style = _style_prompt(bible)
    negative = _negative_prompt(bible)
    missing: List[MissingAssetRequirement] = []

    for character_id in _dedupe(_field(shot, "visible_character_ids", [])):
        if binding.character_asset_ids.get(character_id):
            continue
        character = _entity_by_id(bible.characters, character_id)
        if character is None:
            continue
        appearance = character.appearance.summary.strip()
        costume = character.base_costume.strip()
        detail = "，".join(part for part in (appearance, costume) if part)
        prompt = f"character reference, {character.name}, {detail}, front view, stable identity, {style}".strip(", ")
        missing.append(MissingAssetRequirement("character", character_id, "reference", "front", prompt, negative))

    location_id = str(_field(shot, "location_id", "") or "").strip()
    if location_id and not binding.location_asset_ids:
        location = _entity_by_id(bible.locations, location_id)
        if location is not None:
            prompt = f"location reference, {location.name}, {location.stable_visual_description}, wide establishing view, {style}".strip(", ")
            missing.append(MissingAssetRequirement("location", location_id, "reference", "wide", prompt, negative))

    for prop_id in _dedupe(_field(shot, "prop_ids", [])):
        if binding.prop_asset_ids.get(prop_id):
            continue
        prop = _entity_by_id(bible.props, prop_id)
        if prop is None:
            continue
        prompt = f"prop reference, {prop.name}, {prop.stable_visual_description}, product detail view, {style}".strip(", ")
        missing.append(MissingAssetRequirement("prop", prop_id, "reference", "detail", prompt, negative))

    subject = _shot_subject_summary(bible, shot)
    shot_size = str(_field(shot, "shot_size", "") or "").strip()
    angle = str(_field(shot, "camera_angle", "") or "").strip()
    if not binding.first_frame_asset_ids:
        prompt = f"first frame for shot {shot_id}, {subject}, {shot_size}, {angle}, continuity anchor, {style}".strip(", ")
        missing.append(MissingAssetRequirement("frame", shot_id, "first_frame", "start", prompt, negative))
    if not binding.last_frame_asset_ids:
        prompt = f"last frame for shot {shot_id}, {subject}, {shot_size}, {angle}, continuity anchor, {style}".strip(", ")
        missing.append(MissingAssetRequirement("frame", shot_id, "last_frame", "end", prompt, negative))
    return missing
