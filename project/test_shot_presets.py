# -*- coding: utf-8 -*-
from shot_presets import PRESET_CATALOG, apply_shot_preset


def _shot():
    return {
        "id": "shot-1", "source_node_ids": ["node-1"],
        "visible_character_ids": ["char-a"], "primary_subject_ids": ["char-a"],
        "shot_size": "中景", "camera_angle": "平视", "movement_candidate": "固定",
        "narrative_purpose": "人物等待", "primary_action": "阿青站着",
        "subject_focus": "阿青", "subject_priority": "人物为视觉中心",
        "dialogue": "我听见了。",
    }


def test_camera_and_visual_intent_presets_preserve_identity_and_sources():
    source = _shot()
    cases = [
        ("shot_size", "close_up", "shot_size", "特写"),
        ("angle", "over_shoulder", "camera_angle", "过肩"),
        ("movement", "slow_push", "movement_candidate", "缓慢推镜"),
        ("intent", "establishing", "narrative_purpose", "建立环境与人物空间关系"),
        ("intent", "reaction", "narrative_purpose", "捕捉人物反应与情绪变化"),
        ("intent", "negative_space", "narrative_purpose", "用留白强化人物处境"),
        ("intent", "insert", "narrative_purpose", "突出关键细节或道具"),
        ("intent", "flashback", "narrative_purpose", "呈现原文已确认的回溯信息"),
        ("intent", "transition", "narrative_purpose", "承接前后镜头的视觉转场"),
        ("performance", "restrained", "performance_hint", "克制表演"),
        ("background_color", "cool", "background_color", "冷灰蓝"),
    ]
    for category, value, key, expected in cases:
        changed = apply_shot_preset(source, category, value)
        assert changed[key] == expected
        assert changed["id"] == "shot-1"
        assert changed["source_node_ids"] == ["node-1"]
        assert changed["dialogue"] == "我听见了。"
        assert source.get(key) != expected or key in {"shot_size", "camera_angle", "movement_candidate"}
    assert set(PRESET_CATALOG) >= {"shot_size", "angle", "movement", "intent", "performance", "background_color"}


def test_unknown_preset_is_rejected():
    try:
        apply_shot_preset(_shot(), "movement", "teleport")
    except ValueError as exc:
        assert "preset" in str(exc).lower()
    else:
        raise AssertionError("未知快捷项必须拒绝")


if __name__ == "__main__":
    test_camera_and_visual_intent_presets_preserve_identity_and_sources()
    test_unknown_preset_is_rejected()
    print("镜头快捷项测试通过")
