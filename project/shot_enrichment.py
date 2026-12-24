# -*- coding: utf-8 -*-
"""详细分镜的逐镜编排、连续性检查与审核表输出。"""
from __future__ import annotations

from typing import Callable, List, Optional

from domain.models import StoryBible
from domain.shot_spec import ContinuityIssue, EnrichedScenePlan, ShotSpec, ShotState
from domain.storyboard import CoarseShot, ScenePlan
from plugins.enrich_shot import enrich_shot


def _invalid_spec(shot: CoarseShot, plan: ScenePlan, message: str) -> ShotSpec:
    return ShotSpec(
        id=shot.id, scene_id=plan.scene_id, beat_id=shot.beat_id, order=shot.order,
        narrative_purpose=shot.narrative_purpose, source_node_ids=list(shot.source_node_ids),
        visible_character_ids=list(shot.visible_character_ids), prop_ids=list(shot.prop_ids),
        location_id=shot.location_id, status="invalid", revision=plan.revision, errors=[message],
    )


def _continuity_issues(shots: List[ShotSpec]) -> List[ContinuityIssue]:
    issues: List[ContinuityIssue] = []
    valid = [item for item in shots if item.status != "invalid"]
    for previous, current in zip(valid, valid[1:]):
        exit_facts = set(previous.continuity.exit_facts)
        for requirement in current.continuity.entry_requirements:
            if requirement not in exit_facts:
                issues.append(ContinuityIssue(
                    shot_id=current.id, related_shot_id=previous.id,
                    message=f"上一镜结束事实无法满足本镜入口：{requirement}",
                ))
    return issues


def enrich_scene_plan(
    scene_plan: ScenePlan,
    story_bible: StoryBible,
    shot_enricher: Callable = enrich_shot,
) -> EnrichedScenePlan:
    """按镜头顺序丰富；失败镜头标记 invalid，其余镜头继续。"""
    results: List[ShotSpec] = []
    previous_end: Optional[ShotState] = None
    ordered = sorted(scene_plan.shots, key=lambda item: item.order)
    for index, shot in enumerate(ordered):
        next_shot = ordered[index + 1] if index + 1 < len(ordered) else None
        try:
            spec = shot_enricher(shot, scene_plan, story_bible, previous_end, next_shot)
            spec.status = "enriched"
            results.append(spec)
            if spec.end_state is not None:
                previous_end = spec.end_state
            elif spec.climax_state is not None:
                previous_end = spec.climax_state
            elif spec.start_state is not None:
                previous_end = spec.start_state
        except Exception as exc:
            results.append(_invalid_spec(shot, scene_plan, str(exc)))
    return EnrichedScenePlan(
        scene_id=scene_plan.scene_id, shots=results,
        issues=_continuity_issues(results), source_revision=scene_plan.revision,
    )


def _cell(value) -> str:
    return str(value or "").replace("|", "｜").replace("\n", " ").strip()


def _state(value: Optional[ShotState]) -> str:
    return _cell(value.description if value else "—")


def format_detailed_storyboard_markdown(plan: EnrichedScenePlan) -> str:
    lines = [
        f"## 详细分镜表（场次 {plan.scene_id}）", "",
        "| 镜头ID | 顺序 | 起始状态 | 发展事件 | 高潮状态 | 结束状态 | 表演/对白 | 摄影 | 时长 | 高潮定格帧 | 状态 |",
        "|---|---:|---|---|---|---|---|---|---:|---|---|",
    ]
    for shot in sorted(plan.shots, key=lambda item: item.order):
        events = "；".join(f"{item.at_seconds:g}s {item.description}" for item in shot.development) or "—"
        performance = shot.dialogue.text if shot.dialogue else (
            f"沉默 {shot.silence.duration_seconds:g}s：{shot.silence.performance}" if shot.silence else "—"
        )
        camera = " / ".join(item for item in [shot.camera.shot_size, shot.camera.angle,
                                                shot.camera.primary_movement, shot.camera.focus_plan] if item) or "—"
        keyframe = shot.keyframe.description or "—"
        status = shot.status if not shot.errors else f"{shot.status}：{'；'.join(shot.errors)}"
        lines.append(
            f"| {_cell(shot.id)} | {shot.order} | {_state(shot.start_state)} | {_cell(events)} | "
            f"{_state(shot.climax_state)} | {_state(shot.end_state)} | {_cell(performance)} | "
            f"{_cell(camera)} | {shot.duration.total_seconds:g}s | {_cell(keyframe)} | {_cell(status)} |"
        )
    if plan.issues:
        lines.extend(["", "### 连续性问题", ""])
        lines.extend(f"- `{item.related_shot_id}` → `{item.shot_id}`：{item.message}" for item in plan.issues)
    return "\n".join(lines) + "\n"
