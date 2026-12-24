# -*- coding: utf-8 -*-
"""按 LLM 阶段解析和合并项目规则包。"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Dict, List


ALL_STAGES = (
    "macro_analysis",
    "scene_beats",
    "coarse_storyboard",
    "storyboard_review",
    "storyboard_rewrite",
    "shot_enrichment",
    "prompt_compile",
)


class KnowledgeRuleConflict(ValueError):
    """同优先级规则对同一决策给出不同值。"""


@dataclass(frozen=True)
class ResolvedRules:
    stage: str
    prompt_text: str
    audit: List[Dict]
    negative_constraints: List[str]


def _as_lines(value) -> List[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    return [str(item).strip() for item in (value or []) if str(item).strip()]


def _content_hash(item: Dict) -> str:
    relevant = {
        key: item.get(key)
        for key in (
            "content",
            "hard_rules",
            "examples",
            "negative_examples",
            "output_constraints",
            "negative_constraints",
            "conflict_keys",
        )
    }
    raw = json.dumps(relevant, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _raise_on_equal_priority_conflicts(items: List[Dict]) -> None:
    seen = {}
    for item in items:
        priority = int(item.get("priority", 0))
        for key, value in dict(item.get("conflict_keys") or {}).items():
            marker = (priority, str(key))
            if marker in seen and seen[marker][0] != value:
                previous = seen[marker][1]
                raise KnowledgeRuleConflict(
                    f"knowledge rule conflict for {key}: {previous} vs {item.get('id')}"
                )
            seen[marker] = (value, item.get("id"))


def _format_prompt(items: List[Dict]) -> str:
    blocks = []
    for item in items:
        lines = [f"## {item.get('name') or item.get('id')}"]
        hard_rules = _as_lines(item.get("hard_rules"))
        if hard_rules:
            lines.append("硬规则：")
            lines.extend(f"- {rule}" for rule in hard_rules)
        output_constraints = _as_lines(item.get("output_constraints"))
        if output_constraints:
            lines.append("输出约束：")
            lines.extend(f"- {rule}" for rule in output_constraints)
        examples = _as_lines(item.get("examples"))
        if examples:
            lines.append("正例：")
            lines.extend(f"- {example}" for example in examples)
        negative_examples = _as_lines(item.get("negative_examples"))
        if negative_examples:
            lines.append("反例：")
            lines.extend(f"- {example}" for example in negative_examples)
        content = str(item.get("content") or "").strip()
        if content:
            lines.append("补充说明：")
            lines.append(content)
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _unique_constraints(items: List[Dict]) -> List[str]:
    result = []
    for item in items:
        for constraint in _as_lines(item.get("negative_constraints")):
            if constraint not in result:
                result.append(constraint)
    return result


def resolve_stage_rules(packs, selection, stage) -> ResolvedRules:
    """返回选中且适用于 ``stage`` 的确定性规则上下文。"""
    if stage not in ALL_STAGES:
        raise ValueError(f"unknown knowledge rule stage: {stage}")
    enabled_by_id = {
        str(item.get("id")): item
        for item in (packs or [])
        if item.get("id") and item.get("enabled", True)
    }
    selected = []
    for pack_id in (selection or {}).get("pack_ids") or []:
        item = enabled_by_id.get(str(pack_id))
        if item is not None and item not in selected:
            selected.append(item)
    selection_order = {id(item): index for index, item in enumerate(selected)}
    applicable = [
        item
        for item in selected
        if stage in (item.get("applies_to") or ALL_STAGES)
    ]
    applicable.sort(
        key=lambda item: (-int(item.get("priority", 0)), selection_order[id(item)])
    )
    _raise_on_equal_priority_conflicts(applicable)
    audit = [
        {
            "id": str(item.get("id")),
            "name": str(item.get("name") or item.get("id")),
            "priority": int(item.get("priority", 0)),
            "content_hash": _content_hash(item),
        }
        for item in applicable
    ]
    return ResolvedRules(
        stage=stage,
        prompt_text=_format_prompt(applicable),
        audit=audit,
        negative_constraints=_unique_constraints(applicable),
    )
