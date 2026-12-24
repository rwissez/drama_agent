# -*- coding: utf-8 -*-
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from jimeng_package import PackageManifest, build_jimeng_package


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"test-image"


def _package_input(tmp_path: Path):
    project_dir = tmp_path / "project"
    asset_dir = project_dir / "assets" / "files"
    asset_dir.mkdir(parents=True)
    (asset_dir / "asset-character.png").write_bytes(PNG_BYTES)

    project = {
        "id": "project-greenhouse",
        "title": "温室来电",
        "project_dir": str(project_dir),
    }
    scenes = [{
        "id": "scene-1",
        "order": 1,
        "title": "温室内",
        "status": "compiled",
        "enriched": {"shots": [{
            "id": "shot-1",
            "display_id": "S001-SH001",
            "order": 1,
            "duration": {"total_seconds": 4},
            "visible_character_ids": ["char-lin"],
            "location_id": "loc-greenhouse",
            "prop_ids": ["prop-phone"],
            "camera": {"shot_size": "近景", "angle": "平视"},
            "start_state": {"description": "林岚背对玻璃门停住"},
            "end_state": {"description": "手机屏幕在手中亮起"},
        }]},
        "compiled": [{
            "shot_id": "shot-1",
            "display_id": "S001-SH001",
            "providers": {"jimeng": {
                "text": "电影化连续镜头，林岚停下脚步，缓慢看向手机。",
                "negative_prompt": "字幕，水印，人物身份漂移",
                "duration_seconds": 4,
            }},
            "keyframe_prompt": "林岚停住，手机屏幕亮起，近景，冷绿色背景。",
            "keyframe_negative_prompt": "畸形手指，水印",
        }],
    }]
    bible = {
        "characters": [{"id": "char-lin", "name": "林岚"}],
        "locations": [{
            "id": "loc-greenhouse",
            "name": "夜间温室",
            "stable_visual_description": "潮湿玻璃与冷绿色植物影子",
        }],
        "props": [{
            "id": "prop-phone",
            "name": "旧手机",
            "stable_visual_description": "磨损黑色外壳，屏幕有裂纹",
        }],
        "art_direction_options": [{
            "id": "art-1",
            "positive_prompt": "写实电影感，低饱和冷绿色",
            "negative_prompt": "卡通，过曝",
        }],
        "selected_art_direction_id": "art-1",
    }
    assets = [{
        "id": "asset-character",
        "entity_type": "character",
        "entity_id": "char-lin",
        "role": "identity",
        "view": "front",
        "original_filename": "林岚正面.png",
        "stored_filename": "asset-character.png",
        "content_type": "image/png",
        "size_bytes": len(PNG_BYTES),
        "sha256": "fixture-sha256",
    }]
    bindings = [{
        "shot_id": "shot-1",
        "character_asset_ids": {"char-lin": ["asset-character"]},
        "location_asset_ids": [],
        "prop_asset_ids": {},
        "first_frame_asset_ids": [],
        "last_frame_asset_ids": [],
    }]
    return project, scenes, bible, assets, bindings


def test_builds_manual_import_zip_with_manifest_csv_prompts_and_references(tmp_path: Path):
    project, scenes, bible, assets, bindings = _package_input(tmp_path)
    output = tmp_path / "deliveries" / "jimeng.zip"

    result = build_jimeng_package(project, scenes, bible, assets, bindings, output)

    assert isinstance(result, PackageManifest)
    assert result.shot_count == 1
    assert result.asset_count == 1
    assert result.missing_asset_count == 4
    assert result.output_path == output
    assert output.is_file()

    with ZipFile(output) as package:
        names = package.namelist()
        assert names == sorted(names)
        assert {
            "manifest.json",
            "shots.csv",
            "README_即梦手动导入.md",
            "missing_assets.md",
            "references/asset-character.png",
            "shots/001-shot-1/prompt.txt",
            "shots/001-shot-1/first_frame_prompt.txt",
            "shots/001-shot-1/last_frame_prompt.txt",
            "shots/001-shot-1/references.json",
        }.issubset(names)

        manifest = json.loads(package.read("manifest.json"))
        assert manifest["package_type"] == "jimeng_manual_import"
        assert manifest["target_platform"] == "jimeng"
        assert manifest["project"]["title"] == "温室来电"
        assert manifest["shots"][0]["prompt_path"] == "shots/001-shot-1/prompt.txt"
        assert manifest["shots"][0]["reference_paths"] == ["references/asset-character.png"]

        csv_bytes = package.read("shots.csv")
        assert csv_bytes.startswith(b"\xef\xbb\xbf")
        rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
        assert rows[0]["shot_id"] == "shot-1"
        assert rows[0]["duration_seconds"] == "4"
        assert rows[0]["readiness"] == "missing_with_prompt"

        prompt = package.read("shots/001-shot-1/prompt.txt").decode("utf-8")
        assert "林岚停下脚步" in prompt
        assert "字幕，水印，人物身份漂移" in prompt
        assert package.read("references/asset-character.png") == PNG_BYTES

        references = json.loads(package.read("shots/001-shot-1/references.json"))
        assert references["assets"][0]["path"] == "references/asset-character.png"
        assert not Path(references["assets"][0]["path"]).is_absolute()
        assert ".." not in Path(references["assets"][0]["path"]).parts

        first_frame = package.read("shots/001-shot-1/first_frame_prompt.txt").decode("utf-8")
        last_frame = package.read("shots/001-shot-1/last_frame_prompt.txt").decode("utf-8")
        assert "林岚背对玻璃门停住" in first_frame
        assert "手机屏幕在手中亮起" in last_frame
        missing = package.read("missing_assets.md").decode("utf-8")
        assert "夜间温室" in missing
        assert "旧手机" in missing
        assert "首帧" in missing and "尾帧" in missing


def test_sorts_scenes_and_shots_stably_and_round_trips_manifest(tmp_path: Path):
    project, scenes, bible, assets, bindings = _package_input(tmp_path)
    later_scene = scenes[0]
    later_scene["order"] = 2
    earlier = json.loads(json.dumps(later_scene, ensure_ascii=False))
    earlier["id"] = "scene-0"
    earlier["order"] = 1
    earlier["enriched"]["shots"][0]["id"] = "shot-0"
    earlier["enriched"]["shots"][0]["display_id"] = "S001-SH001"
    earlier["compiled"][0]["shot_id"] = "shot-0"
    earlier["compiled"][0]["display_id"] = "S001-SH001"
    scenes = [later_scene, earlier]
    bindings.append({"shot_id": "shot-0"})

    output = tmp_path / "stable.zip"
    result = build_jimeng_package(project, scenes, bible, assets, bindings, output)

    assert [shot["shot_id"] for shot in result.shots] == ["shot-0", "shot-1"]
    assert PackageManifest.from_dict(result.to_dict()).to_dict() == result.to_dict()
    with ZipFile(output) as package:
        assert "shots/001-shot-0/prompt.txt" in package.namelist()
        assert "shots/002-shot-1/prompt.txt" in package.namelist()


@pytest.mark.parametrize("stored_filename", ["../escape.png", "subdir/asset.png", "..\\escape.png", "/absolute.png"])
def test_rejects_unsafe_registered_asset_paths_and_removes_temporary_zip(tmp_path: Path, stored_filename: str):
    project, scenes, bible, assets, bindings = _package_input(tmp_path)
    assets[0]["stored_filename"] = stored_filename
    output = tmp_path / "deliveries" / "jimeng.zip"

    with pytest.raises(ValueError, match="unsafe asset path"):
        build_jimeng_package(project, scenes, bible, assets, bindings, output)

    assert not output.exists()
    assert not list(output.parent.glob(".jimeng-*.tmp"))


def test_failure_does_not_replace_an_existing_package(tmp_path: Path):
    project, scenes, bible, assets, bindings = _package_input(tmp_path)
    output = tmp_path / "jimeng.zip"
    output.write_bytes(b"previous-valid-package")
    assets[0]["stored_filename"] = "../escape.png"

    with pytest.raises(ValueError):
        build_jimeng_package(project, scenes, bible, assets, bindings, output)

    assert output.read_bytes() == b"previous-valid-package"

