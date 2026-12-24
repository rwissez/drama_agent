# -*- coding: utf-8 -*-
"""受原剧本约束的视觉细化领域模型与确定性边界校验。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field as dataclass_field
from numbers import Real
import re
from typing import Any, Dict, Iterable, List, Sequence


# 模型输出只可从这八种表现手段中选择。名称保持为稳定 API 值，展示层可自行翻译。
ELABORATION_KINDS = (
    "flashback",
    "establishing",
    "reaction",
    "negative_space",
    "insert",
    "performance_bridge",
    "silent_hold",
    "alternate_angle",
)
VALID_ELABORATION_KINDS = ELABORATION_KINDS

# 兼容模型常见的同义标签，但在序列化时仍保留用户提交的原值，方便审核定位。
_KIND_ALIASES = {
    "establishing_shot": "establishing",
    "reaction_insert": "reaction",
    "silent_reaction": "reaction",
    "prop_insert": "insert",
    "action_detail": "performance_bridge",
    "action_extension": "performance_bridge",
    "transition": "performance_bridge",
    "montage": "alternate_angle",
}


@dataclass
class BoundaryIssue:
    code: str
    message: str
    item_id: str = ""
    field: str = ""
    details: Dict[str, Any] = dataclass_field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "BoundaryIssue":
        data = data or {}
        return cls(
            code=str(data.get("code") or ""),
            message=str(data.get("message") or ""),
            item_id=str(data.get("item_id") or ""),
            field=str(data.get("field") or ""),
            details=dict(data.get("details") or {}),
        )


@dataclass
class ElaborationItem:
    id: str = ""
    kind: str = "silent_hold"
    source_node_ids: List[str] = dataclass_field(default_factory=list)
    character_ids: List[str] = dataclass_field(default_factory=list)
    location_ids: List[str] = dataclass_field(default_factory=list)
    prop_ids: List[str] = dataclass_field(default_factory=list)
    source_basis: str = ""
    expansion_reason: str = ""
    visual_action: str = ""
    dialogue: str = ""
    estimated_duration: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "ElaborationItem":
        data = data or {}
        return cls(
            id=str(data.get("id") or ""),
            kind=str(data.get("kind") or "silent_hold"),
            source_node_ids=[str(value) for value in data.get("source_node_ids") or []],
            character_ids=[str(value) for value in data.get("character_ids") or []],
            location_ids=[str(value) for value in data.get("location_ids") or []],
            prop_ids=[str(value) for value in data.get("prop_ids") or []],
            source_basis=str(data.get("source_basis") or ""),
            expansion_reason=str(data.get("expansion_reason") or ""),
            visual_action=str(data.get("visual_action") or ""),
            dialogue=str(data.get("dialogue") or ""),
            estimated_duration=_number(data.get("estimated_duration"), 0.0),
        )


@dataclass
class ElaborationPlan:
    scene_id: str = ""
    mode: str = "standard"
    target_duration: float = 0.0
    status: str = "draft"
    revision: int = 1
    items: List[ElaborationItem] = dataclass_field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "ElaborationPlan":
        data = data or {}
        return cls(
            scene_id=str(data.get("scene_id") or ""),
            mode=str(data.get("mode") or "standard"),
            target_duration=_number(data.get("target_duration"), 0.0),
            status=str(data.get("status") or "draft"),
            revision=int(_number(data.get("revision"), 1)),
            items=[ElaborationItem.from_dict(item) for item in data.get("items") or []],
        )


def _number(value: Any, default: float) -> float:
    if isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _compact(text: Any) -> str:
    """比较原文片段时忽略空白和中英文常见标点。"""
    return re.sub(r"[\s，。！？、；：,.!?;:'\"“”‘’（）()\[\]【】]", "", str(text or ""))


def _issue(code: str, message: str, item: ElaborationItem | None = None, field: str = "", **details: Any) -> BoundaryIssue:
    return BoundaryIssue(code=code, message=message, item_id=item.id if item else "", field=field, details=details)


def _entity_ids(bible: Any) -> Dict[str, set[str]]:
    return {
        "character_ids": {str(item.id) for item in getattr(bible, "characters", []) if getattr(item, "id", "")},
        "location_ids": {str(item.id) for item in getattr(bible, "locations", []) if getattr(item, "id", "")},
        "prop_ids": {str(item.id) for item in getattr(bible, "props", []) if getattr(item, "id", "")},
    }


def _facts(bible: Any) -> List[str]:
    facts = [str(value) for value in getattr(bible, "immutable_facts", []) if str(value).strip()]
    for character in getattr(bible, "characters", []):
        facts.extend(str(value) for value in getattr(character, "history", []) if str(value).strip())
    return facts


def _source_basis_is_known(basis: str, source_texts: Iterable[str], bible: Any) -> bool:
    compact_basis = _compact(basis)
    if not compact_basis:
        return False
    for text in list(source_texts) + _facts(bible):
        compact_text = _compact(text)
        if compact_basis and (compact_basis in compact_text or compact_text in compact_basis):
            return True
    return False


def _unknown_explicit_entity(visual_action: str, source_texts: Iterable[str], bible: Any) -> bool:
    """只识别可客观判断的“新实体”声明，不猜测动作是否合乎剧情。"""
    action = _compact(visual_action)
    source = _compact(" ".join(source_texts))
    facts = _compact(" ".join(_facts(bible)))
    explicit_new_terms = ("新人物", "新角色", "陌生人物", "另一个人", "未知人物")
    return any(term in action and term not in source and term not in facts for term in explicit_new_terms)


def _valid_kind(kind: str) -> bool:
    return kind in ELABORATION_KINDS or _KIND_ALIASES.get(kind) in ELABORATION_KINDS


def validate_elaboration(plan: ElaborationPlan, preprocess: Any, bible: Any) -> List[BoundaryIssue]:
    """返回所有确定性边界问题，不对表演效果或叙事质量作主观推断。"""
    issues: List[BoundaryIssue] = []
    scenes = {str(scene.id): scene for scene in getattr(preprocess, "scenes", [])}
    nodes = {str(node.id): node for node in getattr(preprocess, "nodes", [])}
    scene = scenes.get(str(plan.scene_id))
    if scene is None:
        issues.append(_issue("unknown_scene", "scene_id 必须引用真实场次", field="scene_id", scene_id=plan.scene_id))
        scene_node_ids: set[str] = set()
    else:
        scene_node_ids = {str(node_id) for node_id in getattr(scene, "node_ids", [])}

    entity_ids = _entity_ids(bible)
    used_item_ids: set[str] = set()
    total_duration = 0.0
    all_source_texts = [str(getattr(node, "raw_text", "") or getattr(node, "text", "")) for node in nodes.values()]

    for item in plan.items:
        if not item.id:
            issues.append(_issue("missing_item_id", "细化项必须有 ID", item, "id"))
        elif item.id in used_item_ids:
            issues.append(_issue("duplicate_item_id", "细化项 ID 不可重复", item, "id", item_id=item.id))
        used_item_ids.add(item.id)

        if not _valid_kind(item.kind):
            issues.append(_issue("invalid_kind", "kind 必须是支持的视觉细化类型", item, "kind", kind=item.kind))

        if not item.source_node_ids:
            issues.append(_issue("missing_source_node", "细化项必须引用原文节点", item, "source_node_ids"))
        referenced_nodes = []
        for node_id in item.source_node_ids:
            node = nodes.get(str(node_id))
            if node is None:
                issues.append(_issue("unknown_source_node", "source_node_ids 必须引用真实原文节点", item, "source_node_ids", node_id=node_id))
                continue
            if scene is not None and str(node_id) not in scene_node_ids:
                issues.append(_issue("source_node_outside_scene", "原文节点必须属于当前场次", item, "source_node_ids", node_id=node_id))
            referenced_nodes.append(node)

        source_texts = [str(getattr(node, "raw_text", "") or getattr(node, "text", "")) for node in referenced_nodes]
        for field_name, valid_ids in entity_ids.items():
            for entity_id in getattr(item, field_name):
                if str(entity_id) not in valid_ids:
                    issues.append(_issue("unknown_entity", f"{field_name} 必须引用已有实体 ID", item, field_name, entity_id=entity_id))

        if not isinstance(item.estimated_duration, Real) or isinstance(item.estimated_duration, bool) or item.estimated_duration <= 0:
            issues.append(_issue("invalid_duration", "estimated_duration 必须为正数", item, "estimated_duration"))
        else:
            total_duration += float(item.estimated_duration)

        if not str(item.visual_action or "").strip():
            issues.append(_issue("missing_visual_action", "visual_action 不可为空", item, "visual_action"))

        # 可验证的依据：引用节点的原文、角色既有历史或确认事实；不做语义事实判断。
        if not _source_basis_is_known(item.source_basis, source_texts or all_source_texts, bible):
            issues.append(_issue("unknown_visual_fact", "source_basis 未在原文或已确认事实中找到依据", item, "source_basis"))
        elif _unknown_explicit_entity(item.visual_action, source_texts or all_source_texts, bible):
            issues.append(_issue("unknown_visual_fact", "visual_action 引入原文和既有事实中不存在的新实体", item, "visual_action"))

        if str(item.dialogue or "").strip():
            dialogue_sources = [
                str(getattr(node, "text", "") or getattr(node, "raw_text", ""))
                for node in referenced_nodes
                if getattr(node, "node_type", "") == "dialogue"
            ]
            dialogue = _compact(item.dialogue)
            if not dialogue or not any(dialogue in _compact(source) for source in dialogue_sources):
                issues.append(_issue("dialogue_not_in_source", "dialogue 必须逐字来自引用的原文对白", item, "dialogue"))

    if plan.target_duration:
        if not isinstance(plan.target_duration, Real) or isinstance(plan.target_duration, bool) or plan.target_duration < 0:
            issues.append(_issue("invalid_target_duration", "target_duration 必须为非负数", field="target_duration"))
        elif total_duration > float(plan.target_duration):
            issues.append(_issue("duration_exceeds_target", "细化项总时长不可超过目标时长", field="target_duration", total_duration=total_duration))
    return issues


def _entity_lines(bible: Any, attribute: str) -> str:
    rows = []
    for item in getattr(bible, attribute, []):
        item_id = str(getattr(item, "id", "") or "")
        name = str(getattr(item, "name", "") or "")
        if item_id:
            rows.append(f"- {item_id}: {name}")
    return "\n".join(rows) or "- （无）"


def build_elaboration_prompt(scene: Any, nodes: Sequence[Any], bible: Any, mode: str, target_duration: float) -> str:
    """构建供模型生成草稿的系统提示；边界仍须由 ``validate_elaboration`` 复核。"""
    source_lines = []
    for node in nodes:
        node_id = str(getattr(node, "id", "") or "")
        text = str(getattr(node, "raw_text", "") or getattr(node, "text", "") or "")
        source_lines.append(f"- {node_id}: {text}")
    facts = _facts(bible)
    source_block = "\n".join(source_lines) or "- （无）"
    return f"""你是剧本视觉细化助手。只扩展表现，不扩展剧情。

任务：为场次 {getattr(scene, 'id', '')} 生成视觉细化草稿；模式为 {mode}，目标时长为 {target_duration} 秒。

硬性边界：
1. 不新增人物、关系、事件结果、事实或对白。
2. 每项必须引用下方真实 source_node_ids；source_basis 必须可在原文或已确认事实中复核。
3. character_ids、location_ids、prop_ids 只能使用下方列出的已有实体 ID。
4. dialogue 仅可逐字复用被引用节点里的原文对白；无对白时使用空字符串。
5. kind 只能是：{', '.join(ELABORATION_KINDS)}；estimated_duration 必须为正数，所有项目合计不超过目标时长。
6. 只输出合法 JSON，不要 Markdown 或额外说明。

场次原文节点：
{source_block}

角色：
{_entity_lines(bible, 'characters')}
地点：
{_entity_lines(bible, 'locations')}
道具：
{_entity_lines(bible, 'props')}
已确认事实：
{chr(10).join('- ' + item for item in facts) or '- （无）'}

返回合法 JSON：
{{
  "scene_id": "{getattr(scene, 'id', '')}",
  "mode": "{mode}",
  "target_duration": {target_duration},
  "items": [
    {{
      "id": "el-1", "kind": "silent_hold", "source_node_ids": ["node-id"],
      "character_ids": [], "location_ids": [], "prop_ids": [],
      "source_basis": "原文或已确认事实的可核对片段",
      "expansion_reason": "只说明表现层目的", "visual_action": "可见动作",
      "dialogue": "", "estimated_duration": 2
    }}
  ]
}}"""
