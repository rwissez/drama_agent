# -*- coding: utf-8 -*-
"""把一个已审核粗镜头丰富为供应商无关的详细镜头。"""
from __future__ import annotations

import json
from typing import Callable, Optional

from domain.models import StoryBible
from domain.shot_spec import ClimaxKeyframe, ShotSpec, ShotState
from domain.storyboard import CoarseShot, ScenePlan
from llm import chat_json
from plugins.analyze_scene_beats import ScenePlanningError

NAME = "enrich_shot"


def enrich_shot(
    shot: CoarseShot,
    scene_plan: ScenePlan,
    story_bible: StoryBible,
    previous_end_state: Optional[ShotState],
    next_shot: Optional[CoarseShot],
    chat_json_fn: Callable = chat_json,
) -> ShotSpec:
    art = next((item for item in story_bible.art_direction_options if item.id == story_bible.selected_art_direction_id), None)
    payload = {
        "shot": shot.__dict__,
        "previous_end_state": previous_end_state.__dict__ if previous_end_state else None,
        "next_shot_intent": ({"id": next_shot.id, "narrative_purpose": next_shot.narrative_purpose,
                              "primary_action": next_shot.primary_action} if next_shot else None),
        "characters": [item.__dict__ for item in story_bible.characters if item.id in shot.visible_character_ids],
        "location": next((item.__dict__ for item in story_bible.locations if item.id == shot.location_id), None),
        "props": [item.__dict__ for item in story_bible.props if item.id in shot.prop_ids],
        "art_direction": art.__dict__ if art else None,
    }
    system_prompt = """你是电影分镜导演。将一个已审核粗镜头丰富为标准 ShotSpec，禁止改变镜头事实和实体 ID，也不得创建输入中不存在的人物、地点、道具或源节点 ID。
start_state、development、climax_state、end_state 是可选叙事槽位，不要求凑齐四段；短反应镜头可以只有一个状态。
必须生成一个 keyframe，从实际存在的 start/development/climax/end 中选择最适合静态表达的高潮定格；禁止半完成动作。
台词只描述表演、语速、音量、重音和停顿；沉默要写原因、表演、环境声和结束触发。
用上一镜 end_state 约束本镜开始，并根据下一镜意图生成转场和 continuity。subjects 必须继承粗镜头主体，composition 分别描述前景、中景、背景和轴线方向。timeline 必须从 0 秒开始、连续不重叠，最后一段 end_seconds 必须等于 duration.total_seconds。
每个可见道具都必须在 development 或 timeline 的某一段描述里写出人物与它的具体交互方式（拿、握、递、放、照、指、挂、看等），并写清楚背景环境（墙面、家具、窗外等）。
人物外貌与穿搭属于固定设定：不得在状态或动作描述里改变发型、服装、年龄或性别。
时长必须拆分且 total_seconds 等于各分项之和。negative_constraints 写本镜禁止出现的主体漂移、身份变化、多余人物、肢体异常和连续性破坏。
只输出合法 JSON：{"shot":{"subjects":{"primary_subject_ids":["char-id"],"secondary_subject_ids":[],"subject_focus":"视觉焦点","subject_action":"单一动作","subject_performance":"可见表演","subject_priority":"主体始终为视觉中心"},"composition":{"description":"构图","foreground":"前景","midground":"中景","background":"背景","screen_direction":"轴线方向"},"start_state":null,"development":[{"at_seconds":0.5,"description":"可见动作"}],"climax_state":null,"end_state":null,"timeline":[{"start_seconds":0,"end_seconds":4,"description":"可见动作"}],"dialogue":{"speaker_id":"char-id","text":"台词","emotion":"情绪","pace":"语速","volume":"音量","emphasis":[],"pauses":[],"start_seconds":0,"end_seconds":4},"silence":{"reason":"原因","duration_seconds":2,"performance":"表演","breathing":"呼吸","gaze":"视线","body_state":"身体状态","environment_sound":["环境声"],"end_trigger":"结束触发"},"blocking":{},"camera":{},"lighting":{},"audio":{},"transition_in":null,"transition_out":null,"continuity":{},"duration":{"total_seconds":4},"keyframe":{},"negative_constraints":[],"reasoning":"一句话说明本镜的动作拆解思路与高潮帧选择理由（60字内）"}}
字段名必须与示例完全一致：development 的元素用 at_seconds，silence 的结束触发用 end_trigger；不要把数组元素写成字符串，不要发明示例之外的字段名。
所有描述保持精炼：development、timeline 每段不超过 25 字，reasoning 不超过 60 字，只输出必要字段，不要输出 JSON 之外的任何文字。

姿态示范（同一人物只改姿态，主体与穿搭不变，模仿这种写法）：
"图1：人物站立，身体微微侧转，双手自然垂在身体两侧，看向镜头"；
"图2：人物坐在椅子上，身体微微前倾，单手撑住脸颊，看向侧方"；
"图3：人物侧身站立，低头看向地面，双手放在身前"。

输出格式示范（节选，字段名与层级一字不差，development 元素用 at_seconds、silence 用 end_trigger、timeline 用 start_seconds/end_seconds，禁止发明新字段）：
"development":[{"at_seconds":0.5,"description":"右手握紧旧照片，指节泛白，照片边缘皱起"}],
"dialogue":{"speaker_id":"char-lin","text":"你终于来了。","emotion":"克制","pace":"慢","volume":"低","emphasis":["终于"],"pauses":[1.0],"start_seconds":0.5,"end_seconds":3.5},
"silence":{"reason":"等待回应","duration_seconds":2.0,"performance":"纹丝不动，呼吸放缓","breathing":"缓慢","gaze":"注视对方","body_state":"双手垂放","environment_sound":["挂钟滴答"],"end_trigger":"周明开口"},
"timeline":[{"start_seconds":0,"end_seconds":2,"description":"握紧照片保持静止"},{"start_seconds":2,"end_seconds":5,"description":"缓慢抬眼望向门口"}]"""
    payload_text = json.dumps(payload, ensure_ascii=False, default=lambda value: value.__dict__)
    data = chat_json_fn(system_prompt, payload_text, tag=NAME) or {}
    row = data.get("shot")
    if not isinstance(row, dict):
        # 模型偶发漏掉 shot 对象：带提醒重试一次。
        repair = payload_text + "\n\n（注意：上一次回答没有返回 shot 对象。请只输出合法 JSON，把详细分镜放在 {\"shot\":{...}} 中，字段名与示例完全一致。）"
        data = chat_json_fn(system_prompt, repair, tag=NAME) or {}
        row = data.get("shot")
        if not isinstance(row, dict):
            raise ScenePlanningError("shot enrichment returned no shot")
    merged = dict(row)
    merged.update({
        "id": shot.id, "scene_id": scene_plan.scene_id, "beat_id": shot.beat_id, "order": shot.order,
        "display_id": shot.display_id,
        "narrative_purpose": shot.narrative_purpose, "source_node_ids": shot.source_node_ids,
        "visible_character_ids": shot.visible_character_ids, "prop_ids": shot.prop_ids, "location_id": shot.location_id,
        "status": "enriched", "revision": scene_plan.revision,
    })
    spec = ShotSpec.from_dict(merged)
    available = {"start": spec.start_state, "climax": spec.climax_state, "end": spec.end_state}

    def _valid_keyframe(candidate: ClimaxKeyframe) -> bool:
        if candidate.source_state == "development":
            return bool(spec.development)
        return available.get(candidate.source_state) is not None

    if not spec.keyframe.description or not _valid_keyframe(spec.keyframe):
        # 模型给出的高潮帧缺失或引用了不存在的状态：按可静态表达的现有状态自动回退。
        for source, description, reason in (
            ("climax", spec.climax_state.description if spec.climax_state else "", "优先选择已有高潮状态"),
            ("end", spec.end_state.description if spec.end_state else "", "选择动作结果或结束状态"),
            ("development", spec.development[-1].description if spec.development else "", "选择可静态表达的发展事件"),
            ("start", spec.start_state.description if spec.start_state else "", "无明显高潮，选择主体稳定状态"),
        ):
            if description:
                spec.keyframe = ClimaxKeyframe(source, description, reason)
                break
        else:
            raise ScenePlanningError("shot must contain at least one visual state")
    if not _valid_keyframe(spec.keyframe):
        raise ScenePlanningError("keyframe must reference an existing shot state")
    if spec.dialogue and spec.dialogue.speaker_id not in shot.visible_character_ids:
        # 模型偶发把说话人写成可见人物之外的 ID：回退到粗分镜已审核的说话人。
        if shot.speaker_id and shot.speaker_id in shot.visible_character_ids:
            spec.dialogue.speaker_id = shot.speaker_id
        else:
            raise ScenePlanningError("dialogue speaker must be visible")
    unknown_subjects = [item for item in spec.subjects.primary_subject_ids if item not in shot.visible_character_ids]
    if unknown_subjects:
        # 模型偶发写出可见人物之外的主体：过滤后回退到粗分镜主体。
        spec.subjects.primary_subject_ids = [item for item in spec.subjects.primary_subject_ids if item in shot.visible_character_ids]
        if not spec.subjects.primary_subject_ids:
            spec.subjects.primary_subject_ids = list(shot.primary_subject_ids[:1] or shot.visible_character_ids[:1])
    duration_parts = [spec.duration.action_setup_seconds, spec.duration.action_seconds,
                      spec.duration.dialogue_seconds, spec.duration.reaction_seconds,
                      spec.duration.silence_seconds, spec.duration.transition_buffer_seconds]
    if any(item < 0 for item in duration_parts) or spec.duration.total_seconds < 0:
        raise ScenePlanningError("duration values must be non-negative")
    # 轻度修复时间轴边界：首段对齐 0、末段对齐总时长；重叠与空洞仍严格拒绝。
    if spec.timeline:
        spec.timeline.sort(key=lambda item: item.start_seconds)
        if spec.timeline[0].start_seconds > 0:
            spec.timeline[0].start_seconds = 0.0
        if spec.timeline[-1].end_seconds != spec.duration.total_seconds:
            spec.timeline[-1].end_seconds = spec.duration.total_seconds
    timeline_errors = spec.validate()
    if timeline_errors:
        raise ScenePlanningError("timeline validation failed: " + "; ".join(timeline_errors))
    return spec
