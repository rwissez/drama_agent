# -*- coding: utf-8 -*-
"""Validate and safely export the standalone DeepSeek prompt library."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path, PurePosixPath


def _safe_relative(value: str) -> bool:
    path = PurePosixPath(value.replace("\\", "/"))
    return bool(value) and not path.is_absolute() and ".." not in path.parts


def validate_prompt_library(source: Path) -> list[str]:
    source = source.resolve()
    errors: list[str] = []
    manifest_path = source / "manifest.json"
    if not manifest_path.is_file():
        return ["缺少 manifest.json"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"manifest.json 无法读取：{exc}"]

    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return ["manifest.files 必须是非空数组"]
    sources: set[str] = set()
    destinations: set[str] = set()
    for index, item in enumerate(files):
        if not isinstance(item, dict):
            errors.append(f"files[{index}] 不是对象")
            continue
        src = item.get("source")
        dst = item.get("destination")
        if not isinstance(src, str) or not _safe_relative(src):
            errors.append(f"files[{index}].source 不是安全相对路径")
            continue
        if not isinstance(dst, str) or not _safe_relative(dst):
            errors.append(f"files[{index}].destination 不是安全相对路径")
            continue
        if src in sources:
            errors.append(f"重复 source：{src}")
        if dst in destinations:
            errors.append(f"重复 destination：{dst}")
        sources.add(src)
        destinations.add(dst)
        if item.get("required") is True and not (source / src).is_file():
            errors.append(f"缺少必需文件：{src}")

    managed_roots = ("global_rules", "schemas", "stages", "vocabulary", "examples", "platforms", "complete_example")
    actual = {p.relative_to(source).as_posix() for root in managed_roots for p in (source / root).rglob("*") if p.is_file()}
    actual.add("README.md")
    missing_from_manifest = sorted(actual - sources)
    if missing_from_manifest:
        errors.append("清单漏列：" + "、".join(missing_from_manifest))
    return errors


def _atomic_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent)
    os.close(handle)
    temporary = Path(temporary_name)
    try:
        shutil.copyfile(source, temporary)
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()


def export_prompt_library(source: Path, destination: Path) -> Path:
    source = source.resolve()
    destination = destination.resolve()
    errors = validate_prompt_library(source)
    if errors:
        raise ValueError("提示词资料库校验失败：\n- " + "\n- ".join(errors))
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    destination.mkdir(parents=True, exist_ok=True)
    for item in manifest["files"]:
        _atomic_copy(source / item["source"], destination / item["destination"])
    _atomic_copy(source / "manifest.json", destination / "manifest.json")
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="导出 DeepSeek 剧本分镜提示词资料库")
    parser.add_argument("--source", type=Path, default=Path(__file__).parent / "prompt_library")
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    exported = export_prompt_library(args.source, args.destination)
    print(f"已导出到：{exported}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
