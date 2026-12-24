# -*- coding: utf-8 -*-
"""从 ShotSpec 确定性编译标准、高潮帧和平台视频 Prompt。

规范（固定主体原则）：
- 人物本体 + 穿搭 + 光影画质 + 负面词 属于「固定设定」，逐镜原样复制、不得改动；
- 每镜唯一变化的是姿态、动作、交互与光影；
- 关键道具必须出现在画面中并随动作发生交互；
- 台词以完整原文写入，只描述表演、不做配音要求。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List

from domain.models import ArtDirectionOption, CharacterProfile, StoryBible
from domain.shot_spec import EnrichedScenePlan, ShotSpec


@dataclass
class ProviderPrompt:
    provider: str
    text: str
    negative_prompt: str = ""
    duration_seconds: float = 0.0


@dataclass
class CompiledShotPrompts:
    shot_id: str
    display_id: str
    full_t2v_prompt: str
    compact_t2v_prompt: str
    negative_prompt: str
    standard_video_prompt: str
    keyframe_prompt: str
    keyframe_negative_prompt: str
    providers: Dict[str, ProviderPrompt] = field(default_factory=dict)
    applied_rules: List[Dict] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return asdict(self)


# 画质前缀：人物固定块的统一开头（逐字复制、不得改动）
PORTRAIT_QUALITY = "写实人像摄影，8k超高清，单反RAW原图"
SCENE_QUALITY = "写实电影摄影，8k超高清，单反RAW原图"

# 固定负面词：所有镜头共用（逐字复制、不得删改）
FIXED_NEGATIVE = [
    "畸形五官", "变形脸", "五官错位", "脸型改变", "发色改变", "发型改变",
    "夸张妆容", "网红脸", "过度磨皮", "塑料皮肤", "扭曲手指", "多余肢体",
    "模糊", "卡通", "动漫", "插画", "油画", "重滤镜",
]


def _selected_art(bible: StoryBible) -> ArtDirectionOption:
    return next(
        (item for item in bible.art_direction_options if item.id == bible.selected_art_direction_id),
        ArtDirectionOption(),
    )


def _character(character_id: str, bible: StoryBible):
    return next((item for item in bible.characters if item.id == character_id), None)


def _names(ids: List[str], bible: StoryBible) -> str:
    parts = []
    for entity_id in ids:
        item = _character(entity_id, bible)
        if item:
            parts.append(item.name)
    return "、".join(parts)


def _character_fixed_block(character: CharacterProfile) -> str:
    """人物固定块：人物本体 + 穿搭 + 画质，逐字复制、每一镜不改动。"""
    bits = [PORTRAIT_QUALITY, character.name]
    identity = "，".join(x for x in [character.identity, character.age, character.gender] if x and x != "主角" and x != "配角")
    if identity:
        bits.append(identity)
    appearance = character.appearance
    if appearance.summary:
        bits.append(appearance.summary)
    if appearance.hair:
        bits.append(f"发型：{appearance.hair}")
    if appearance.eyes:
        bits.append(f"眼睛：{appearance.eyes}")
    if appearance.body:
        bits.append(f"身形：{appearance.body}")
    if appearance.distinctive_features:
        bits.append("显著特征：" + "，".join(appearance.distinctive_features))
    if character.base_costume:
        bits.append("穿着" + character.base_costume)
    return "，".join(x.strip("，。 ") for x in bits if x and x.strip("，。 "))


def _fixed_subject_blocks(shot: ShotSpec, bible: StoryBible) -> str:
    """本镜所有可见人物的固定块（逐字复制），无人镜头返回画质前缀。"""
    blocks = [
        _character_fixed_block(item)
        for item_id in shot.visible_character_ids
        for item in [next((x for x in bible.characters if x.id == item_id), None)]
        if item
    ]
    if blocks:
        return "，".join(blocks) + "；以上人物外貌与穿搭为固定设定，本镜不得改动"
    return SCENE_QUALITY


def _props(ids: List[str], bible: StoryBible) -> str:
    by_id = {item.id: item for item in bible.props}
    parts = []
    for entity_id in ids:
        item = by_id.get(entity_id)
        if item:
            visual = f"，{item.stable_visual_description}" if item.stable_visual_description else ""
            parts.append(f"{item.name}{visual}")
    return "、".join(parts)


def _unique_text(items: List[str]) -> str:
    return "，".join(dict.fromkeys(text.strip("，。 ") for text in items if text and text.strip("，。 ")))


def _timeline(shot: ShotSpec) -> str:
    if shot.timeline:
        return "；".join(
            f"{item.start_seconds:g}-{item.end_seconds:g}秒：{item.description}"
            for item in shot.timeline
        )
    return "；".join(f"{item.at_seconds:g}秒：{item.description}" for item in shot.development)


def _pose(shot: ShotSpec) -> str:
    """本镜唯一变化的「姿态」：定格帧 + 调度 + 主体动作。"""
    parts = [shot.keyframe.description, shot.blocking.description,
             shot.subjects.subject_action, shot.subjects.subject_performance]
    return _unique_text(parts)


def _negative_text(shot: ShotSpec, art: ArtDirectionOption) -> str:
    return _unique_text([
        "人物身份漂移", "主体失焦", "服装变化", "道具消失", "空间方向跳变", "画面闪烁",
        *FIXED_NEGATIVE,
        art.negative_prompt, *shot.negative_constraints,
    ])


def _location_text(shot: ShotSpec, bible: StoryBible) -> str:
    location = next((item for item in bible.locations if item.id == shot.location_id), None)
    if not location:
        return ""
    return f"{location.name}，{location.stable_visual_description}".strip("，")


def _background_text(shot: ShotSpec) -> str:
    """背景环境描述：背景 + 中景 + 前景。"""
    bits = [shot.composition.background, shot.composition.midground, shot.composition.foreground]
    return "，".join(x for x in bits if x)


def compile_full_t2v(shot: ShotSpec, bible: StoryBible, art: ArtDirectionOption) -> str:
    location = next((item for item in bible.locations if item.id == shot.location_id), None)
    primary_ids = shot.subjects.primary_subject_ids or shot.visible_character_ids[:1]
    primary = _names(primary_ids, bible) or shot.subjects.subject_focus or "场景事件"
    subject_bits = [primary, shot.subjects.subject_focus, shot.subjects.subject_action,
                    shot.subjects.subject_performance, shot.subjects.subject_priority]
    fixed = _fixed_subject_blocks(shot, bible)
    sections = [
        f"镜头 {shot.display_id or shot.id}",
        "主体锁定：" + _unique_text(subject_bits),
        "固定主体（逐字复制，不得改动）：" + fixed,
        "本镜姿态与动作：" + (_pose(shot) or shot.narrative_purpose),
        "场景与构图：" + _unique_text([
            location.name if location else "",
            location.stable_visual_description if location else "",
            shot.composition.description,
            f"前景{shot.composition.foreground}" if shot.composition.foreground else "",
            f"中景{shot.composition.midground}" if shot.composition.midground else "",
            f"背景{shot.composition.background}" if shot.composition.background else "",
            shot.composition.screen_direction or shot.blocking.screen_direction,
        ]),
        "动作时间轴：" + (_timeline(shot) or shot.narrative_purpose),
    ]
    prop_text = _props(shot.prop_ids, bible)
    if prop_text:
        sections.append(
            "道具与交互：" + prop_text
            + "；以上道具必须出现在画面中，并与人物动作发生交互（如拿、握、递、放、照、指），具体交互见动作时间轴"
        )
    if shot.timeline and shot.development:
        sections.append("动作节点：" + "；".join(
            f"{item.at_seconds:g}秒：{item.description}" for item in shot.development
        ))
    elif shot.development:
        sections.append("动作节点：" + "；".join(
            f"{item.at_seconds:g}秒：{item.description}" for item in shot.development
        ))
    if shot.dialogue:
        speaker = _names([shot.dialogue.speaker_id], bible) or shot.dialogue.speaker_id
        performance = (
            f"{speaker}以{shot.dialogue.emotion or '自然'}情绪、{shot.dialogue.pace or '正常'}语速、"
            f"{shot.dialogue.volume or '正常'}音量表演台词“{shot.dialogue.text}”，"
            f"重音落在“{'、'.join(shot.dialogue.emphasis)}”"
            if shot.dialogue.emphasis else
            f"{speaker}以{shot.dialogue.emotion or '自然'}情绪、{shot.dialogue.pace or '正常'}语速、"
            f"{shot.dialogue.volume or '正常'}音量表演台词“{shot.dialogue.text}”"
        )
        sections.append(performance + "，自然口部活动；后期另行配音")
    if shot.silence:
        sections.append(
            f"沉默{shot.silence.duration_seconds:g}秒：{shot.silence.performance}；"
            f"环境声：{'、'.join(shot.silence.environment_sound)}"
        )
    camera = _unique_text([shot.camera.shot_size, shot.camera.angle, shot.camera.primary_movement,
                           shot.camera.movement_speed, shot.camera.focus_plan])
    if camera:
        sections.append("摄影：" + camera)
    if shot.lighting.description:
        sections.append("灯光：" + shot.lighting.description)
    audio = _unique_text(shot.audio.environment + shot.audio.effects + [shot.audio.music])
    if audio:
        sections.append("声音：" + audio)
    continuity = _unique_text(shot.continuity.entry_requirements + shot.continuity.exit_facts)
    if continuity:
        sections.append("连续性：" + continuity)
    if shot.transition_out:
        sections.append(f"出镜转场：{shot.transition_out.kind}，匹配锚点：{shot.transition_out.anchor}")
    if art.positive_prompt:
        sections.append("全局视觉：" + art.positive_prompt)
    sections.append(f"总时长：{shot.duration.total_seconds:g}秒")
    return "。".join(section.strip("。 ") for section in sections if section.strip("。 ")) + "。"


def compile_compact_t2v(shot: ShotSpec, bible: StoryBible, art: ArtDirectionOption) -> str:
    primary_ids = shot.subjects.primary_subject_ids or shot.visible_character_ids[:1]
    primary = _names(primary_ids, bible) or shot.subjects.subject_focus or "场景事件"
    action = shot.subjects.subject_action or shot.narrative_purpose or _timeline(shot)
    fixed = _fixed_subject_blocks(shot, bible)
    background = _background_text(shot) or (_location_text(shot, bible) or "场景环境")
    dialogue = f"台词“{shot.dialogue.text}”（后期另行配音）" if shot.dialogue else ""
    props = _props(shot.prop_ids, bible)
    camera = _unique_text([shot.camera.shot_size, shot.camera.angle, shot.camera.primary_movement])
    continuity = _unique_text(shot.continuity.exit_facts)
    return "。".join(filter(None, [
        f"镜头 {shot.display_id or shot.id}，主体锁定：{primary}",
        f"固定主体：{fixed}" if fixed else "",
        f"核心动作：{action}", dialogue,
        f"背景：{background}" if background else "",
        f"关键道具与交互：{props}" if props else "",
        f"摄影：{camera}" if camera else "",
        f"关键连续性：{continuity}" if continuity else "",
        f"时长：{shot.duration.total_seconds:g}秒",
    ])) + "。"


def _standard_video(shot: ShotSpec, bible: StoryBible, art: ArtDirectionOption) -> str:
    return compile_full_t2v(shot, bible, art)


def _keyframe(shot: ShotSpec, bible: StoryBible, art: ArtDirectionOption) -> str:
    """高潮剧照：固定主体（人物/道具/背景/光影）+ 本图唯一变化的姿态。"""
    segments = [_fixed_subject_blocks(shot, bible)]
    prop_text = _props(shot.prop_ids, bible)
    if prop_text:
        segments.append(f"关键道具（画面内可见并与动作相关）：{prop_text}")
    location_text = _location_text(shot, bible)
    if location_text:
        segments.append("场景：" + location_text)
    background = _background_text(shot)
    if background:
        segments.append("背景：" + background)
    if art.positive_prompt:
        segments.append("全局视觉：" + art.positive_prompt)
    lighting = shot.lighting.description or art.lighting_style
    if lighting:
        segments.append("光影：" + lighting)
    pose = _pose(shot)
    if pose:
        segments.append("本图姿态（每张唯一变化）：" + pose)
    segments.extend([
        shot.camera.shot_size,
        shot.camera.angle,
        shot.camera.focus_plan,
        "单帧定格，主体完整清晰，动作结果明确",
    ])
    return "，".join(item.strip("， ") for item in segments if item and item.strip("， "))


def compile_shot_prompts(shot: ShotSpec, bible: StoryBible) -> CompiledShotPrompts:
    if shot.status == "invalid":
        raise ValueError(f"cannot compile invalid shot: {shot.id}")
    art = _selected_art(bible)
    full = compile_full_t2v(shot, bible, art)
    compact = compile_compact_t2v(shot, bible, art)
    standard = _standard_video(shot, bible, art)
    negative = _negative_text(shot, art)
    jimeng = (
        f"电影化连续镜头，{standard} 保持主体身份、服装、道具和空间方向稳定；"
        f"不要生成字幕，不要求画面模型准确发声。"
    )
    event_track = "；".join(f"{item.at_seconds:g}s {item.description}" for item in shot.development)
    kling = (
        f"时长 {shot.duration.total_seconds:g}s｜{shot.camera.shot_size}，{shot.camera.angle}，"
        f"{shot.camera.primary_movement}｜起始：{shot.start_state.description if shot.start_state else '承接前镜'}"
        f"｜时间轴：{event_track or '保持主体动作与表演'}｜结束："
        f"{shot.end_state.description if shot.end_state else shot.keyframe.description}｜"
        f"{standard}"
    )
    references = []
    for index, character_id in enumerate(shot.subjects.primary_subject_ids or shot.visible_character_ids, 1):
        character = next((item for item in bible.characters if item.id == character_id), None)
        if character:
            references.append(f"[character{index}:{character.name}]")
    reference_video = " ".join(references + [full])
    return CompiledShotPrompts(
        shot_id=shot.id,
        display_id=shot.display_id or shot.id,
        full_t2v_prompt=full,
        compact_t2v_prompt=compact,
        negative_prompt=negative,
        standard_video_prompt=standard,
        keyframe_prompt=_keyframe(shot, bible, art),
        keyframe_negative_prompt=negative,
        providers={
            "jimeng": ProviderPrompt("jimeng", jimeng, negative, shot.duration.total_seconds),
            "kling": ProviderPrompt("kling", kling, negative, shot.duration.total_seconds),
            "reference_video": ProviderPrompt("reference_video", reference_video, negative, shot.duration.total_seconds),
        },
        applied_rules=list(shot.applied_rules),
    )


def compile_scene_prompts(scene: EnrichedScenePlan, bible: StoryBible) -> List[CompiledShotPrompts]:
    return [compile_shot_prompts(shot, bible) for shot in sorted(scene.shots, key=lambda item: item.order)
            if shot.status != "invalid"]
