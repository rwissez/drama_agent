# -*- coding: utf-8 -*-
"""三层记忆的版本化领域模型。

本模块只依赖 Python 标准库，不包含 LLM、文件或 Web I/O。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class SchemaMeta:
    schema_version: str = "2.0"
    created_at: str = ""
    updated_at: str = ""
    source_hash: str = ""


@dataclass
class TypeCandidate:
    name: str = ""
    confidence: float = 0.0


@dataclass
class ScriptClassification:
    primary_type: str = ""
    genre: List[str] = field(default_factory=list)
    format: str = "AI短剧"
    evidence: List[str] = field(default_factory=list)
    confidence: float = 0.0
    alternate_types: List[TypeCandidate] = field(default_factory=list)
    director_strategy_id: str = ""


@dataclass
class AppearanceProfile:
    summary: str = ""
    hair: str = ""
    eyes: str = ""
    body: str = ""
    distinctive_features: List[str] = field(default_factory=list)


@dataclass
class CharacterProfile:
    id: str = ""
    name: str = ""
    aliases: List[str] = field(default_factory=list)
    identity: str = ""
    age: str = ""
    gender: str = ""
    personality: List[str] = field(default_factory=list)
    appearance: AppearanceProfile = field(default_factory=AppearanceProfile)
    base_costume: str = ""
    history: List[str] = field(default_factory=list)
    core_desire: str = ""
    dramatic_function: str = ""
    arc: str = ""


@dataclass
class Relationship:
    source_character_id: str = ""
    target_character_id: str = ""
    relation_type: str = ""
    public_description: str = ""
    hidden_tension: str = ""


@dataclass
class LocationProfile:
    id: str = ""
    name: str = ""
    aliases: List[str] = field(default_factory=list)
    stable_visual_description: str = ""


@dataclass
class PropProfile:
    id: str = ""
    name: str = ""
    aliases: List[str] = field(default_factory=list)
    stable_visual_description: str = ""


@dataclass
class ArtDirectionOption:
    id: str = ""
    name: str = ""
    description: str = ""
    rationale: str = ""
    positive_prompt: str = ""
    negative_prompt: str = ""
    palette: List[str] = field(default_factory=list)
    lighting_style: str = ""
    texture_and_medium: str = ""
    camera_language: str = ""


@dataclass
class KnowledgePackRef:
    id: str = ""
    version: str = ""
    enabled: bool = True


@dataclass
class StoryBible:
    meta: SchemaMeta = field(default_factory=SchemaMeta)
    title: str = ""
    logline: str = ""
    synopsis: str = ""
    tone: str = ""
    themes: List[str] = field(default_factory=list)
    classification: ScriptClassification = field(default_factory=ScriptClassification)
    world: Dict[str, Any] = field(default_factory=dict)
    characters: List[CharacterProfile] = field(default_factory=list)
    relationships: List[Relationship] = field(default_factory=list)
    locations: List[LocationProfile] = field(default_factory=list)
    props: List[PropProfile] = field(default_factory=list)
    immutable_facts: List[str] = field(default_factory=list)
    art_direction_options: List[ArtDirectionOption] = field(default_factory=list)
    selected_art_direction_id: Optional[str] = None
    knowledge_pack_refs: List[KnowledgePackRef] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "StoryBible":
        data = data or {}
        classification_data = data.get("classification") or {}
        classification = ScriptClassification(
            primary_type=classification_data.get("primary_type", ""),
            genre=list(classification_data.get("genre") or []),
            format=classification_data.get("format", "AI短剧"),
            evidence=list(classification_data.get("evidence") or []),
            confidence=float(classification_data.get("confidence", 0.0)),
            alternate_types=[TypeCandidate(**item) for item in classification_data.get("alternate_types") or []],
            director_strategy_id=classification_data.get("director_strategy_id", ""),
        )
        characters = []
        for item in data.get("characters") or []:
            item = dict(item)
            item["appearance"] = AppearanceProfile(**(item.get("appearance") or {}))
            characters.append(CharacterProfile(**item))
        return cls(
            meta=SchemaMeta(**(data.get("meta") or {})),
            title=data.get("title", ""),
            logline=data.get("logline", ""),
            synopsis=data.get("synopsis", ""),
            tone=data.get("tone", ""),
            themes=list(data.get("themes") or []),
            classification=classification,
            world=dict(data.get("world") or {}),
            characters=characters,
            relationships=[Relationship(**item) for item in data.get("relationships") or []],
            locations=[LocationProfile(**item) for item in data.get("locations") or []],
            props=[PropProfile(**item) for item in data.get("props") or []],
            immutable_facts=list(data.get("immutable_facts") or []),
            art_direction_options=[ArtDirectionOption(**item) for item in data.get("art_direction_options") or []],
            selected_art_direction_id=data.get("selected_art_direction_id"),
            knowledge_pack_refs=[KnowledgePackRef(**item) for item in data.get("knowledge_pack_refs") or []],
        )

    def validate(self) -> List[str]:
        errors: List[str] = []
        if not 0.0 <= self.classification.confidence <= 1.0:
            errors.append("classification.confidence must be between 0 and 1")

        entity_ids = [item.id for item in self.characters + self.locations + self.props if item.id]
        duplicate_ids = sorted({item_id for item_id in entity_ids if entity_ids.count(item_id) > 1})
        if duplicate_ids:
            errors.append("duplicate entity ids: " + ", ".join(duplicate_ids))

        option_ids = [item.id for item in self.art_direction_options]
        if option_ids and not 3 <= len(option_ids) <= 4:
            errors.append("art_direction_options must contain 3-4 items")
        if len(option_ids) != len(set(option_ids)):
            errors.append("duplicate art direction ids")
        if self.selected_art_direction_id and self.selected_art_direction_id not in option_ids:
            errors.append("selected_art_direction_id must reference an available option")
        return errors
