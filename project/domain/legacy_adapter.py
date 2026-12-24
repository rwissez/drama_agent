# -*- coding: utf-8 -*-
"""把现有分析 JSON 适配为 v2 三层记忆模型。"""
from __future__ import annotations

import hashlib
import re
from typing import Dict, Iterable, List

from .models import (
    AppearanceProfile,
    CharacterProfile,
    LocationProfile,
    PropProfile,
    Relationship,
    SchemaMeta,
    ScriptClassification,
    StoryBible,
)
from .art_direction import default_art_directions


def _slug(value: str, prefix: str) -> str:
    value = (value or "").strip().lower()
    ascii_part = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    if ascii_part:
        return f"{prefix}-{ascii_part}"
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{digest}"


def _unique_id(name: str, prefix: str, used: set) -> str:
    base = _slug(name, prefix)
    candidate = base
    index = 2
    while candidate in used:
        candidate = f"{base}-{index}"
        index += 1
    used.add(candidate)
    return candidate


def _split_traits(value: str) -> List[str]:
    return [item.strip() for item in re.split(r"[、，,;/；]", value or "") if item.strip()]


def _build_relationships(characters: List[CharacterProfile], source_rows: Iterable[Dict]) -> List[Relationship]:
    by_name = {item.name: item.id for item in characters}
    relationships: List[Relationship] = []
    seen = set()
    for row in source_rows:
        source_id = by_name.get((row.get("name") or "").strip())
        description = (row.get("relationship") or "").strip()
        if not source_id or not description or description == "无":
            continue
        matched_target = next((name for name in by_name if name != row.get("name") and name in description), "")
        target_id = by_name.get(matched_target, "")
        key = (source_id, target_id, description)
        if key in seen:
            continue
        seen.add(key)
        relationships.append(
            Relationship(
                source_character_id=source_id,
                target_character_id=target_id,
                relation_type="旧分析关系",
                public_description=description,
            )
        )
    return relationships


def story_bible_from_legacy(analysis: Dict, mode: str, source_text: str = "") -> StoryBible:
    """转换旧版分析结果；不执行任何 LLM 或 I/O。"""
    analysis = analysis or {}
    genre = analysis.get("genre") or {}
    used_ids = set()

    characters: List[CharacterProfile] = []
    source_characters = analysis.get("characters") or []
    for row in source_characters:
        name = (row.get("name") or "未命名角色").strip()
        characters.append(
            CharacterProfile(
                id=_unique_id(name, "char", used_ids),
                name=name,
                identity=row.get("role", ""),
                personality=_split_traits(row.get("personality", "")),
                appearance=AppearanceProfile(summary=row.get("appearance", "")),
                base_costume=str(row.get("costume") or "").strip(),
                history=[],
                core_desire="",
                dramatic_function=row.get("role", ""),
                arc=row.get("arc", ""),
            )
        )

    locations: List[LocationProfile] = []
    props: List[PropProfile] = []
    location_names = set()
    prop_names = set()
    summaries = []
    for scene in analysis.get("scenes") or []:
        location = (scene.get("location") or "").strip()
        if location and location not in location_names:
            location_names.add(location)
            locations.append(LocationProfile(id=_unique_id(location, "loc", used_ids), name=location))
        summary = (scene.get("summary") or "").strip()
        if summary:
            summaries.append(summary)
        for prop_name in scene.get("props") or []:
            prop_name = str(prop_name).strip()
            if prop_name and prop_name not in prop_names:
                prop_names.add(prop_name)
                props.append(PropProfile(id=_unique_id(prop_name, "prop", used_ids), name=prop_name))

    genre_name = (genre.get("name") or "未识别").strip()
    primary_type = "话剧电影化" if mode == "stage" else "连续剧电影化"
    strategy = "stage_to_cinematic_v1" if mode == "stage" else "series_cinematic_v1"
    source_hash = hashlib.sha256((source_text or "").encode("utf-8")).hexdigest()
    bible = StoryBible(
        meta=SchemaMeta(source_hash=source_hash),
        title=analysis.get("title", ""),
        synopsis=str(analysis.get("synopsis") or "").strip() or "；".join(summaries),
        tone=genre.get("style_advice", ""),
        classification=ScriptClassification(
            primary_type=primary_type,
            genre=[genre_name] if genre_name else [],
            format="AI短剧",
            evidence=[genre.get("basis", "")] if genre.get("basis") else [],
            confidence=0.65,
            director_strategy_id=strategy,
        ),
        characters=characters,
        relationships=_build_relationships(characters, source_characters),
        locations=locations,
        props=props,
    )
    bible.art_direction_options = default_art_directions(bible.classification, mode)
    return bible
