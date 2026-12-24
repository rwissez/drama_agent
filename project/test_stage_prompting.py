# -*- coding: utf-8 -*-
import sys

sys.stdout.reconfigure(encoding="utf-8")

from stage_prompting import build_stage_prompt, call_stage_json


class FakeKnowledgeRepo:
    def __init__(self, packs):
        self.packs = packs

    def list(self):
        return list(self.packs)


def check(value, label):
    if not value:
        raise AssertionError(label)
    print(f"[通过] {label}")


def test_stage_prompt_contains_selected_rules():
    meta = {"knowledge_selection": {"mode": "single", "pack_ids": ["film"]}}
    repo = FakeKnowledgeRepo([
        {
            "id": "film",
            "name": "电影规则",
            "enabled": True,
            "priority": 100,
            "applies_to": ["scene_beats"],
            "hard_rules": ["反应镜头独立成镜"],
        }
    ])
    stage = build_stage_prompt("基础提示", "scene_beats", meta, repo)
    check(stage.system_prompt.startswith("基础提示"), "保留基础系统提示词")
    check("反应镜头独立成镜" in stage.system_prompt, "选中规则进入阶段提示词")
    check(stage.rules.audit[0]["id"] == "film", "阶段提示词携带规则审计")


def test_stage_prompt_excludes_other_stages():
    meta = {"knowledge_selection": {"mode": "single", "pack_ids": ["film"]}}
    repo = FakeKnowledgeRepo([
        {
            "id": "film",
            "name": "电影规则",
            "enabled": True,
            "applies_to": ["prompt_compile"],
            "hard_rules": ["不应进入宏观分析"],
        }
    ])
    stage = build_stage_prompt("宏观分析", "macro_analysis", meta, repo)
    check(stage.system_prompt == "宏观分析", "无关阶段不追加规则标题")
    check(stage.rules.audit == [], "无关阶段没有审计记录")


def test_empty_selection_is_safe():
    stage = build_stage_prompt("基础", "shot_enrichment", {}, FakeKnowledgeRepo([]))
    check(stage.system_prompt == "基础", "空规则选择保持基础提示词")
    check(stage.rules.negative_constraints == [], "空规则选择没有负面约束")


def test_default_and_routed_calls_receive_identical_stage_prompt():
    meta = {"knowledge_selection": {"mode": "single", "pack_ids": ["film"]}}
    repo = FakeKnowledgeRepo([{
        "id": "film", "name": "电影规则", "enabled": True,
        "applies_to": ["scene_beats"], "hard_rules": ["主体优先"],
    }])
    received = []

    def default_call(system, user, tag=""):
        received.append(("default", system, user, tag))
        return {"path": "default"}

    def routed_call(stage, system, user, route):
        received.append(("routed", system, user, stage))
        return {"path": "routed"}

    first, first_rules = call_stage_json(
        "scene_beats", "基础", "输入", meta, repo,
        default_call=default_call, routed_call=routed_call, route=None, tag="beats",
    )
    second, second_rules = call_stage_json(
        "scene_beats", "基础", "输入", meta, repo,
        default_call=default_call, routed_call=routed_call, route={"id": "route"}, tag="beats",
    )
    check(first == {"path": "default"} and second == {"path": "routed"}, "按路由选择调用器")
    check(received[0][1] == received[1][1] and "主体优先" in received[0][1], "默认与覆盖路由收到相同规则提示")
    check(first_rules.audit == second_rules.audit, "默认与覆盖路由返回相同规则审计")


def main():
    test_stage_prompt_contains_selected_rules()
    test_stage_prompt_excludes_other_stages()
    test_empty_selection_is_safe()
    test_default_and_routed_calls_receive_identical_stage_prompt()
    print("\n结论：阶段提示构建测试全部通过 ✅")


if __name__ == "__main__":
    main()
