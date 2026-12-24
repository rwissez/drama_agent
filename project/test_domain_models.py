# -*- coding: utf-8 -*-
"""三层记忆领域模型的零 API 单元测试。"""
import copy
import dataclasses

from domain.models import (
    AppearanceProfile,
    ArtDirectionOption,
    CharacterProfile,
    SchemaMeta,
    ScriptClassification,
    StoryBible,
    TypeCandidate,
)
from domain.storyboard import format_display_id
from domain.shot_spec import ShotSpec


def test_display_id_and_subject_fields_round_trip():
    assert format_display_id(1, 3) == "S001-SH003"
    assert format_display_id(1, 2, "A") == "S001-SH002A"
    shot = ShotSpec.from_dict({
        "id": "shot-x", "scene_id": "scene-x", "beat_id": "beat-x", "order": 3,
        "display_id": "S001-SH003",
        "subjects": {
            "primary_subject_ids": ["char-a"],
            "secondary_subject_ids": ["char-b"],
            "subject_focus": "char-a 的右手",
            "subject_action": "抬起袖扣",
            "subject_performance": "克制地观察",
            "subject_priority": "char-a 始终为视觉中心",
        },
        "composition": {"screen_direction": "面向画面右侧"},
        "timeline": [{"start_seconds": 0, "end_seconds": 3, "description": "抬手"}],
        "duration": {"total_seconds": 3},
        "keyframe": {"source_state": "start", "description": "稳定定格"},
        "start_state": {"description": "稳定定格"},
    })
    payload = shot.to_dict()
    assert payload["display_id"] == "S001-SH003"
    assert shot.subjects.primary_subject_ids == ["char-a"]
    assert payload["timeline"][0]["end_seconds"] == 3


def test_timeline_validation_rejects_gaps_overlap_and_wrong_end():
    base = {
        "id": "shot-x", "scene_id": "scene-x", "beat_id": "beat-x", "order": 1,
        "display_id": "S001-SH001", "duration": {"total_seconds": 4},
        "start_state": {"description": "开始"},
        "keyframe": {"source_state": "start", "description": "开始"},
    }
    valid = ShotSpec.from_dict({**base, "timeline": [
        {"start_seconds": 0, "end_seconds": 2, "description": "动作一"},
        {"start_seconds": 2, "end_seconds": 4, "description": "动作二"},
    ]})
    assert valid.validate() == []
    invalid = ShotSpec.from_dict({**base, "timeline": [
        {"start_seconds": 0, "end_seconds": 3, "description": "动作一"},
        {"start_seconds": 2, "end_seconds": 5, "description": "动作二"},
    ]})
    errors = invalid.validate()
    assert any("overlap" in error for error in errors)
    assert any("total duration" in error for error in errors)
from domain.legacy_adapter import story_bible_from_legacy
from domain.art_direction import default_art_directions, select_art_direction


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"[OK] {label}")


def sample_bible():
    return StoryBible(
        meta=SchemaMeta(source_hash="abc123"),
        title="雨夜来客",
        logline="陌生访客迫使一家人面对旧案。",
        synopsis="暴雨夜，一位陌生访客敲开旧宅。",
        tone="压抑悬疑",
        themes=["秘密", "赎罪"],
        classification=ScriptClassification(
            primary_type="话剧电影化",
            genre=["悬疑"],
            format="AI短剧",
            evidence=["对白推动冲突"],
            confidence=0.86,
            alternate_types=[TypeCandidate(name="连续剧电影化", confidence=0.62)],
            director_strategy_id="stage_to_cinematic_v1",
        ),
        characters=[
            CharacterProfile(
                id="char-lin",
                name="林岚",
                identity="记者",
                age="32",
                gender="女",
                personality=["克制", "敏锐"],
                appearance=AppearanceProfile(
                    summary="短黑发，深色风衣，左眉有浅疤",
                    hair="短黑发",
                    distinctive_features=["左眉浅疤"],
                ),
                base_costume="深色风衣",
                history=["曾调查旧案"],
                core_desire="查明真相",
                dramatic_function="主角",
            )
        ],
        art_direction_options=[
            ArtDirectionOption(id=f"art-{i}", name=f"风格{i}", positive_prompt="light", negative_prompt="blur")
            for i in range(1, 5)
        ],
        selected_art_direction_id="art-1",
    )


def test_round_trip():
    bible = sample_bible()
    restored = StoryBible.from_dict(bible.to_dict())
    check(restored == bible, "StoryBible 可完整序列化往返")
    check(restored.meta.schema_version == "2.0", "Schema 版本固定为 2.0")


def test_default_lists_are_independent():
    first = StoryBible(title="甲")
    second = StoryBible(title="乙")
    first.themes.append("主题")
    check(second.themes == [], "可变默认列表互不共享")


def test_validation():
    bible = sample_bible()
    check(bible.validate() == [], "合法 StoryBible 通过校验")

    invalid = copy.deepcopy(bible)
    invalid.classification.confidence = 1.2
    invalid.characters.append(copy.deepcopy(invalid.characters[0]))
    invalid.selected_art_direction_id = "missing"
    invalid.art_direction_options = invalid.art_direction_options[:2]
    errors = invalid.validate()
    check(any("confidence" in item for item in errors), "拒绝越界置信度")
    check(any("duplicate" in item for item in errors), "拒绝重复实体 ID")
    check(any("3-4" in item for item in errors), "候选美术方向必须为 3-4 个")
    check(any("selected_art_direction_id" in item for item in errors), "拒绝未知美术方向选择")


def test_legacy_adapter():
    analysis = {
        "title": "雨夜来客",
        "genre": {"name": "悬疑", "basis": "陌生人揭开旧案", "style_advice": "冷色压抑"},
        "characters": [
            {
                "name": "林岚",
                "appearance": "32岁女性，短黑发，深色风衣，左眉浅疤",
                "personality": "克制、敏锐",
                "role": "主角",
                "arc": "从逃避到面对",
                "relationship": "与周明是旧同事",
            },
            {
                "name": "周明",
                "appearance": "35岁男性，灰西装",
                "personality": "沉默",
                "role": "配角",
                "arc": "无",
                "relationship": "与林岚是旧同事",
            },
        ],
        "scenes": [
            {"scene_no": 1, "location": "旧宅客厅", "summary": "来客敲门", "props": ["旧照片"]},
            {"scene_no": 2, "location": "旧宅客厅", "summary": "真相揭露", "props": ["旧照片", "录音笔"]},
        ],
    }
    first = story_bible_from_legacy(analysis, "stage", "原始剧本文本")
    second = story_bible_from_legacy(analysis, "stage", "原始剧本文本")
    check(first.to_dict() == second.to_dict(), "旧分析转换结果与实体 ID 稳定")
    check(first.classification.primary_type == "话剧电影化", "舞台模式映射为话剧电影化")
    check(first.classification.genre == ["悬疑"], "保留旧类型")
    check(first.meta.source_hash, "记录剧本文本哈希")
    check(len(first.locations) == 1, "同名地点自动去重")
    check({item.name for item in first.props} == {"旧照片", "录音笔"}, "跨场次道具去重")
    check(len(first.relationships) >= 1, "旧人物关系进入关系记忆")
    check(first.characters[0].appearance.summary.startswith("32岁"), "保留人物外貌")

    minimal = story_bible_from_legacy({"title": "空"}, "film")
    check(minimal.title == "空" and minimal.characters == [], "缺失可选字段仍可转换")


def test_art_directions():
    classification = ScriptClassification(
        primary_type="话剧电影化",
        genre=["悬疑"],
        format="AI短剧",
        director_strategy_id="stage_to_cinematic_v1",
    )
    options = default_art_directions(classification, "stage")
    check(len(options) == 4, "默认提供四个美术方向")
    check(len({item.id for item in options}) == 4, "美术方向 ID 唯一")
    check(all(item.positive_prompt and item.negative_prompt for item in options), "美术方向包含正负约束")
    check(all(item.palette and item.lighting_style for item in options), "美术方向包含色板与灯光")
    serialized = repr([item.to_dict() if hasattr(item, "to_dict") else dataclasses.asdict(item) for item in options])
    check("林岚" not in serialized, "美术方向不混入具体人物")

    bible = sample_bible()
    selected = select_art_direction(bible, "art-2")
    check(selected.selected_art_direction_id == "art-2", "可以选择全局美术方向")
    try:
        select_art_direction(bible, "not-found")
    except ValueError:
        check(True, "拒绝选择不存在的美术方向")
    else:
        raise AssertionError("未知美术方向应抛出 ValueError")

    legacy = story_bible_from_legacy({"title": "测试", "genre": {"name": "悬疑"}}, "film")
    check(len(legacy.art_direction_options) == 4, "旧分析适配时自动附加候选美术方向")
    check(legacy.selected_art_direction_id is None, "美术方向等待用户选择")


def test_pipeline_compatibility():
    import pipeline

    legacy_analysis = {
        "title": "兼容测试",
        "genre": {"name": "剧情", "basis": "测试", "style_advice": "写实"},
        "characters": [],
        "scenes": [],
    }
    originals = {
        "analyze_script": pipeline.analyze_script,
        "make_storyboard": pipeline.make_storyboard,
        "make_prompts": pipeline.make_prompts,
        "build_video_prompts": pipeline.video_prompts.build_video_prompts,
        "build_props_list": pipeline.plan.build_props_list,
        "build_shooting_plan": pipeline.plan.build_shooting_plan,
        "run_checks": pipeline.quality_check.run_checks,
    }
    try:
        pipeline.analyze_script = lambda script, mode: copy.deepcopy(legacy_analysis)
        pipeline.make_storyboard = lambda script, context: "旧分镜"
        pipeline.make_prompts = lambda storyboard, context: "旧提示词"
        pipeline.video_prompts.build_video_prompts = lambda *args: [("镜头1", "视频提示")]
        pipeline.plan.build_props_list = lambda analysis: []
        pipeline.plan.build_shooting_plan = lambda analysis: []
        pipeline.quality_check.run_checks = lambda result, mode: []

        result = pipeline.run_pipeline("原文", "film")
        legacy_keys = {"analysis", "analysis_error", "storyboard", "prompts", "video_items", "props_list", "shooting_plan", "quality"}
        check(legacy_keys.issubset(result), "Pipeline 保留全部旧字段")
        check(result["storyboard"] == "旧分镜" and result["prompts"] == "旧提示词", "旧流水线结果不变")
        check(result["schema_version"] == "2.0", "Pipeline 暴露 Schema 版本")
        check(result["story_bible"]["title"] == "兼容测试", "Pipeline 暴露三层记忆")
        check(result["story_bible_error"] == "", "正常适配不产生错误")
        check(result["preprocess_preview"]["coverage_ratio"] == 1.0, "Pipeline 暴露零 API 切片预览")
        check(result["preprocess_preview_error"] == "", "正常切片不产生错误")

        original_adapter = pipeline.story_bible_from_legacy
        pipeline.story_bible_from_legacy = lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("adapter failed"))
        degraded = pipeline.run_pipeline("原文", "film")
        check(degraded["storyboard"] == "旧分镜", "记忆适配失败不影响旧流水线")
        check(degraded["story_bible"] is None and "adapter failed" in degraded["story_bible_error"], "记忆适配失败可观测")
        pipeline.story_bible_from_legacy = original_adapter
    finally:
        for name, value in originals.items():
            if name in {"analyze_script", "make_storyboard", "make_prompts"}:
                setattr(pipeline, name, value)
        pipeline.video_prompts.build_video_prompts = originals["build_video_prompts"]
        pipeline.plan.build_props_list = originals["build_props_list"]
        pipeline.plan.build_shooting_plan = originals["build_shooting_plan"]
        pipeline.quality_check.run_checks = originals["run_checks"]


def main():
    test_round_trip()
    test_default_lists_are_independent()
    test_validation()
    test_legacy_adapter()
    test_art_directions()
    test_pipeline_compatibility()
    check(dataclasses.is_dataclass(StoryBible), "领域模型使用 dataclass")
    print("\nDomain model tests passed.")


if __name__ == "__main__":
    main()
