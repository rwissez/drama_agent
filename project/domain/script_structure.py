# -*- coding: utf-8 -*-
"""程序切片阶段的数据结构。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional


@dataclass
class SourceNode:
    id: str
    order: int
    node_type: str
    raw_text: str
    text: str
    source_start: int
    source_end: int
    parser_confidence: float
    speaker: Optional[str] = None
    emotion: Optional[str] = None
    character_names: List[str] = field(default_factory=list)


@dataclass
class SceneUnitCandidate:
    id: str
    order: int
    heading: str = ""
    location: str = ""
    time_label: str = ""
    interior_exterior: str = ""
    source_start: int = 0
    source_end: int = 0
    node_ids: List[str] = field(default_factory=list)


@dataclass
class PreprocessResult:
    schema_version: str = "2.0"
    source_hash: str = ""
    normalized_text: str = ""
    nodes: List[SourceNode] = field(default_factory=list)
    scenes: List[SceneUnitCandidate] = field(default_factory=list)
    coverage_ratio: float = 0.0
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> "PreprocessResult":
        data = data or {}
        return cls(
            schema_version=data.get("schema_version", "2.0"),
            source_hash=data.get("source_hash", ""),
            normalized_text=data.get("normalized_text", ""),
            nodes=[SourceNode(**item) for item in data.get("nodes") or []],
            scenes=[SceneUnitCandidate(**item) for item in data.get("scenes") or []],
            coverage_ratio=float(data.get("coverage_ratio", 0.0)),
            warnings=list(data.get("warnings") or []),
        )
