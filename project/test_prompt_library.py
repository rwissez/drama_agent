# -*- coding: utf-8 -*-
import hashlib
import json
import re
from pathlib import Path

from prompt_library_export import export_prompt_library, validate_prompt_library


ROOT = Path(__file__).parent / "prompt_library"


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_manifest_is_complete_safe_and_export_preserves_unmanaged_files(tmp_path):
    assert validate_prompt_library(ROOT) == []
    destination = tmp_path / "提示词"
    destination.mkdir()
    unmanaged = destination / "我的补充.txt"
    unmanaged.write_text("保留", encoding="utf-8")
    export_prompt_library(ROOT, destination)
    assert unmanaged.read_text(encoding="utf-8") == "保留"
    manifest = _json(ROOT / "manifest.json")
    for item in manifest["files"]:
        source = ROOT / item["source"]
        target = destination / item["destination"]
        assert target.is_file()
        assert hashlib.sha256(source.read_bytes()).digest() == hashlib.sha256(target.read_bytes()).digest()
    assert (destination / "manifest.json").is_file()


def test_all_json_and_schema_contracts_are_parseable():
    json_files = list(ROOT.rglob("*.json"))
    assert json_files
    for path in json_files:
        _json(path)
    for path in (ROOT / "schemas").glob("*.schema.json"):
        schema = _json(path)
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        assert schema["required"]


def test_stage_prompts_have_operational_sections_and_only_known_variables():
    required = ("用途", "输入", "执行步骤", "System Prompt", "User Prompt 模板", "输出结构", "字段说明", "自检", "正确示例", "错误示例")
    allowed = {
        "SCRIPT_NODES_JSON", "STORY_BIBLE_JSON", "ELABORATION_PLAN_JSON",
        "SCENE_PLAN_JSON", "STORYBOARD_REVIEW_JSON", "SHOT_SPEC_JSON",
        "ASSET_PLAN_JSON", "DIRECTED_REVISION_JSON", "TARGET_SHOT_ID",
        "USER_EDIT_REQUEST", "PLATFORM_NAME", "REFERENCE_BINDINGS_JSON",
        "GLOBAL_RULES", "OUTPUT_SCHEMA_JSON", "PROJECT_STYLE_JSON",
    }
    files = sorted((ROOT / "stages").glob("*.md"))
    assert len(files) == 13
    for path in files:
        text = path.read_text(encoding="utf-8")
        for heading in required:
            assert f"## {heading}" in text, f"{path.name} 缺少 {heading}"
        variables = set(re.findall(r"\{\{([A-Z0-9_]+)\}\}", text))
        assert variables <= allowed, f"{path.name} 出现未知变量：{variables - allowed}"


def test_rules_platforms_and_examples_express_the_confirmed_boundaries():
    rules = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "global_rules").glob("*.md"))
    for phrase in ("不得新增", "source_node_ids", "动作", "微表情", "停顿", "环境反应", "回忆", "过渡"):
        assert phrase in rules
    for path in (ROOT / "platforms").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert "references.json" in text
        assert "@图N" in text
        assert "人工" in text or "手动" in text
    for path in (ROOT / "examples").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert "## 输入" in text and "## 正确示例" in text and "## 错误示例" in text and "## 审查要点" in text
        for block in re.findall(r"```json\s*(.*?)```", text, re.S):
            json.loads(block)


def test_complete_example_has_traceable_shots_assets_and_platform_prompts():
    root = ROOT / "complete_example"
    story = _json(root / "01_story_bible.json")
    elaboration = _json(root / "02_elaboration.json")
    scene = _json(root / "03_scene_plan.json")
    shots = _json(root / "05_shot_specs.json")
    assets = _json(root / "06_asset_plan.json")
    compiled = _json(root / "07_compiled_prompts.json")
    node_ids = {f"node-{index:03d}" for index in range(1, 5)}
    story_sources = {
        node
        for section in ("characters", "relationships", "locations", "props", "immutable_facts")
        for item in story[section]
        for node in item["source_node_ids"]
    }
    assert story_sources == node_ids
    elaboration_sources = {node for item in elaboration["items"] for node in item["source_node_ids"]}
    assert elaboration_sources and elaboration_sources <= node_ids
    shot_items = shots["shots"]
    shot_ids = [shot["id"] for shot in shot_items]
    assert len(shot_ids) == 8 and len(set(shot_ids)) == 8
    assert {node for shot in shot_items for node in shot["source_node_ids"]} == node_ids
    assert [shot["id"] for shot in scene["shots"]] == shot_ids
    assert {item["shot_id"] for item in compiled["prompts"]} == set(shot_ids)
    assert {ref["shot_id"] for ref in assets["frame_requirements"]} == set(shot_ids)
    for shot in shot_items:
        assert shot["duration_seconds"] > 0
        assert shot["timeline"][0]["start"] == 0
        assert shot["timeline"][-1]["end"] == shot["duration_seconds"]
