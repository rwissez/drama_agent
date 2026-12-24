# -*- coding: utf-8 -*-
"""视觉细化领域模型与边界规则。"""

from domain.models import (
    CharacterProfile,
    LocationProfile,
    PropProfile,
    StoryBible,
)
from preprocessing.parser import preprocess_script

from elaboration import (
    ELABORATION_KINDS,
    BoundaryIssue,
    ElaborationItem,
    ElaborationPlan,
    build_elaboration_prompt,
    validate_elaboration,
)


SCRIPT = """1-1 温室 [夜] [内]
△阿青握住旧电话。
阿青：我知道了。
"""


def _context():
    preprocess = preprocess_script(SCRIPT)
    scene = preprocess.scenes[0]
    action, dialogue = [
        node for node in preprocess.nodes if node.node_type in {"action", "dialogue"}
    ]
    bible = StoryBible(
        characters=[CharacterProfile(id="char-a", name="阿青")],
        locations=[LocationProfile(id="loc-greenhouse", name="温室")],
        props=[PropProfile(id="prop-phone", name="旧电话")],
        immutable_facts=["阿青知道电话中的内容"],
    )
    return preprocess, scene, action, dialogue, bible


def _item(**changes):
    _, _, action, _, _ = _context()
    data = {
        "id": "el-1",
        "kind": "silent_hold",
        "source_node_ids": [action.id],
        "character_ids": ["char-a"],
        "location_ids": ["loc-greenhouse"],
        "prop_ids": ["prop-phone"],
        "source_basis": "阿青握住旧电话。",
        "expansion_reason": "保留阿青犹豫的表演空间。",
        "visual_action": "阿青握住旧电话，停顿并缓慢呼吸。",
        "dialogue": "",
        "estimated_duration": 4,
    }
    data.update(changes)
    return ElaborationItem(**data)


def test_json_round_trip_keeps_elaboration_contract():
    """删除 JSON 字段、嵌套项往返或边界问题字段时会失败。"""
    _, scene, _, _, _ = _context()
    plan = ElaborationPlan(
        scene_id=scene.id,
        mode="standard",
        target_duration=12,
        status="draft",
        revision=3,
        items=[_item()],
    )
    restored = ElaborationPlan.from_dict(plan.to_dict())
    assert restored == plan

    issue = BoundaryIssue(
        code="unknown_visual_fact",
        message="视觉动作缺少原文依据",
        item_id="el-1",
        field="visual_action",
    )
    assert BoundaryIssue.from_dict(issue.to_dict()) == issue


def test_exposes_exactly_eight_supported_elaboration_kinds():
    """移除或意外接受一种视觉细化类型时会失败。"""
    assert set(ELABORATION_KINDS) == {
        "flashback", "establishing", "reaction", "negative_space", "insert",
        "performance_bridge", "silent_hold", "alternate_angle",
    }


def test_rejects_new_dialogue_and_unknown_facts():
    """删掉对白或未知事实门禁时会让新剧情进入细化结果。"""
    preprocess, scene, action, _, bible = _context()
    plan = ElaborationPlan(scene_id=scene.id, items=[
        _item(
            kind="flashback",
            source_node_ids=[action.id],
            source_basis="原文没有这件事",
            visual_action="新人物开枪。",
            dialogue="新增台词",
        )
    ])
    issues = validate_elaboration(plan, preprocess, bible)
    assert {issue.code for issue in issues} >= {
        "dialogue_not_in_source", "unknown_visual_fact"
    }


def test_rejects_unknown_source_entity_and_invalid_duration():
    """去掉真实来源、实体或正时长校验时会失败。"""
    preprocess, scene, action, _, bible = _context()
    plan = ElaborationPlan(scene_id=scene.id, target_duration=5, items=[
        _item(
            source_node_ids=[action.id, "node-missing"],
            character_ids=["char-a", "char-missing"],
            estimated_duration=0,
        ),
        _item(id="el-2", estimated_duration=6),
    ])
    codes = {issue.code for issue in validate_elaboration(plan, preprocess, bible)}
    assert {"unknown_source_node", "unknown_entity", "invalid_duration", "duration_exceeds_target"} <= codes


def test_accepts_silent_reaction_insert_and_supported_flashback():
    """将合规的无对白表现细化误判为扩展剧情时会失败。"""
    preprocess, scene, action, dialogue, bible = _context()
    plan = ElaborationPlan(scene_id=scene.id, target_duration=12, items=[
        _item(kind="silent_hold", estimated_duration=3),
        _item(
            id="el-2",
            kind="reaction",
            source_node_ids=[dialogue.id],
            source_basis="阿青：我知道了。",
            visual_action="阿青听完电话内容后垂下目光。",
            prop_ids=[],
            estimated_duration=2,
        ),
        _item(
            id="el-3",
            kind="insert",
            visual_action="旧电话听筒在阿青掌心轻微晃动。",
            estimated_duration=2,
        ),
        _item(
            id="el-4",
            kind="flashback",
            source_basis="阿青知道电话中的内容",
            visual_action="画面短暂回切到电话听筒的特写。",
            estimated_duration=2,
        ),
    ])
    assert validate_elaboration(plan, preprocess, bible) == []


def test_prompt_constrains_model_to_source_and_json_output():
    """移除原文、实体清单或 JSON 约束时会让模型缺少可执行边界。"""
    _, scene, action, _, bible = _context()
    prompt = build_elaboration_prompt(scene, [action], bible, "standard", 12)
    assert "只扩展表现，不扩展剧情" in prompt
    assert action.id in prompt and action.raw_text in prompt
    assert "char-a" in prompt and "loc-greenhouse" in prompt and "prop-phone" in prompt
    assert "合法 JSON" in prompt
