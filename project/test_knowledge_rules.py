# -*- coding: utf-8 -*-
import sys
import json
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from knowledge_rules import KnowledgeRuleConflict, resolve_stage_rules


def check(value, label):
    if not value:
        raise AssertionError(label)
    print(f"[通过] {label}")


def test_rules_are_stage_scoped_and_ordered():
    packs = [
        {
            "id": "low",
            "name": "低优先级",
            "enabled": True,
            "priority": 10,
            "applies_to": ["coarse_storyboard"],
            "hard_rules": ["低规则"],
        },
        {
            "id": "high",
            "name": "高优先级",
            "enabled": True,
            "priority": 100,
            "applies_to": ["coarse_storyboard"],
            "hard_rules": ["高规则"],
        },
        {
            "id": "other",
            "name": "其他阶段",
            "enabled": True,
            "priority": 999,
            "applies_to": ["macro_analysis"],
            "hard_rules": ["不应出现"],
        },
    ]
    result = resolve_stage_rules(
        packs,
        {"mode": "parallel", "pack_ids": ["low", "high", "other"]},
        "coarse_storyboard",
    )
    check(result.prompt_text.index("高规则") < result.prompt_text.index("低规则"), "规则按优先级排序")
    check("不应出现" not in result.prompt_text, "无关阶段规则不注入")
    check([item["id"] for item in result.audit] == ["high", "low"], "审计顺序与实际注入一致")


def test_legacy_content_is_supported():
    result = resolve_stage_rules(
        [{"id": "legacy", "name": "旧规则", "enabled": True, "content": "只保留可见动作"}],
        {"mode": "single", "pack_ids": ["legacy"]},
        "shot_enrichment",
    )
    check("只保留可见动作" in result.prompt_text, "旧版纯文本规则继续生效")


def test_constraints_are_deduplicated():
    result = resolve_stage_rules(
        [
            {
                "id": "a",
                "name": "A",
                "enabled": True,
                "applies_to": ["prompt_compile"],
                "negative_constraints": ["人物漂移", "字幕"],
            },
            {
                "id": "b",
                "name": "B",
                "enabled": True,
                "applies_to": ["prompt_compile"],
                "negative_constraints": ["字幕", "道具消失"],
            },
        ],
        {"mode": "parallel", "pack_ids": ["a", "b"]},
        "prompt_compile",
    )
    check(result.negative_constraints == ["人物漂移", "字幕", "道具消失"], "负面约束去重并保序")


def test_equal_priority_conflict_is_rejected():
    packs = [
        {
            "id": "a",
            "name": "A",
            "enabled": True,
            "priority": 50,
            "applies_to": ["coarse_storyboard"],
            "conflict_keys": {"dialogue_split": "separate"},
        },
        {
            "id": "b",
            "name": "B",
            "enabled": True,
            "priority": 50,
            "applies_to": ["coarse_storyboard"],
            "conflict_keys": {"dialogue_split": "merge"},
        },
    ]
    try:
        resolve_stage_rules(
            packs,
            {"mode": "parallel", "pack_ids": ["a", "b"]},
            "coarse_storyboard",
        )
    except KnowledgeRuleConflict as exc:
        check("dialogue_split" in str(exc), "同优先级冲突给出冲突键")
    else:
        raise AssertionError("冲突规则未被拒绝")


def main():
    test_rules_are_stage_scoped_and_ordered()
    test_legacy_content_is_supported()
    test_constraints_are_deduplicated()
    test_equal_priority_conflict_is_rejected()
    for stage in ("storyboard_review", "storyboard_rewrite"):
        result = resolve_stage_rules(
            [{"id": "review", "enabled": True, "applies_to": [stage], "hard_rules": ["定位到镜头"]}],
            {"mode": "single", "pack_ids": ["review"]}, stage,
        )
        check("定位到镜头" in result.prompt_text, f"{stage} 支持阶段化规则")
    print("\n结论：阶段化规则解析测试全部通过 ✅")


def test_builtin_storyboard_rules_reach_review_and_rewrite():
    config = json.loads((Path(__file__).parent / "config" / "knowledge_packs.json").read_text(encoding="utf-8"))
    packs = {item["id"]: item for item in config["packs"]}
    for pack_id in ("builtin-film", "builtin-stage"):
        stages = set(packs[pack_id]["applies_to"])
        check("storyboard_review" in stages, f"{pack_id} 规则进入分镜审查")
        check("storyboard_rewrite" in stages, f"{pack_id} 规则进入定向重写")


if __name__ == "__main__":
    main()
