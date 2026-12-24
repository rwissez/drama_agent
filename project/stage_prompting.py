# -*- coding: utf-8 -*-
"""在模型路由之前构建统一的阶段系统提示词。"""
from __future__ import annotations

from dataclasses import dataclass

from knowledge_rules import ResolvedRules, resolve_stage_rules


@dataclass(frozen=True)
class StagePrompt:
    system_prompt: str
    rules: ResolvedRules


def build_stage_prompt(base_prompt, stage, project_meta, repository) -> StagePrompt:
    selection = (project_meta or {}).get("knowledge_selection") or {
        "mode": "single",
        "pack_ids": [],
    }
    rules = resolve_stage_rules(repository.list(), selection, stage)
    suffix = f"\n\n# 项目阶段规则\n{rules.prompt_text}" if rules.prompt_text else ""
    return StagePrompt(str(base_prompt or "") + suffix, rules)


def call_stage_json(
    stage,
    base_prompt,
    user_content,
    project_meta,
    repository,
    *,
    default_call,
    routed_call,
    route=None,
    tag="",
):
    """先解析规则，再把同一提示词交给默认或项目覆盖路由。"""
    prompt = build_stage_prompt(base_prompt, stage, project_meta, repository)
    if route is None:
        result = default_call(prompt.system_prompt, user_content, tag=tag)
    else:
        result = routed_call(stage, prompt.system_prompt, user_content, route)
    return result, prompt.rules
