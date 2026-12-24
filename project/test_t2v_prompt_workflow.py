# -*- coding: utf-8 -*-
"""结构化镜头到可交付 Markdown 的离线工作流测试。"""
from pipeline import build_markdown
from prompt_compilers import compile_shot_prompts
from test_prompt_compilers import fixtures


def test_structured_scene_compiles_to_numbered_export_without_llm():
    bible, shot = fixtures()
    compiled = compile_shot_prompts(shot, bible)
    result = {
        "storyboard": "旧版分镜（兼容输出）",
        "prompts": "旧版提示词（兼容输出）",
        "compiled_shot_prompts": [compiled.to_dict()],
        "rule_audit": {"coarse_storyboard": [{"id": "builtin-film", "name": "内置电影规则"}]},
        "quality": [],
    }
    markdown = build_markdown("原文", result, "film")
    assert "镜头 S001-SH003" in markdown
    assert "通用完整版" in markdown
    assert "通用精简版" in markdown
    assert "参考生视频" in markdown
    assert "负面约束" in markdown
    assert "内置电影规则" in markdown
    assert "兼容输出" in markdown
