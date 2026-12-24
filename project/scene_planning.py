# -*- coding: utf-8 -*-
"""按场执行“戏剧节拍 → 粗分镜”的应用服务。"""
from __future__ import annotations

from typing import Callable

from domain.models import StoryBible
from domain.script_structure import PreprocessResult
from domain.storyboard import ScenePlan, format_display_id
from plugins.analyze_scene_beats import ScenePlanningError, analyze_scene_beats
from plugins.make_coarse_storyboard import make_coarse_storyboard


def plan_scene(
    scene_id: str,
    preprocess_result: PreprocessResult,
    story_bible: StoryBible,
    beat_analyzer: Callable = analyze_scene_beats,
    shot_generator: Callable = make_coarse_storyboard,
) -> ScenePlan:
    scene = next((item for item in preprocess_result.scenes if item.id == scene_id), None)
    if scene is None:
        raise ScenePlanningError(f"unknown scene: {scene_id}")
    node_ids = set(scene.node_ids)
    nodes = [item for item in preprocess_result.nodes if item.id in node_ids]
    beats = beat_analyzer(scene, nodes, story_bible)
    shots = shot_generator(scene, nodes, beats, story_bible)
    for shot_order, shot in enumerate(sorted(shots, key=lambda item: item.order), 1):
        shot.order = shot_order
        shot.display_id = format_display_id(scene.order, shot_order)
    plan = ScenePlan(scene_id=scene_id, beats=beats, shots=shots)
    errors = plan.validate(preprocess_result, story_bible)
    if errors:
        raise ScenePlanningError("; ".join(errors))
    return plan


def _cell(value) -> str:
    return str(value or "").replace("|", "／").replace("\n", " ").strip()


def format_scene_plan_markdown(plan: ScenePlan) -> str:
    lines = [
        f"## 粗分镜审核表（场次 {plan.scene_id}）",
        "",
        "| 镜头ID | 顺序 | 节拍 | 戏剧作用 | 主要动作 | 景别 | 机位 | 运镜候选 | 对白/沉默 | 预计时长 |",
        "|---|---:|---|---|---|---|---|---|---|---:|",
    ]
    for shot in sorted(plan.shots, key=lambda item: item.order):
        speech = shot.dialogue or (f"沉默 {shot.silence_seconds:g} 秒" if shot.silence_seconds else "")
        lines.append(
            f"| {_cell(shot.id)} | {shot.order} | {_cell(shot.beat_id)} | "
            f"{_cell(shot.narrative_purpose)} | {_cell(shot.primary_action)} | "
            f"{_cell(shot.shot_size)} | {_cell(shot.camera_angle)} | "
            f"{_cell(shot.movement_candidate)} | {_cell(speech)} | {shot.estimated_duration:g}s |"
        )
    return "\n".join(lines) + "\n"
