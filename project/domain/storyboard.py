# -*- coding: utf-8 -*-
"""戏剧节拍与可审核粗分镜的领域模型。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from .models import StoryBible
from .script_structure import PreprocessResult


def format_display_id(scene_order: int, shot_order: int, suffix: str = "") -> str:
    """Return the stable, user-facing shot number (independent of internal IDs)."""
    clean_suffix = str(suffix or "").strip().upper()
    return f"S{int(scene_order):03d}-SH{int(shot_order):03d}{clean_suffix}"


@dataclass
class DramaticBeat:
    id: str
    order: int
    objective_character_id: Optional[str] = None
    objective: str = ""
    conflict: str = ""
    event: str = ""
    emotional_change: str = ""
    information_change: str = ""
    source_node_ids: List[str] = field(default_factory=list)


@dataclass
class CoarseShot:
    id: str
    beat_id: str
    order: int
    display_id: str = ""
    source_node_ids: List[str] = field(default_factory=list)
    narrative_purpose: str = ""
    visible_character_ids: List[str] = field(default_factory=list)
    primary_subject_ids: List[str] = field(default_factory=list)
    subject_focus: str = ""
    subject_priority: str = ""
    prop_ids: List[str] = field(default_factory=list)
    location_id: str = ""
    primary_action: str = ""
    shot_size: str = "中景"
    camera_angle: str = "平视"
    movement_candidate: str = "固定"
    composition_hint: str = ""
    performance_hint: str = ""
    background_color: str = ""
    visual_treatment: str = ""
    dialogue: Optional[str] = None
    speaker_id: Optional[str] = None
    silence_seconds: float = 0.0
    estimated_duration: float = 0.0

    def __post_init__(self) -> None:
        # Compatibility adapter for schema-2.0 shots created before subject fields existed.
        if not self.primary_subject_ids and self.visible_character_ids:
            self.primary_subject_ids = self.visible_character_ids[:1]
        if not self.primary_subject_ids and not self.subject_focus:
            self.subject_focus = self.primary_action


@dataclass
class ScenePlan:
    scene_id: str
    beats: List[DramaticBeat] = field(default_factory=list)
    shots: List[CoarseShot] = field(default_factory=list)
    schema_version: str = "2.0"
    status: str = "draft"
    revision: int = 1

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> "ScenePlan":
        return cls(
            scene_id=data.get("scene_id", ""),
            beats=[DramaticBeat(**item) for item in data.get("beats") or []],
            shots=[CoarseShot(**item) for item in data.get("shots") or []],
            schema_version=data.get("schema_version", "2.0"),
            status=data.get("status", "draft"),
            revision=int(data.get("revision", 1)),
        )

    def validate(self, preprocess: PreprocessResult, story_bible: StoryBible) -> List[str]:
        errors: List[str] = []
        scene = next((item for item in preprocess.scenes if item.id == self.scene_id), None)
        if scene is None:
            return [f"unknown scene: {self.scene_id}"]

        valid_nodes = set(scene.node_ids)
        valid_characters = {item.id for item in story_bible.characters}
        valid_props = {item.id for item in story_bible.props}
        valid_locations = {item.id for item in story_bible.locations}
        valid_beats = {item.id for item in self.beats}

        beat_orders = [item.order for item in self.beats]
        shot_orders = [item.order for item in self.shots]
        if len(beat_orders) != len(set(beat_orders)):
            errors.append("duplicate beat order")
        if len(shot_orders) != len(set(shot_orders)):
            errors.append("duplicate shot order")

        for beat in self.beats:
            if beat.objective_character_id and beat.objective_character_id not in valid_characters:
                errors.append(f"beat {beat.id}: unknown character {beat.objective_character_id}")
            for node_id in beat.source_node_ids:
                if node_id not in valid_nodes:
                    errors.append(f"beat {beat.id}: unknown source node {node_id}")

        covered = set()
        for shot in self.shots:
            if shot.beat_id not in valid_beats:
                errors.append(f"shot {shot.id}: unknown beat {shot.beat_id}")
            for node_id in shot.source_node_ids:
                if node_id not in valid_nodes:
                    errors.append(f"shot {shot.id}: unknown source node {node_id}")
                else:
                    covered.add(node_id)
            for character_id in shot.visible_character_ids:
                if character_id not in valid_characters:
                    errors.append(f"shot {shot.id}: unknown character {character_id}")
            for character_id in shot.primary_subject_ids:
                if character_id not in valid_characters:
                    errors.append(f"shot {shot.id}: unknown primary subject {character_id}")
                if character_id not in shot.visible_character_ids:
                    errors.append(f"shot {shot.id}: primary subject must be visible")
            if not shot.primary_subject_ids and not shot.subject_focus.strip():
                errors.append(f"shot {shot.id}: subject focus is required")
            for prop_id in shot.prop_ids:
                if prop_id not in valid_props:
                    errors.append(f"shot {shot.id}: unknown prop {prop_id}")
            if shot.location_id and shot.location_id not in valid_locations:
                errors.append(f"shot {shot.id}: unknown location {shot.location_id}")
            if shot.speaker_id:
                if shot.speaker_id not in valid_characters:
                    errors.append(f"shot {shot.id}: unknown speaker {shot.speaker_id}")
                if shot.speaker_id not in shot.visible_character_ids:
                    errors.append(f"shot {shot.id}: speaker must be visible")
            if shot.dialogue and not shot.speaker_id:
                errors.append(f"shot {shot.id}: dialogue requires one speaker")

        missing = sorted(valid_nodes - covered)
        if missing:
            errors.append("uncovered source nodes: " + ", ".join(missing))
        return errors
