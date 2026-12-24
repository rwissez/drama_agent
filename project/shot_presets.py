# -*- coding: utf-8 -*-
"""Deterministic director shortcuts for one coarse storyboard shot."""
from copy import deepcopy


PRESET_CATALOG = {
    "shot_size": {
        "extreme_close_up": {"shot_size": "大特写"},
        "close_up": {"shot_size": "特写"},
        "medium_close_up": {"shot_size": "近景"},
        "medium": {"shot_size": "中景"},
        "full": {"shot_size": "全景"},
        "long": {"shot_size": "远景"},
    },
    "angle": {
        "eye_level": {"camera_angle": "平视"},
        "high": {"camera_angle": "俯视"},
        "low": {"camera_angle": "仰视"},
        "over_shoulder": {"camera_angle": "过肩"},
        "pov": {"camera_angle": "主观视角"},
    },
    "movement": {
        "static": {"movement_candidate": "固定"},
        "slow_push": {"movement_candidate": "缓慢推镜"},
        "pull_out": {"movement_candidate": "拉镜"},
        "pan_left": {"movement_candidate": "左摇"},
        "pan_right": {"movement_candidate": "右摇"},
        "follow": {"movement_candidate": "跟随"},
        "handheld": {"movement_candidate": "手持"},
    },
    "intent": {
        "establishing": {"narrative_purpose": "建立环境与人物空间关系", "shot_size": "全景"},
        "reaction": {"narrative_purpose": "捕捉人物反应与情绪变化"},
        "negative_space": {"narrative_purpose": "用留白强化人物处境", "composition_hint": "主体偏置，保留大面积环境留白"},
        "insert": {"narrative_purpose": "突出关键细节或道具", "shot_size": "特写"},
        "flashback": {"narrative_purpose": "呈现原文已确认的回溯信息", "visual_treatment": "回溯质感，仅使用已确认事实"},
        "transition": {"narrative_purpose": "承接前后镜头的视觉转场"},
    },
    "performance": {
        "restrained": {"performance_hint": "克制表演"},
        "hesitant": {"performance_hint": "犹豫，动作先于语言"},
        "tense": {"performance_hint": "紧张，呼吸和视线变化清晰"},
        "relieved": {"performance_hint": "释然，肌肉逐步放松"},
    },
    "background_color": {
        "cool": {"background_color": "冷灰蓝"},
        "warm": {"background_color": "暖琥珀"},
        "neutral": {"background_color": "中性低饱和"},
        "high_contrast": {"background_color": "高反差明暗"},
    },
}


PROTECTED_FIELDS = {"id", "display_id", "order", "scene_id", "beat_id", "source_node_ids", "visible_character_ids", "primary_subject_ids", "prop_ids", "location_id", "speaker_id", "dialogue"}


def apply_shot_preset(shot, category, value):
    """Apply one safe visual preset without changing source/entity identity fields."""
    try:
        changes = PRESET_CATALOG[str(category)][str(value)]
    except KeyError as exc:
        raise ValueError(f"unknown shot preset: {category}/{value}") from exc
    if PROTECTED_FIELDS.intersection(changes):
        raise ValueError("preset attempts to alter protected fields")
    result = deepcopy(shot or {})
    result.update(deepcopy(changes))
    return result
