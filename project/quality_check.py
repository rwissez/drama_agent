# -*- coding: utf-8 -*-
# 质量自检（纯代码规则检查，零 API 成本）
# 灵感来源：开源项目 PenShot 的 quality_auditor（他们用的是 LLM 审查 + 评分；
# 这里改造成不花钱、结果确定的规则检查，适合比赛演示时现场展示）。
# 检查对象是一次完整运行的结果，输出 [(级别, 说明)]，级别为 pass / warn / error。
from textparse import parse_board_table, parse_prompt_items

PASS, WARN, ERROR = "pass", "warn", "error"


def run_checks(result, mode="film"):
    """对一次流水线结果做规则自检。result 为 pipeline.run_pipeline 的返回。"""
    checks = []
    storyboard = result.get("storyboard", "") or ""
    prompts = result.get("prompts", "") or ""
    analysis = result.get("analysis")

    # ---- R1：分镜必须是规范的 6 字段竖线表格 ----
    rows = parse_board_table(storyboard)
    if not storyboard.strip():
        checks.append((ERROR, "分镜脚本为空"))
    elif rows is not None:
        checks.append((PASS, f"分镜格式规范：{len(rows)} 行均为 6 字段表格"))
    else:
        checks.append((ERROR, "分镜未形成规范的竖线表格格式"))

    # ---- R2：提示词非空 ----
    if prompts.strip():
        checks.append((PASS, "提示词已生成"))
    else:
        checks.append((ERROR, "提示词为空"))

    # ---- R3：风格后缀统一 ----
    suffix = "cinematic style" if mode == "film" else "theatrical stage design"
    if prompts.strip():
        if suffix in prompts:
            checks.append((PASS, f"统一风格后缀在位（{suffix}）"))
        else:
            checks.append((WARN, f"缺少统一风格后缀（{suffix}），生图风格可能不统一"))

    # ---- R4：提示词数量与镜头/场次数量匹配 ----
    items = parse_prompt_items(prompts)
    if rows is not None and items is not None:
        if len(items) >= max(1, int(len(rows) * 0.6)):
            checks.append((PASS, f"提示词数量与分镜匹配（{len(items)}/{len(rows)}）"))
        else:
            checks.append((WARN, f"提示词数量偏少（{len(items)}/{len(rows)}），可能有镜头遗漏"))

    # ---- R5~R7：依赖分析层（记忆层）的深度检查 ----
    if analysis:
        chars = analysis.get("characters") or []
        haystack = storyboard + "\n" + prompts

        missing = [c.get("name", "") for c in chars
                   if c.get("name") and c.get("name") not in haystack]
        if chars:
            if missing:
                checks.append((WARN, f"角色未在分镜/提示词中出现：{'、'.join(missing)}"))
            else:
                checks.append((PASS, f"人物卡全部落地：{len(chars)} 个角色均出现在产出中"))

        thin = [c.get("name", "") for c in chars
                if len(c.get("appearance", "") or "") < 10]
        if thin:
            checks.append((WARN, f"角色外貌描述过于简略（不利于生图一致性）：{'、'.join(thin)}"))
        elif chars:
            checks.append((PASS, "所有角色外貌描述具体（可直接作为生图基准）"))

        scores = []
        for s in (analysis.get("scenes") or []):
            try:
                scores.append(int(s.get("emotion_score")))
            except (TypeError, ValueError):
                pass
        if scores:
            if len(set(scores)) >= 2:
                checks.append((PASS, "情绪节奏有起伏（强度分数不全相同）"))
            else:
                checks.append((WARN, "情绪节奏分数全部相同，曲线缺少起伏"))
    else:
        checks.append((WARN, "分析层（记忆层）缺失：本次为降级运行，角色一致性无保障"))

    return checks


def summarize(checks):
    """把检查结果压成一句话摘要，供命令行/网页角标使用。"""
    n_err = sum(1 for lv, _ in checks if lv == ERROR)
    n_warn = sum(1 for lv, _ in checks if lv == WARN)
    if n_err:
        return f"❌ {n_err} 项严重问题"
    if n_warn:
        return f"⚠️ 通过（{n_warn} 项提醒）"
    return "✅ 全部通过"
