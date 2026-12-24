# -*- coding: utf-8 -*-
"""供应商无关的详细分镜领域模型。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields as dataclass_fields
from typing import Dict, List, Optional, Union, get_type_hints


@dataclass
class ShotState:
    description: str = ""
    character_positions: Dict[str, str] = field(default_factory=dict)
    prop_states: Dict[str, str] = field(default_factory=dict)
    gaze: Dict[str, str] = field(default_factory=dict)
    pose: Dict[str, str] = field(default_factory=dict)


@dataclass
class TimedEvent:
    at_seconds: float = 0.0
    description: str = ""


@dataclass
class TimelineEvent:
    start_seconds: float = 0.0
    end_seconds: float = 0.0
    description: str = ""


@dataclass
class SubjectSpec:
    primary_subject_ids: List[str] = field(default_factory=list)
    secondary_subject_ids: List[str] = field(default_factory=list)
    subject_focus: str = ""
    subject_action: str = ""
    subject_performance: str = ""
    subject_priority: str = ""


@dataclass
class CompositionSpec:
    description: str = ""
    foreground: str = ""
    midground: str = ""
    background: str = ""
    screen_direction: str = ""


@dataclass
class DialogueTrack:
    speaker_id: str = ""
    text: str = ""
    emotion: str = ""
    pace: str = ""
    volume: str = ""
    emphasis: List[str] = field(default_factory=list)
    pauses: List[float] = field(default_factory=list)
    start_seconds: float = 0.0
    end_seconds: float = 0.0


@dataclass
class SilencePlan:
    reason: str = ""
    duration_seconds: float = 0.0
    performance: str = ""
    breathing: str = ""
    gaze: str = ""
    body_state: str = ""
    environment_sound: List[str] = field(default_factory=list)
    end_trigger: str = ""


@dataclass
class BlockingPlan:
    description: str = ""
    screen_direction: str = ""
    action_trajectory: str = ""


@dataclass
class CameraPlan:
    shot_size: str = ""
    angle: str = ""
    primary_movement: str = "固定"
    secondary_movement: Optional[str] = None
    movement_speed: str = ""
    focus_plan: str = ""


@dataclass
class LightingPlan:
    description: str = ""


@dataclass
class AudioPlan:
    environment: List[str] = field(default_factory=list)
    effects: List[str] = field(default_factory=list)
    music: str = ""


@dataclass
class TransitionPlan:
    kind: str = "硬切"
    anchor: str = ""
    alternate: str = ""


@dataclass
class ContinuityContract:
    entry_requirements: List[str] = field(default_factory=list)
    exit_facts: List[str] = field(default_factory=list)


@dataclass
class DurationPlan:
    action_setup_seconds: float = 0.0
    action_seconds: float = 0.0
    dialogue_seconds: float = 0.0
    reaction_seconds: float = 0.0
    silence_seconds: float = 0.0
    transition_buffer_seconds: float = 0.0
    total_seconds: float = 0.0
    calculation_notes: List[str] = field(default_factory=list)


@dataclass
class ClimaxKeyframe:
    source_state: str = "start"
    description: str = ""
    selection_reason: str = ""


def _coerce_number(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _string_list(value) -> List[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return []


def _coerce_field(raw, ftype):
    """把任意模型输出压到字段声明的类型上；未知字段由 _build 直接丢弃。"""
    origin = getattr(ftype, "__origin__", None)
    args = getattr(ftype, "__args__", ())
    if origin is Union and type(None) in args:
        if raw is None:
            return None
        ftype = args[0]
        origin = getattr(ftype, "__origin__", None)
        args = getattr(ftype, "__args__", ())
    if ftype is str:
        if raw is None:
            return ""
        return raw if isinstance(raw, str) else str(raw)
    if ftype is float:
        return _coerce_number(raw)
    if ftype is int:
        return int(_coerce_number(raw))
    if ftype is bool:
        return bool(raw)
    if origin is list:
        return _string_list(raw)
    if origin is dict:
        return raw if isinstance(raw, dict) else {}
    return raw


def _build(model, value, overrides: Optional[Dict] = None):
    """只取模型声明的字段构造数据类，宽容未知字段与错位类型。"""
    if not isinstance(value, dict):
        value = {}
    overrides = overrides or {}
    try:
        hints = get_type_hints(model)
    except Exception:
        hints = {}
    payload = {}
    for item in dataclass_fields(model):
        if not item.init:
            continue
        if item.name in overrides:
            payload[item.name] = overrides[item.name]
            continue
        ftype = hints.get(item.name, item.type)
        if isinstance(ftype, str):
            ftype = str
        payload[item.name] = _coerce_field(value.get(item.name), ftype)
    return model(**payload)


def _timed_events(value) -> List[TimedEvent]:
    items: List[TimedEvent] = []
    if not isinstance(value, list):
        return items
    for entry in value:
        if isinstance(entry, str):
            items.append(TimedEvent(at_seconds=0.0, description=entry))
        elif isinstance(entry, dict):
            items.append(TimedEvent(
                at_seconds=_coerce_number(entry.get("at_seconds", entry.get("start_seconds", entry.get("time")))),
                description=str(entry.get("description") or ""),
            ))
    return items


def _timeline_events(value) -> List[TimelineEvent]:
    items: List[TimelineEvent] = []
    if not isinstance(value, list):
        return items
    for entry in value:
        if isinstance(entry, str):
            items.append(TimelineEvent(start_seconds=0.0, end_seconds=0.0, description=entry))
        elif isinstance(entry, dict):
            items.append(TimelineEvent(
                start_seconds=_coerce_number(entry.get("start_seconds", entry.get("start"))),
                end_seconds=_coerce_number(entry.get("end_seconds", entry.get("end"))),
                description=str(entry.get("description") or ""),
            ))
    return items


def _shot_state(value) -> Optional[ShotState]:
    """宽容解析：模型偶尔把状态直接写成字符串，或把嵌套字段写成字符串。"""
    if not value:
        return None
    if not isinstance(value, dict):
        return ShotState(description=str(value))

    def mapping(key):
        raw = value.get(key) or {}
        return raw if isinstance(raw, dict) else {}

    return ShotState(
        description=str(value.get("description") or ""),
        character_positions=mapping("character_positions"),
        prop_states=mapping("prop_states"),
        gaze=mapping("gaze"),
        pose=mapping("pose"),
    )


@dataclass
class ShotSpec:
    id: str
    scene_id: str
    beat_id: str
    order: int
    display_id: str = ""
    narrative_purpose: str = ""
    source_node_ids: List[str] = field(default_factory=list)
    visible_character_ids: List[str] = field(default_factory=list)
    prop_ids: List[str] = field(default_factory=list)
    location_id: str = ""
    subjects: SubjectSpec = field(default_factory=SubjectSpec)
    composition: CompositionSpec = field(default_factory=CompositionSpec)
    timeline: List[TimelineEvent] = field(default_factory=list)
    negative_constraints: List[str] = field(default_factory=list)
    applied_rules: List[Dict] = field(default_factory=list)
    start_state: Optional[ShotState] = None
    development: List[TimedEvent] = field(default_factory=list)
    climax_state: Optional[ShotState] = None
    end_state: Optional[ShotState] = None
    dialogue: Optional[DialogueTrack] = None
    silence: Optional[SilencePlan] = None
    blocking: BlockingPlan = field(default_factory=BlockingPlan)
    camera: CameraPlan = field(default_factory=CameraPlan)
    lighting: LightingPlan = field(default_factory=LightingPlan)
    audio: AudioPlan = field(default_factory=AudioPlan)
    transition_in: Optional[TransitionPlan] = None
    transition_out: Optional[TransitionPlan] = None
    continuity: ContinuityContract = field(default_factory=ContinuityContract)
    duration: DurationPlan = field(default_factory=DurationPlan)
    keyframe: ClimaxKeyframe = field(default_factory=ClimaxKeyframe)
    status: str = "draft"
    revision: int = 1
    errors: List[str] = field(default_factory=list)
    reasoning: str = ""

    def to_dict(self) -> Dict:
        return asdict(self)

    def validate(self) -> List[str]:
        errors: List[str] = []
        previous_end = 0.0
        for index, event in enumerate(self.timeline):
            if event.start_seconds < previous_end:
                errors.append(f"timeline event {index}: overlap")
            elif event.start_seconds > previous_end:
                errors.append(f"timeline event {index}: gap")
            if event.end_seconds < event.start_seconds:
                errors.append(f"timeline event {index}: end before start")
            previous_end = event.end_seconds
        if self.timeline and abs(previous_end - self.duration.total_seconds) > 0.001:
            errors.append("timeline end must equal total duration")
        return errors

    @classmethod
    def from_dict(cls, data: Dict) -> "ShotSpec":
        def optional(model, key):
            value = data.get(key)
            return _build(model, value) if isinstance(value, dict) else None

        dialogue_raw = data.get("dialogue")
        if dialogue_raw:
            if not isinstance(dialogue_raw, dict):
                dialogue_raw = {}
            pauses_raw = dialogue_raw.get("pauses") or []
            pauses: List[float] = []
            if isinstance(pauses_raw, list):
                for item in pauses_raw:
                    if isinstance(item, (int, float)):
                        pauses.append(float(item))
                    elif isinstance(item, dict):
                        pauses.append(_coerce_number(item.get("at_seconds", item.get("time"))))
            dialogue = _build(DialogueTrack, dialogue_raw, overrides={"pauses": pauses})
        else:
            dialogue = None

        silence_raw = data.get("silence")
        if silence_raw:
            if not isinstance(silence_raw, dict):
                silence_raw = {}
            silence = _build(SilencePlan, silence_raw, overrides={
                "end_trigger": str(silence_raw.get("end_trigger") or silence_raw.get("ending_trigger") or ""),
            })
        else:
            silence = None

        duration_raw = data.get("duration") or {}
        if not isinstance(duration_raw, dict):
            duration_raw = {}

        return cls(
            id=data.get("id", ""), scene_id=data.get("scene_id", ""),
            beat_id=data.get("beat_id", ""), order=int(_coerce_number(data.get("order", 0))),
            display_id=str(data.get("display_id") or ""),
            narrative_purpose=str(data.get("narrative_purpose") or ""),
            source_node_ids=list(data.get("source_node_ids") or []),
            visible_character_ids=list(data.get("visible_character_ids") or []),
            prop_ids=list(data.get("prop_ids") or []), location_id=str(data.get("location_id") or ""),
            subjects=_build(SubjectSpec, data.get("subjects")),
            composition=_build(CompositionSpec, data.get("composition")),
            timeline=_timeline_events(data.get("timeline")),
            negative_constraints=_string_list(data.get("negative_constraints")),
            applied_rules=[item for item in data.get("applied_rules") or [] if isinstance(item, dict)],
            start_state=_shot_state(data.get("start_state")),
            development=_timed_events(data.get("development")),
            climax_state=_shot_state(data.get("climax_state")), end_state=_shot_state(data.get("end_state")),
            dialogue=dialogue, silence=silence,
            blocking=_build(BlockingPlan, data.get("blocking")),
            camera=_build(CameraPlan, data.get("camera")),
            lighting=_build(LightingPlan, data.get("lighting")),
            audio=_build(AudioPlan, data.get("audio")),
            transition_in=optional(TransitionPlan, "transition_in"), transition_out=optional(TransitionPlan, "transition_out"),
            continuity=_build(ContinuityContract, data.get("continuity")),
            duration=_build(DurationPlan, duration_raw),
            keyframe=_build(ClimaxKeyframe, data.get("keyframe")),
            status=data.get("status", "draft"), revision=int(_coerce_number(data.get("revision", 1))),
            errors=[str(item) for item in data.get("errors") or []],
            reasoning=str(data.get("reasoning") or ""),
        )


@dataclass
class ContinuityIssue:
    shot_id: str
    related_shot_id: str
    category: str = "continuity"
    message: str = ""


@dataclass
class EnrichedScenePlan:
    scene_id: str
    shots: List[ShotSpec] = field(default_factory=list)
    issues: List[ContinuityIssue] = field(default_factory=list)
    source_revision: int = 1
