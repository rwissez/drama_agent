# -*- coding: utf-8 -*-
"""Compile reviewed storyboard data into a self-contained Jimeng manual-import ZIP."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone
import csv
import io
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


SCHEMA_VERSION = "1.0"
PACKAGE_TYPE = "jimeng_manual_import"
TARGET_PLATFORM = "jimeng"
SUPPORTED_ASSET_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
FIXED_IMAGE_NEGATIVE = "文字，字幕，水印，logo，人物变形，多余肢体，模糊，低清晰度"


@dataclass
class PackageManifest:
    schema_version: str = SCHEMA_VERSION
    package_type: str = PACKAGE_TYPE
    target_platform: str = TARGET_PLATFORM
    import_mode: str = "manual"
    project: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    scene_count: int = 0
    shot_count: int = 0
    asset_count: int = 0
    missing_asset_count: int = 0
    shots: List[Dict[str, Any]] = field(default_factory=list)
    output_path: Path = field(default_factory=Path, repr=False, compare=False)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.pop("output_path", None)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], output_path: str | Path | None = None) -> "PackageManifest":
        return cls(
            schema_version=str(data.get("schema_version") or SCHEMA_VERSION),
            package_type=str(data.get("package_type") or PACKAGE_TYPE),
            target_platform=str(data.get("target_platform") or TARGET_PLATFORM),
            import_mode=str(data.get("import_mode") or "manual"),
            project=dict(data.get("project") or {}),
            created_at=str(data.get("created_at") or ""),
            scene_count=int(data.get("scene_count") or 0),
            shot_count=int(data.get("shot_count") or 0),
            asset_count=int(data.get("asset_count") or 0),
            missing_asset_count=int(data.get("missing_asset_count") or 0),
            shots=[dict(item) for item in data.get("shots") or []],
            output_path=Path(output_path) if output_path is not None else Path(),
        )


def _mapping(value: Any) -> Dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return dict(value)
    if is_dataclass(value):
        return asdict(value)
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        result = to_dict()
        if isinstance(result, Mapping):
            return dict(result)
    try:
        return dict(vars(value))
    except (TypeError, AttributeError):
        return {}


def _rows(value: Any, container_key: str) -> List[Dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, Mapping):
        if container_key in value:
            value = value.get(container_key)
        else:
            value = list(value.values())
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        return []
    return [_mapping(item) for item in value]


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _order_key(value: Mapping[str, Any]) -> Tuple[float, str]:
    return (_number(value.get("order"), 10**9), str(value.get("id") or value.get("shot_id") or ""))


def _safe_component(value: Any, fallback: str) -> str:
    raw = str(value or "").strip().replace("\\", "-").replace("/", "-")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip(".-")
    return safe or fallback


def _duration(shot: Mapping[str, Any], prompt: Mapping[str, Any]) -> float:
    provider = _mapping(_mapping(prompt.get("providers")).get("jimeng"))
    candidate = provider.get("duration_seconds")
    if candidate in (None, ""):
        duration = shot.get("duration")
        candidate = _mapping(duration).get("total_seconds") if isinstance(duration, (Mapping, object)) else duration
    if candidate in (None, ""):
        candidate = shot.get("duration_seconds")
    return _number(candidate)


def _format_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def _compiled_prompt(compiled: Mapping[str, Any]) -> Tuple[str, str]:
    providers = _mapping(compiled.get("providers"))
    jimeng = _mapping(providers.get("jimeng"))
    text = str(
        jimeng.get("text")
        or compiled.get("jimeng_prompt")
        or compiled.get("standard_video_prompt")
        or compiled.get("full_t2v_prompt")
        or ""
    ).strip()
    negative = str(
        jimeng.get("negative_prompt")
        or compiled.get("negative_prompt")
        or compiled.get("keyframe_negative_prompt")
        or ""
    ).strip()
    if not text:
        raise ValueError("every shot requires a compiled Jimeng prompt")
    return text, negative


def _scene_shots(scene: Mapping[str, Any]) -> List[Dict[str, Any]]:
    enriched = _mapping(scene.get("enriched") or scene.get("enriched_scene") or scene.get("detailed"))
    value = enriched.get("shots") if enriched else scene.get("shots")
    return sorted(_rows(value, "shots"), key=_order_key)


def _scene_prompts(scene: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    value = scene.get("compiled") or scene.get("compiled_prompts") or scene.get("prompts") or []
    result: Dict[str, Dict[str, Any]] = {}
    for item in _rows(value, "compiled_prompts"):
        shot_id = str(item.get("shot_id") or item.get("id") or "").strip()
        if shot_id:
            result[shot_id] = item
    return result


def _binding_index(bindings: Any) -> Dict[str, Dict[str, Any]]:
    if isinstance(bindings, Mapping) and "bindings" not in bindings:
        result: Dict[str, Dict[str, Any]] = {}
        for key, value in bindings.items():
            row = _mapping(value)
            shot_id = str(row.get("shot_id") or key).strip()
            if shot_id:
                row["shot_id"] = shot_id
                result[shot_id] = row
        return result
    result = {}
    for row in _rows(bindings, "bindings"):
        shot_id = str(row.get("shot_id") or "").strip()
        if shot_id:
            result[shot_id] = row
    return result


def _asset_index(assets: Any) -> Dict[str, Dict[str, Any]]:
    result: Dict[str, Dict[str, Any]] = {}
    for row in _rows(assets, "assets"):
        asset_id = str(row.get("id") or row.get("asset_id") or "").strip()
        if not asset_id:
            continue
        if asset_id in result:
            raise ValueError(f"duplicate asset id: {asset_id}")
        result[asset_id] = row
    return result


def _id_list(value: Any) -> List[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, Sequence):
        return []
    result: List[str] = []
    for item in value:
        asset_id = str(item or "").strip()
        if asset_id and asset_id not in result:
            result.append(asset_id)
    return result


def _id_mapping(value: Any) -> Dict[str, List[str]]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): _id_list(ids) for key, ids in value.items() if str(key).strip()}


def _bound_slots(binding: Mapping[str, Any]) -> List[Tuple[str, str, str]]:
    slots: List[Tuple[str, str, str]] = []
    for entity_id, asset_ids in sorted(_id_mapping(binding.get("character_asset_ids")).items()):
        slots.extend(("character", entity_id, asset_id) for asset_id in asset_ids)
    slots.extend(("location", "", asset_id) for asset_id in _id_list(binding.get("location_asset_ids")))
    for entity_id, asset_ids in sorted(_id_mapping(binding.get("prop_asset_ids")).items()):
        slots.extend(("prop", entity_id, asset_id) for asset_id in asset_ids)
    slots.extend(("first_frame", "", asset_id) for asset_id in _id_list(binding.get("first_frame_asset_ids")))
    slots.extend(("last_frame", "", asset_id) for asset_id in _id_list(binding.get("last_frame_asset_ids")))
    return slots


def _validate_stored_filename(value: Any) -> str:
    name = str(value or "")
    normalized = name.replace("\\", "/")
    if (
        not name
        or normalized.startswith("/")
        or "/" in normalized
        or ":" in normalized
        or normalized in {".", ".."}
        or not normalized.startswith("asset-")
        or Path(normalized).suffix.lower() not in SUPPORTED_ASSET_EXTENSIONS
    ):
        raise ValueError(f"unsafe asset path: {name}")
    return normalized


def _project_directory(project: Mapping[str, Any]) -> Path | None:
    value = project.get("project_dir") or project.get("directory") or project.get("path")
    return Path(value).resolve() if value else None


def _asset_bytes(project_dir: Path | None, asset: Mapping[str, Any]) -> Tuple[str, bytes]:
    stored_filename = _validate_stored_filename(asset.get("stored_filename"))
    if project_dir is None:
        raise ValueError("project_dir is required when packaging registered assets")
    files_root = (project_dir / "assets" / "files").resolve()
    source = (files_root / stored_filename).resolve()
    try:
        source.relative_to(files_root)
    except ValueError as exc:
        raise ValueError(f"unsafe asset path: {stored_filename}") from exc
    if not source.is_file():
        raise FileNotFoundError(f"registered asset file is missing: {stored_filename}")
    return stored_filename, source.read_bytes()


def _entity_map(bible: Mapping[str, Any], plural: str) -> Dict[str, Dict[str, Any]]:
    return {
        str(item.get("id")): item
        for item in _rows(bible.get(plural), plural)
        if item.get("id")
    }


def _art_prompts(bible: Mapping[str, Any]) -> Tuple[str, str]:
    selected = str(bible.get("selected_art_direction_id") or "")
    options = _rows(bible.get("art_direction_options"), "art_direction_options")
    art = next((item for item in options if str(item.get("id")) == selected), options[0] if options else {})
    positive = str(art.get("positive_prompt") or "写实电影感，主体与服装保持一致").strip()
    negative = "，".join(filter(None, [str(art.get("negative_prompt") or "").strip(), FIXED_IMAGE_NEGATIVE]))
    return positive, negative


def _state_description(shot: Mapping[str, Any], key: str, fallback: str) -> str:
    value = shot.get(key)
    if isinstance(value, Mapping):
        return str(value.get("description") or fallback).strip()
    return str(value or fallback).strip()


def _camera_description(shot: Mapping[str, Any]) -> str:
    camera = _mapping(shot.get("camera"))
    parts = [
        str(camera.get("shot_size") or shot.get("shot_size") or "").strip(),
        str(camera.get("angle") or shot.get("camera_angle") or "").strip(),
    ]
    return "，".join(part for part in parts if part)


def _missing_requirements(
    shot: Mapping[str, Any],
    binding: Mapping[str, Any],
    valid_asset_ids: set[str],
    bible: Mapping[str, Any],
) -> List[Dict[str, Any]]:
    characters = _entity_map(bible, "characters")
    locations = _entity_map(bible, "locations")
    props = _entity_map(bible, "props")
    positive, negative = _art_prompts(bible)
    missing: List[Dict[str, Any]] = []
    character_bindings = _id_mapping(binding.get("character_asset_ids"))
    prop_bindings = _id_mapping(binding.get("prop_asset_ids"))

    for entity_id in _id_list(shot.get("visible_character_ids")):
        if any(item in valid_asset_ids for item in character_bindings.get(entity_id, [])):
            continue
        entity = characters.get(entity_id, {})
        name = str(entity.get("name") or entity_id)
        appearance = _mapping(entity.get("appearance"))
        details = "，".join(filter(None, [
            str(appearance.get("summary") or "").strip(),
            str(entity.get("base_costume") or "").strip(),
        ]))
        prompt = f"人物参考图，{name}，{details}，正面视角，稳定身份与服装，{positive}".replace("，，", "，")
        missing.append({"entity_type": "character", "entity_id": entity_id, "role": "reference", "view": "front", "label": name, "prompt": prompt, "negative_prompt": negative})

    location_id = str(shot.get("location_id") or "").strip()
    location_asset_ids = _id_list(binding.get("location_asset_ids"))
    if location_id and not any(item in valid_asset_ids for item in location_asset_ids):
        entity = locations.get(location_id, {})
        name = str(entity.get("name") or location_id)
        description = str(entity.get("stable_visual_description") or "").strip()
        prompt = f"场景参考图，{name}，{description}，广角建立镜头，无人物，{positive}".replace("，，", "，")
        missing.append({"entity_type": "location", "entity_id": location_id, "role": "reference", "view": "wide", "label": name, "prompt": prompt, "negative_prompt": negative})

    for entity_id in _id_list(shot.get("prop_ids")):
        if any(item in valid_asset_ids for item in prop_bindings.get(entity_id, [])):
            continue
        entity = props.get(entity_id, {})
        name = str(entity.get("name") or entity_id)
        description = str(entity.get("stable_visual_description") or "").strip()
        prompt = f"道具参考图，{name}，{description}，产品细节视角，纯净背景，{positive}".replace("，，", "，")
        missing.append({"entity_type": "prop", "entity_id": entity_id, "role": "reference", "view": "detail", "label": name, "prompt": prompt, "negative_prompt": negative})

    shot_id = str(shot.get("id") or shot.get("shot_id") or "")
    display_id = str(shot.get("display_id") or shot_id)
    camera = _camera_description(shot)
    if not any(item in valid_asset_ids for item in _id_list(binding.get("first_frame_asset_ids"))):
        description = _state_description(shot, "start_state", "承接上一镜的起始状态")
        prompt = f"即梦首帧参考图，镜头 {display_id}，{description}，{camera}，连续性锚点，{positive}".replace("，，", "，")
        missing.append({"entity_type": "frame", "entity_id": shot_id, "role": "first_frame", "view": "start", "label": "首帧", "prompt": prompt, "negative_prompt": negative})
    if not any(item in valid_asset_ids for item in _id_list(binding.get("last_frame_asset_ids"))):
        description = _state_description(shot, "end_state", "本镜动作完成后的结束状态")
        prompt = f"即梦尾帧参考图，镜头 {display_id}，{description}，{camera}，连续性锚点，{positive}".replace("，，", "，")
        missing.append({"entity_type": "frame", "entity_id": shot_id, "role": "last_frame", "view": "end", "label": "尾帧", "prompt": prompt, "negative_prompt": negative})
    return missing


def _prompt_text(text: str, negative: str, duration: float) -> str:
    parts = ["# 即梦视频生成 Prompt", "", text]
    if negative:
        parts.extend(["", "## 负面提示词", "", negative])
    if duration > 0:
        parts.extend(["", "## 建议时长", "", f"{_format_number(duration)} 秒"])
    return "\n".join(parts).rstrip() + "\n"


def _frame_prompt_text(item: Mapping[str, Any]) -> str:
    return (
        f"{item.get('prompt', '')}\n\n"
        f"负面提示词：{item.get('negative_prompt', '')}\n"
    )


def _references_json(shot_id: str, references: List[Dict[str, Any]]) -> bytes:
    return json.dumps({"shot_id": shot_id, "assets": references}, ensure_ascii=False, indent=2).encode("utf-8")


def _missing_markdown(items: List[Dict[str, Any]]) -> str:
    lines = ["# 缺失素材与生图提示词", "", "以下素材尚未上传。先按提示词生成图片，再在工作台绑定到对应镜头。", ""]
    if not items:
        lines.append("全部镜头所需素材已绑定。")
    for index, item in enumerate(items, 1):
        lines.extend([
            f"## {index}. {item['display_id']} · {item['label']}",
            "",
            f"- 镜头：`{item['shot_id']}`",
            f"- 类型：`{item['entity_type']}` / `{item['role']}` / `{item['view']}`",
            "",
            "**生图提示词**",
            "",
            str(item["prompt"]),
            "",
            "**负面提示词**",
            "",
            str(item["negative_prompt"]),
            "",
        ])
    return "\n".join(lines).rstrip() + "\n"


def _readme() -> str:
    return """# 即梦手动导入任务包

本任务包按镜头整理，可在即梦中逐镜创建视频任务。

1. 打开 `shots.csv`，按 `sequence` 从小到大处理。
2. 进入对应的 `shots/<序号>-<镜头ID>/`，复制 `prompt.txt` 中的视频提示词。
3. 查看 `references.json`，从包内 `references/` 选择并上传已经绑定的参考图。
4. 若存在 `first_frame_prompt.txt` 或 `last_frame_prompt.txt`，先用其中的提示词生成首帧或尾帧参考图。
5. `missing_assets.md` 汇总了尚未上传的角色、场景、道具和首尾帧图片提示词。
6. 生成后按镜头顺序下载视频片段，再进入剪辑软件拼接。

这是人工导入包，不会自动登录或提交即梦任务。
"""


def _csv_bytes(rows: List[Dict[str, Any]]) -> bytes:
    columns = [
        "sequence", "scene_id", "scene_order", "shot_id", "display_id", "shot_order",
        "duration_seconds", "readiness", "prompt_path", "references_path",
    ]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        csv_row = dict(row)
        csv_row["duration_seconds"] = _format_number(_number(row.get("duration_seconds")))
        writer.writerow(csv_row)
    return stream.getvalue().encode("utf-8-sig")


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _write_stable_zip(path: Path, entries: Mapping[str, bytes]) -> None:
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=9) as package:
        for name in sorted(entries):
            normalized = name.replace("\\", "/")
            if normalized.startswith("/") or ".." in normalized.split("/"):
                raise ValueError(f"unsafe archive path: {name}")
            info = ZipInfo(normalized, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.flag_bits |= 0x800
            package.writestr(info, entries[name])


def build_jimeng_package(
    project: Mapping[str, Any] | Any,
    scenes: Iterable[Mapping[str, Any] | Any],
    bible: Mapping[str, Any] | Any,
    assets: Iterable[Mapping[str, Any] | Any] | Mapping[str, Any],
    bindings: Iterable[Mapping[str, Any] | Any] | Mapping[str, Any],
    output_path: str | Path,
) -> PackageManifest:
    """Build an atomic, self-contained ZIP for manual per-shot import into Jimeng."""
    project_data = _mapping(project)
    bible_data = _mapping(bible)
    asset_by_id = _asset_index(assets)
    binding_by_shot = _binding_index(bindings)
    project_dir = _project_directory(project_data)
    scene_rows = sorted((_mapping(item) for item in scenes), key=_order_key)

    entries: Dict[str, bytes] = {}
    entries["README_即梦手动导入.md"] = _readme().encode("utf-8")
    copied_assets: set[str] = set()
    manifest_shots: List[Dict[str, Any]] = []
    csv_rows: List[Dict[str, Any]] = []
    all_missing: List[Dict[str, Any]] = []
    included_scene_ids: set[str] = set()
    sequence = 0

    for scene in scene_rows:
        scene_id = str(scene.get("id") or scene.get("scene_id") or "").strip()
        prompts = _scene_prompts(scene)
        for shot in _scene_shots(scene):
            shot_id = str(shot.get("id") or shot.get("shot_id") or "").strip()
            if not shot_id:
                raise ValueError("shot id is required")
            compiled = prompts.get(shot_id) or _mapping(shot.get("compiled") or shot.get("compiled_prompt"))
            prompt_text, negative_prompt = _compiled_prompt(compiled)
            sequence += 1
            included_scene_ids.add(scene_id)
            display_id = str(shot.get("display_id") or compiled.get("display_id") or shot_id)
            directory = f"shots/{sequence:03d}-{_safe_component(shot_id, f'shot-{sequence:03d}')}"
            prompt_path = f"{directory}/prompt.txt"
            references_path = f"{directory}/references.json"
            duration = _duration(shot, compiled)
            entries[prompt_path] = _prompt_text(prompt_text, negative_prompt, duration).encode("utf-8")

            binding = binding_by_shot.get(shot_id, {})
            reference_rows: List[Dict[str, Any]] = []
            valid_asset_ids: set[str] = set()
            for binding_role, entity_id, asset_id in _bound_slots(binding):
                asset = asset_by_id.get(asset_id)
                if asset is None:
                    continue
                stored_filename, content = _asset_bytes(project_dir, asset)
                archive_path = f"references/{stored_filename}"
                existing = entries.get(archive_path)
                if existing is not None and existing != content:
                    raise ValueError(f"conflicting registered asset filename: {stored_filename}")
                entries[archive_path] = content
                copied_assets.add(asset_id)
                valid_asset_ids.add(asset_id)
                reference_rows.append({
                    "asset_id": asset_id,
                    "binding_role": binding_role,
                    "entity_type": str(asset.get("entity_type") or ""),
                    "entity_id": entity_id or str(asset.get("entity_id") or ""),
                    "role": str(asset.get("role") or ""),
                    "view": str(asset.get("view") or ""),
                    "path": archive_path,
                })
            entries[references_path] = _references_json(shot_id, reference_rows)

            missing = _missing_requirements(shot, binding, valid_asset_ids, bible_data)
            for item in missing:
                item.update({"scene_id": scene_id, "shot_id": shot_id, "display_id": display_id})
            all_missing.extend(missing)
            entries[f"{directory}/missing_asset_prompts.json"] = _json_bytes(missing)
            first = next((item for item in missing if item["role"] == "first_frame"), None)
            last = next((item for item in missing if item["role"] == "last_frame"), None)
            if first:
                entries[f"{directory}/first_frame_prompt.txt"] = _frame_prompt_text(first).encode("utf-8")
            if last:
                entries[f"{directory}/last_frame_prompt.txt"] = _frame_prompt_text(last).encode("utf-8")

            readiness = "missing_with_prompt" if missing else "ready"
            shot_manifest = {
                "sequence": sequence,
                "scene_id": scene_id,
                "scene_order": int(_number(scene.get("order"))),
                "shot_id": shot_id,
                "display_id": display_id,
                "shot_order": int(_number(shot.get("order"))),
                "duration_seconds": duration,
                "readiness": readiness,
                "prompt_path": prompt_path,
                "references_path": references_path,
                "reference_paths": [item["path"] for item in reference_rows],
                "missing_asset_count": len(missing),
            }
            manifest_shots.append(shot_manifest)
            csv_rows.append(dict(shot_manifest))

    if not manifest_shots:
        raise ValueError("at least one compiled shot is required")

    entries["shots.csv"] = _csv_bytes(csv_rows)
    entries["missing_assets.md"] = _missing_markdown(all_missing).encode("utf-8")
    timestamp = str(project_data.get("updated_at") or project_data.get("created_at") or "").strip()
    if not timestamp:
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest = PackageManifest(
        project={
            "id": str(project_data.get("id") or project_data.get("project_id") or ""),
            "title": str(project_data.get("title") or project_data.get("name") or "未命名项目"),
        },
        created_at=timestamp,
        scene_count=len(included_scene_ids),
        shot_count=len(manifest_shots),
        asset_count=len(copied_assets),
        missing_asset_count=len(all_missing),
        shots=manifest_shots,
        output_path=Path(output_path),
    )
    entries["manifest.json"] = _json_bytes(manifest.to_dict())

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".jimeng-", suffix=".tmp", dir=str(destination.parent))
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        _write_stable_zip(temporary, entries)
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return manifest


__all__ = ["PackageManifest", "build_jimeng_package"]
