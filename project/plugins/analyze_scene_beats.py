# -*- coding: utf-8 -*-
"""单场戏剧节拍分析插件。"""
from __future__ import annotations

import hashlib
import json
from typing import Callable, List

from domain.models import StoryBible
from domain.script_structure import SceneUnitCandidate, SourceNode
from domain.storyboard import DramaticBeat
from llm import chat_json

NAME = "analyze_scene_beats"


class ScenePlanningError(ValueError):
    pass


def _beat_id(scene_id: str, order: int, node_ids: List[str]) -> str:
    raw = f"{scene_id}|{order}|{'|'.join(node_ids)}"
    return "beat-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def analyze_scene_beats(
    scene: SceneUnitCandidate,
    nodes: List[SourceNode],
    story_bible: StoryBible,
    chat_json_fn: Callable = chat_json,
) -> List[DramaticBeat]:
    valid_node_ids = {node.id for node in nodes}
    valid_character_ids = {item.id for item in story_bible.characters}
    context = {
        "scene": {
            "id": scene.id,
            "heading": scene.heading,
            "location": scene.location,
            "time": scene.time_label,
        },
        "director_strategy": story_bible.classification.primary_type,
        "story": {
            "title": story_bible.title,
            "tone": story_bible.tone,
            "themes": story_bible.themes,
        },
        "characters": [
            {
                "id": item.id,
                "name": item.name,
                "core_desire": item.core_desire,
                "dramatic_function": item.dramatic_function,
            }
            for item in story_bible.characters
        ],
        "source_nodes": [
            {
                "id": node.id,
                "type": node.node_type,
                "speaker": node.speaker,
                "text": node.text,
            }
            for node in nodes
        ],
    }
    system_prompt = """你是电影化戏剧分析师。只分析当前场次的戏剧节拍，不拆分镜头、不改写原文。
每个节拍必须说明：谁想做什么、阻力是什么、发生了什么、情绪如何变化、信息如何变化。
source_node_ids 必须逐字使用输入中存在的节点 ID；objective_character_id 必须使用输入人物 ID 或 null。
所有源节点至少被一个节拍覆盖。输出合法 JSON：
{"beats":[{"order":1,"objective_character_id":"char-id或null","objective":"目标","conflict":"冲突","event":"事件","emotional_change":"情绪变化","information_change":"信息变化","source_node_ids":["node-id"]}],"reasoning":"用 1–2 句话说明本场节拍的划分逻辑（60字内）"}

格式示范（模仿此格式输出，字段名一字不差，null 就写 null，禁止发明新字段）：
{"beats":[
{"order":1,"objective_character_id":"char-lin","objective":"迫使周明回应","conflict":"周明沉默并否认","event":"林岚以旧照片质问","emotional_change":"压抑转为对抗","information_change":"周明否认放置照片","source_node_ids":["node-1","node-2"]},
{"order":2,"objective_character_id":"char-zhou","objective":"回避真相","conflict":"林岚步步紧逼","event":"周明暗示灯自己熄灭","emotional_change":"紧张转为诡异","information_change":"引入超自然暗示","source_node_ids":["node-3"]}
],"reasoning":"以两次问答交锋为界，先质问后揭示异常，构成节拍递进。"}"""
    data = chat_json_fn(system_prompt, json.dumps(context, ensure_ascii=False), tag=NAME) or {}
    rows = data.get("beats") or []
    if not rows:
        raise ScenePlanningError("scene beat analysis returned no beats")

    beats: List[DramaticBeat] = []
    covered = set()
    for index, row in enumerate(rows, 1):
        order = int(row.get("order") or index)
        node_ids = list(dict.fromkeys(row.get("source_node_ids") or []))
        unknown_nodes = [item for item in node_ids if item not in valid_node_ids]
        if unknown_nodes:
            raise ScenePlanningError("unknown source node: " + ", ".join(unknown_nodes))
        character_id = row.get("objective_character_id") or None
        if character_id and character_id not in valid_character_ids:
            raise ScenePlanningError(f"unknown character: {character_id}")
        covered.update(node_ids)
        beats.append(DramaticBeat(
            id=_beat_id(scene.id, order, node_ids),
            order=order,
            objective_character_id=character_id,
            objective=str(row.get("objective") or "").strip(),
            conflict=str(row.get("conflict") or "").strip(),
            event=str(row.get("event") or "").strip(),
            emotional_change=str(row.get("emotional_change") or "").strip(),
            information_change=str(row.get("information_change") or "").strip(),
            source_node_ids=node_ids,
        ))
    missing = sorted(valid_node_ids - covered)
    if missing:
        # 模型偶发漏覆盖：把遗漏节点并入相邻节拍，避免单次输出波动中断整场生成。
        beats[-1].source_node_ids.extend(missing)
    return sorted(beats, key=lambda item: item.order)
