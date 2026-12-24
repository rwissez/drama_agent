# -*- coding: utf-8 -*-
"""根据戏剧节拍生成可审核的粗分镜。"""
from __future__ import annotations

import hashlib
import json
from typing import Callable, Dict, List

from domain.models import StoryBible
from domain.script_structure import SceneUnitCandidate, SourceNode
from domain.storyboard import CoarseShot, DramaticBeat
from llm import chat_json
from plugins.analyze_scene_beats import ScenePlanningError
from storyboard_examples import COARSE_STORYBOARD_FEWSHOT

NAME = "make_coarse_storyboard"

SHOT_SIZE_MAP = {
    "ECU": "大特写", "EXTREME_CLOSE_UP": "大特写", "大特写": "大特写",
    "CU": "特写", "CLOSE_UP": "特写", "特写": "特写",
    "MCU": "近景", "MEDIUM_CLOSE_UP": "近景", "近景": "近景",
    "MS": "中景", "MEDIUM": "中景", "MEDIUM_SHOT": "中景", "中景": "中景",
    "FS": "全景", "FULL": "全景", "全景": "全景",
    "LS": "远景", "LONG": "远景", "远景": "远景",
    "ELS": "大远景", "EXTREME_LONG": "大远景", "大远景": "大远景",
}
ANGLE_MAP = {
    "EYE_LEVEL": "平视", "平视": "平视", "HIGH_ANGLE": "俯视", "俯视": "俯视",
    "LOW_ANGLE": "仰视", "仰视": "仰视", "BIRD_EYE": "鸟瞰", "鸟瞰": "鸟瞰",
    "OVER_SHOULDER": "过肩", "过肩": "过肩", "DUTCH": "荷兰角", "荷兰角": "荷兰角",
    "POV": "主观视角", "主观视角": "主观视角",
}
MOVEMENT_MAP = {
    "STATIC": "固定", "固定": "固定", "SLOW_PUSH_IN": "缓慢推镜", "缓慢推镜": "缓慢推镜",
    "PUSH_IN": "推镜", "推镜": "推镜", "PULL_OUT": "拉镜", "拉镜": "拉镜",
    "PAN_LEFT": "左摇", "左摇": "左摇", "PAN_RIGHT": "右摇", "右摇": "右摇",
    "FOLLOW": "跟随", "跟随": "跟随", "HANDHELD": "手持", "手持": "手持",
}


def _normalize(value, mapping: Dict[str, str], default: str) -> str:
    key = str(value or "").strip().upper().replace(" ", "_").replace("-", "_")
    return mapping.get(key, mapping.get(str(value or "").strip(), default))


def _shot_id(scene_id: str, order: int, node_ids: List[str]) -> str:
    raw = f"{scene_id}|{order}|{'|'.join(node_ids)}"
    return "shot-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def make_coarse_storyboard(
    scene: SceneUnitCandidate,
    nodes: List[SourceNode],
    beats: List[DramaticBeat],
    story_bible: StoryBible,
    chat_json_fn: Callable = chat_json,
    _coverage_retry: bool = False,
    elaboration_items: List[Dict] | None = None,
) -> List[CoarseShot]:
    valid_nodes = {item.id for item in nodes}
    valid_beats = {item.id for item in beats}
    valid_characters = {item.id for item in story_bible.characters}
    valid_props = {item.id for item in story_bible.props}
    valid_locations = {item.id for item in story_bible.locations}
    payload = {
        "scene": scene.__dict__,
        "subject_references": {
            "characters": [{"id": item.id, "name": item.name, "identity": item.identity, "appearance": item.appearance.summary, "costume": item.base_costume, "core_desire": item.core_desire} for item in story_bible.characters],
            "locations": [{"id": item.id, "name": item.name, "visual": item.stable_visual_description} for item in story_bible.locations],
            "props": [{"id": item.id, "name": item.name, "visual": item.stable_visual_description} for item in story_bible.props],
        },
        "beats": [item.__dict__ for item in beats],
        "source_nodes": [item.__dict__ for item in nodes],
        "approved_visual_elaboration": list(elaboration_items or []),
    }
    system_prompt = """你是电影分镜师，把已经确认的戏剧节拍转换为供用户审核的粗分镜表。
规则：按视觉节拍拆镜；一句原文含连续动作时拆成多镜，同一个 source_node_id 可以被多个镜头引用。每镜头只含一个主要动作和一个戏剧作用；动作、对白、听者反应不可粗暴合并；多人对白拆成正反打或反应镜头；每镜头至多一个 speaker_id；沉默必须保留秒数。
每个镜头时长为 3-10 秒：静态建立 3-4 秒、标准动作 5-6 秒、复杂动作或情绪镜头 7-10 秒。先保证动作与情绪变化被看见，再选择景别、角度和运镜。
每镜必须明确 primary_subject_ids、subject_focus、subject_priority。人物主体必须同时存在于 visible_character_ids；无人镜头的 primary_subject_ids 必须为空，并以道具或场景事件填写 subject_focus。主体在画面中必须保持清晰、可识别，不能被背景元素抢夺视觉优先级。
必须使用 subject_references 作为主体清单：人物外貌、基础服装、地点视觉、道具视觉是后续视频 Prompt 的稳定锚点。必须覆盖所有 source_node_ids。beat_id、source_node_ids、人物/道具/地点 ID 只能从输入复制，禁止输出名称代替 ID。
如果输入含 approved_visual_elaboration，它已经过人工锁定：把这些表现层细化拆成镜头，但不得把它改写成新剧情；每个细化镜头仍必须引用细化项中的真实 source_node_ids。
此阶段不写长篇生图或视频 Prompt。景别限：大特写/特写/近景/中景/全景/远景/大远景；角度限：平视/俯视/仰视/鸟瞰/过肩/荷兰角/主观视角。
输出合法 JSON：{"shots":[{"order":1,"beat_id":"beat-id","source_node_ids":["node-id"],"narrative_purpose":"作用","visible_character_ids":["char-id"],"primary_subject_ids":["char-id"],"subject_focus":"具体视觉焦点","subject_priority":"主体如何保持视觉中心","prop_ids":[],"location_id":"loc-id","primary_action":"一个主要动作","shot_size":"中景","camera_angle":"平视","movement_candidate":"固定","dialogue":null,"speaker_id":null,"silence_seconds":0,"estimated_duration":4}],"reasoning":"用 1–2 句话说明本场的拆镜逻辑（60字内）"}

格式示范（模仿此格式输出，字段名一字不差：无台词时 dialogue 写 null，无人镜头 primary_subject_ids 写空数组并以道具或场景事件填 subject_focus，禁止发明新字段）：
{"shots":[
{"order":1,"beat_id":"beat-1","source_node_ids":["node-1"],"narrative_purpose":"建立质问","visible_character_ids":["char-lin"],"primary_subject_ids":["char-lin"],"subject_focus":"林岚右手紧握的旧照片与锐利目光","subject_priority":"林岚始终占据视觉中心，背景虚化","prop_ids":["prop-photo"],"location_id":"loc-1","primary_action":"林岚握紧照片质问","shot_size":"近景","camera_angle":"平视","movement_candidate":"固定","dialogue":"你终于来了。","speaker_id":"char-lin","silence_seconds":0,"estimated_duration":5},
{"order":2,"beat_id":"beat-1","source_node_ids":["node-2"],"narrative_purpose":"展示否认","visible_character_ids":["char-zhou"],"primary_subject_ids":["char-zhou"],"subject_focus":"周明面部与微微摇头的动作","subject_priority":"周明保持画面中心，眼神闪躲可见","prop_ids":[],"location_id":"loc-1","primary_action":"周明摇头否认","shot_size":"中景","camera_angle":"过肩","movement_candidate":"固定","dialogue":"照片不是我放的。","speaker_id":"char-zhou","silence_seconds":0,"estimated_duration":4}
],"reasoning":"按正反打与反应镜头拆解对峙，沉默单独成镜保留呼吸感。"}""" + COARSE_STORYBOARD_FEWSHOT
    user_content = json.dumps(payload, ensure_ascii=False)
    data = chat_json_fn(system_prompt, user_content, tag=NAME) or {}
    rows = data.get("shots") or []
    if not rows:
        repair = user_content + "\n\n上一次没有返回任何镜头。请重新按视觉节拍逐项拆镜，确保 shots 非空、覆盖全部 source_node_ids，并只输出合法 JSON。"
        data = chat_json_fn(system_prompt, repair, tag=NAME) or {}
        rows = data.get("shots") or []
        if not rows:
            raise ScenePlanningError("coarse storyboard returned no shots after retry")
    shots: List[CoarseShot] = []
    covered = set()
    for index, row in enumerate(rows, 1):
        order = int(row.get("order") or index)
        node_ids = list(dict.fromkeys(row.get("source_node_ids") or []))
        unknown_nodes = [item for item in node_ids if item not in valid_nodes]
        if unknown_nodes:
            raise ScenePlanningError("unknown source node: " + ", ".join(unknown_nodes))
        beat_id = row.get("beat_id") or ""
        if beat_id not in valid_beats:
            raise ScenePlanningError(f"unknown beat: {beat_id}")
        character_ids = list(dict.fromkeys(row.get("visible_character_ids") or []))
        unknown_characters = [item for item in character_ids if item not in valid_characters]
        if unknown_characters:
            raise ScenePlanningError("unknown character: " + ", ".join(unknown_characters))
        primary_subject_ids = list(dict.fromkeys(row.get("primary_subject_ids") or character_ids[:1]))
        unknown_primary = [item for item in primary_subject_ids if item not in valid_characters]
        if unknown_primary:
            raise ScenePlanningError("unknown primary subject: " + ", ".join(unknown_primary))
        if any(item not in character_ids for item in primary_subject_ids):
            raise ScenePlanningError("primary subject must be visible")
        subject_focus = str(row.get("subject_focus") or "").strip()
        if not primary_subject_ids and not subject_focus:
            raise ScenePlanningError("subject focus is required for a shot without people")
        prop_ids = list(dict.fromkeys(row.get("prop_ids") or []))
        unknown_props = [item for item in prop_ids if item not in valid_props]
        if unknown_props:
            raise ScenePlanningError("unknown prop: " + ", ".join(unknown_props))
        location_id = row.get("location_id") or ""
        if location_id and location_id not in valid_locations:
            raise ScenePlanningError(f"unknown location: {location_id}")
        speaker_id = row.get("speaker_id") or None
        if speaker_id and speaker_id in valid_characters and speaker_id not in character_ids:
            character_ids.append(speaker_id)
        if speaker_id and speaker_id not in character_ids:
            raise ScenePlanningError("speaker must be one visible character")
        covered.update(node_ids)
        shots.append(CoarseShot(
            id=_shot_id(scene.id, order, node_ids), beat_id=beat_id, order=order,
            source_node_ids=node_ids, narrative_purpose=str(row.get("narrative_purpose") or "").strip(),
            visible_character_ids=character_ids, prop_ids=prop_ids, location_id=location_id,
            primary_subject_ids=primary_subject_ids, subject_focus=subject_focus,
            subject_priority=str(row.get("subject_priority") or "主体保持清晰可识别，不被背景抢夺").strip(),
            primary_action=str(row.get("primary_action") or "").strip(),
            shot_size=_normalize(row.get("shot_size"), SHOT_SIZE_MAP, "中景"),
            camera_angle=_normalize(row.get("camera_angle"), ANGLE_MAP, "平视"),
            movement_candidate=_normalize(row.get("movement_candidate"), MOVEMENT_MAP, "固定"),
            dialogue=(str(row.get("dialogue")).strip() if row.get("dialogue") else None),
            speaker_id=speaker_id,
            silence_seconds=max(0.0, float(row.get("silence_seconds") or 0)),
            estimated_duration=max(0.0, float(row.get("estimated_duration") or 0)),
        ))
    missing = sorted(valid_nodes - covered)
    if missing:
        if _coverage_retry:
            raise ScenePlanningError("uncovered source nodes: " + ", ".join(missing))
        missing_rows = [item.__dict__ for item in nodes if item.id in set(missing)]
        repair = (
            user_content
            + "\n\n上一次粗分镜遗漏了以下原文节点，不能把补丁镜头统一追加到末尾："
            + json.dumps(missing_rows, ensure_ascii=False)
            + "\n请重新输出完整 shots，按原文叙事顺序覆盖全部 source_node_ids。"
        )

        def retry_chat(system, user, tag=""):
            return chat_json_fn(system, repair, tag=tag)

        return make_coarse_storyboard(
            scene, nodes, beats, story_bible,
            chat_json_fn=retry_chat,
            _coverage_retry=True,
            elaboration_items=elaboration_items,
        )
    return sorted(shots, key=lambda item: item.order)
