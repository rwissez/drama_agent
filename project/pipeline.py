# -*- coding: utf-8 -*-
# 共享的"处理流水线"：输入准备 → 结构化分析(记忆层) → 分镜 → 提示词 → 保存
# 命令行版（main.py）和网页版（app.py）都调用这里，保证两边行为一致。
#
# 与 v1 的关键区别：
# 1. 新增"分析层"：先把剧本变成结构化 JSON（人物卡/场景表/类型/节奏），
#    保存为文件（可观测），再传给下游插件（保证角色形象一致）。
# 2. 分析层失败时自动降级为"剧本直出分镜"，主链路永不崩。
import os
import json
import datetime

from plugins.analyze_script import run as analyze_script
from plugins.make_storyboard import run as make_storyboard
from plugins.make_prompts import run as make_prompts
from plugins.make_stage_storyboard import run as make_stage_storyboard
from plugins.make_stage_prompts import run as make_stage_prompts

import chart
import quality_check
import video_prompts
import plan
from domain.legacy_adapter import story_bible_from_legacy
from preprocessing.parser import preprocess_script

SCHEMA_VERSION = "2.0"

MAX_SCRIPT_CHARS = 20000   # 超过这个长度会截断（避免超出模型上下文导致失败）

# 项目根目录（本文件所在目录）与输出目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# 两种分镜模式
MODE_LABELS = {
    "film": "影视分镜",
    "stage": "舞台分镜",
}
PROMPT_LABELS = {
    "film": "AI 绘图提示词",
    "stage": "舞台视觉提示词",
}


def prepare_script(script):
    """清洗输入；若过长则截断并给出警告。返回 (处理后的剧本, 警告文字)。"""
    script = (script or "").strip()
    warning = ""
    if len(script) > MAX_SCRIPT_CHARS:
        warning = (
            f"⚠️ 剧本较长（共 {len(script)} 字），"
            f"为保证稳定已自动截断到前 {MAX_SCRIPT_CHARS} 字。\n"
            "建议把长剧本拆成多个片段，分别生成分镜。"
        )
        script = script[:MAX_SCRIPT_CHARS]
    return script, warning


# ---------------------------------------------------------------------------
# 分析层（记忆层）相关
# ---------------------------------------------------------------------------
def format_analysis_context(analysis):
    """把分析 JSON 压成一段简洁的文本上下文，喂给下游插件。
    这是"角色不变脸"的关键：下游每一步都能看到人物表和场景表。"""
    if not analysis:
        return ""
    lines = ["【人物表】（下游所有输出必须使用这些角色名，外貌/造型严格保持一致）"]
    for c in analysis.get("characters", []) or []:
        lines.append(
            f"- {c.get('name', '?')} | 外貌：{c.get('appearance', '')} | "
            f"性格：{c.get('personality', '')} | {c.get('role', '')} | "
            f"关系：{c.get('relationship', '无')}"
        )
    lines.append("")
    lines.append("【场景切分】")
    for s in analysis.get("scenes", []) or []:
        chars = "、".join(s.get("characters", []) or [])
        props = "、".join(s.get("props", []) or [])
        prop_part = f" / 道具：{props}" if props else ""
        lines.append(
            f"- 第{s.get('scene_no', '?')}段：{s.get('location', '')} / {s.get('time', '')} / "
            f"出场：{chars} / {s.get('summary', '')}{prop_part}"
        )
    return "\n".join(lines)


def run_pipeline(script, mode="film"):
    """剧本 → 结构化分析 → 分镜脚本 → 提示词。

    mode 为 "film"（影视）或 "stage"（舞台）。
    返回结果 dict：
      analysis        分析 JSON（失败时为 None）
      analysis_error  分析层失败原因（用于提示，不影响主链路）
      storyboard      分镜脚本文本
      prompts         提示词文本
      video_items     视频生成提示词 [(标签, 提示词)]（纯代码转换，零成本）
      props_list      道具清单 [{"prop","scenes"}]
      shooting_plan   场景统筹清单 [{"location","time","scenes","characters","notes"}]
      quality         质量自检结果 [(级别, 说明)]
    """
    preprocess_preview = None
    preprocess_preview_error = ""
    try:
        preprocess_preview = preprocess_script(script).to_dict()
    except Exception as e:
        preprocess_preview_error = f"程序切片失败（{e}）"

    analysis = None
    analysis_error = ""
    try:
        analysis = analyze_script(script, mode)
        if analysis is None:
            analysis_error = "结构化分析结果无法解析，已自动降级为直接生成分镜。"
    except Exception as e:
        analysis_error = f"结构化分析失败（{e}），已自动降级为直接生成分镜。"

    story_bible = None
    story_bible_error = ""
    if analysis:
        try:
            story_bible = story_bible_from_legacy(analysis, mode, script).to_dict()
        except Exception as e:
            # v2 领域层是增量能力：适配失败不能破坏当前稳定流水线。
            story_bible_error = f"三层记忆适配失败（{e}）"

    context = format_analysis_context(analysis)

    if mode == "stage":
        storyboard = make_stage_storyboard(script, context)
        prompts = make_stage_prompts(storyboard, context)
    else:
        storyboard = make_storyboard(script, context)
        prompts = make_prompts(storyboard, context)

    result = {
        "schema_version": SCHEMA_VERSION,
        "analysis": analysis,
        "analysis_error": analysis_error,
        "story_bible": story_bible,
        "story_bible_error": story_bible_error,
        "preprocess_preview": preprocess_preview,
        "preprocess_preview_error": preprocess_preview_error,
        "storyboard": storyboard,
        "prompts": prompts,
    }
    # 以下全部是纯代码加工，不再调用大模型
    result["video_items"] = video_prompts.build_video_prompts(storyboard, prompts, mode)
    result["props_list"] = plan.build_props_list(analysis)
    result["shooting_plan"] = plan.build_shooting_plan(analysis)
    result["quality"] = quality_check.run_checks(result, mode)
    return result


# ---------------------------------------------------------------------------
# Markdown 构建与保存
# ---------------------------------------------------------------------------
def _cell(text):
    """Markdown 表格单元格转义：竖线会破坏表格结构。"""
    return str(text or "").replace("|", "／").replace("\n", " ").strip()


def build_markdown(script, result, mode="film", header_note=""):
    """把一次完整运行的结果拼成 Markdown 文本（8 节完整报告）。"""
    analysis = result.get("analysis")
    storyboard = result.get("storyboard", "")
    prompts = result.get("prompts", "")
    mode_label = MODE_LABELS.get(mode, mode)
    prompt_label = PROMPT_LABELS.get(mode, "提示词")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    parts = [f"# 剧本分析结果（{mode_label}）\n"]
    if header_note:
        parts.append(f"> {header_note}\n")
    parts.append(f"生成时间：{now}\n")

    # ---------- 一、剧本分析总览 ----------
    parts.append("## 一、剧本分析总览\n")
    if analysis:
        genre = analysis.get("genre") or {}
        parts.append(f"- **标题**：{analysis.get('title', '（未识别）')}")
        parts.append(f"- **类型识别**：{genre.get('name', '（未识别）')}")
        parts.append(f"- **判断依据**：{genre.get('basis', '')}")
        parts.append(f"- **风格建议**：{genre.get('style_advice', '')}\n")

        chars = analysis.get("characters") or []
        if chars:
            parts.append("### 人物卡\n")
            parts.append("| 角色 | 定位 | 外貌（生图基准） | 性格 | 关系 | 剧情变化 |")
            parts.append("|---|---|---|---|---|---|")
            for c in chars:
                parts.append(
                    f"| {_cell(c.get('name'))} | {_cell(c.get('role'))} | "
                    f"{_cell(c.get('appearance'))} | {_cell(c.get('personality'))} | "
                    f"{_cell(c.get('relationship', '无'))} | {_cell(c.get('arc'))} |"
                )
            parts.append("")

        scenes = analysis.get("scenes") or []
        if scenes:
            parts.append("### 场景与情绪节奏\n")
            parts.append("| 段落 | 地点 | 时间 | 出场角色 | 概要 | 道具 | 情绪 | 强度 |")
            parts.append("|---|---|---|---|---|---|---|---|")
            for s in scenes:
                parts.append(
                    f"| {_cell(s.get('scene_no'))} | {_cell(s.get('location'))} | "
                    f"{_cell(s.get('time'))} | {_cell('、'.join(s.get('characters') or []))} | "
                    f"{_cell(s.get('summary'))} | {_cell('、'.join(s.get('props') or []))} | "
                    f"{_cell(s.get('emotion_label'))} | {_cell(s.get('emotion_score'))}/10 |"
                )
            parts.append("")
            parts.append("### 情节节奏曲线\n")
            parts.append("```")
            parts.append(chart.ascii_curve(scenes))
            parts.append("```\n")
    else:
        parts.append(f"（分析层本次未生成：{result.get('analysis_error', '未知原因')}，"
                     "分镜由剧本直接生成，主链路不受影响。）\n")

    story_bible = result.get("story_bible") or {}
    art_options = story_bible.get("art_direction_options") or []
    if art_options:
        selected_id = story_bible.get("selected_art_direction_id")
        parts.append("### 美术方向候选\n")
        parts.append("> 在进入分场与拆镜前选择一个方向；当前候选不增加 LLM 调用。\n")
        for option in art_options:
            selected = "（已选择）" if option.get("id") == selected_id else ""
            parts.append(f"#### {option.get('name', '未命名方向')}{selected}\n")
            parts.append(f"- **说明**：{option.get('description', '')}")
            parts.append(f"- **推荐理由**：{option.get('rationale', '')}")
            parts.append(f"- **色板**：{'、'.join(option.get('palette') or [])}")
            parts.append(f"- **灯光**：{option.get('lighting_style', '')}")
            parts.append(f"- **镜头语言**：{option.get('camera_language', '')}")
            parts.append(f"- **正向约束**：`{option.get('positive_prompt', '')}`")
            parts.append(f"- **负向约束**：`{option.get('negative_prompt', '')}`\n")

    preview = result.get("preprocess_preview") or {}
    preview_nodes = preview.get("nodes") or []
    preview_scenes = preview.get("scenes") or []
    if preview_nodes:
        parts.append("### 程序切片预览\n")
        parts.append(
            f"- 场次候选：{len(preview_scenes)}；文本节点：{len(preview_nodes)}；"
            f"非空原文覆盖率：{float(preview.get('coverage_ratio', 0)) * 100:.1f}%\n"
        )
        parts.append("| 节点 | 类型 | 说话人 | 内容 | 置信度 |")
        parts.append("|---|---|---|---|---|")
        for node in preview_nodes:
            parts.append(
                f"| {_cell(node.get('order'))} | {_cell(node.get('node_type'))} | "
                f"{_cell(node.get('speaker'))} | {_cell(node.get('text'))} | "
                f"{float(node.get('parser_confidence', 0)):.2f} |"
            )
        parts.append("")

    # ---------- 二、道具清单 ----------
    props_list = result.get("props_list") or []
    parts.append("## 二、道具清单（由分析层自动汇总）\n")
    if props_list:
        parts.append("| 道具 | 出现段落 |")
        parts.append("|---|---|")
        for p in props_list:
            parts.append(f"| {_cell(p['prop'])} | {_cell(p['scenes'])} |")
        parts.append("")
    else:
        parts.append("（本次未识别到道具，或分析层未生成。）\n")

    # ---------- 三、场景统筹清单 ----------
    plan_rows = result.get("shooting_plan") or []
    parts.append("## 三、场景统筹清单（按地点汇总）\n")
    if plan_rows:
        parts.append("| 地点 | 时间 | 涉及段落 | 出场角色 | 内容要点 |")
        parts.append("|---|---|---|---|---|")
        for g in plan_rows:
            parts.append(
                f"| {_cell(g['location'])} | {_cell(g['time'])} | {_cell(g['scenes'])} | "
                f"{_cell(g['characters'])} | {_cell(g['notes'])} |"
            )
        parts.append("")
    else:
        parts.append("（分析层未生成时无统筹数据。）\n")

    # ---------- 四、原始剧本 ----------
    parts.append("## 四、原始剧本\n")
    parts.append(f"{script}\n")

    # ---------- 五、分镜脚本 ----------
    parts.append("## 五、分镜脚本（兼容输出）\n")
    parts.append(f"{storyboard}\n")

    # ---------- 六、绘图提示词 ----------
    parts.append(f"## 六、{prompt_label}（兼容输出）\n")
    parts.append(f"{prompts}\n")

    # ---------- 七、视频生成提示词 ----------
    video_items = result.get("video_items") or []
    parts.append("## 七、视频生成提示词（可直接投喂即梦 / 可灵 / Sora 等）\n")
    if video_items:
        for label, line in video_items:
            parts.append(line)
        parts.append("")
    else:
        parts.append("（分镜未能解析为表格，未生成视频提示词。）\n")

    compiled_shots = result.get("compiled_shot_prompts") or []
    if compiled_shots:
        parts.append("## 结构化文生视频 Prompt（兼容名称：标准详细镜头 Prompt）\n")
        for item in compiled_shots:
            display_id = item.get("display_id") or item.get("shot_id")
            parts.append(f"### 镜头 {_cell(display_id)}\n")
            parts.append(f"- **通用完整版**：{item.get('full_t2v_prompt') or item.get('standard_video_prompt', '')}")
            parts.append(f"- **通用精简版**：{item.get('compact_t2v_prompt') or item.get('standard_video_prompt', '')}")
            parts.append(f"- **负面约束**：{item.get('negative_prompt') or item.get('keyframe_negative_prompt', '')}")
            parts.append(f"- **高潮剧照**：{item.get('keyframe_prompt', '')}")
            providers = item.get("providers") or {}
            jimeng = providers.get("jimeng") or {}
            kling = providers.get("kling") or {}
            reference = providers.get("reference_video") or {}
            if jimeng:
                parts.append(f"- **即梦平台**：{jimeng.get('text', '')}")
            if kling:
                parts.append(f"- **可灵平台**：{kling.get('text', '')}")
            if reference:
                parts.append(f"- **参考生视频**：{reference.get('text', '')}")
            parts.append("")
        audit = result.get("rule_audit") or {}
        parts.append("### 已应用规则审计\n")
        if audit:
            for stage, rules in audit.items():
                names = "、".join((rule.get("name") or rule.get("id") or "未命名规则") for rule in rules)
                parts.append(f"- **{stage}**：{names or '无额外规则'}")
        else:
            parts.append("- 兼容转换：旧结果未保存规则审计。")
        parts.append("")

    # ---------- 八、质量自检报告 ----------
    quality = result.get("quality") or []
    parts.append("## 八、质量自检报告（纯代码规则检查，零 API 成本）\n")
    icon = {"pass": "✅", "warn": "⚠️", "error": "❌"}
    for level, text in quality:
        parts.append(f"- {icon.get(level, '·')} {text}")
    parts.append("")
    parts.append(f"**自检结论：{quality_check.summarize(quality)}**\n")

    return "\n".join(parts)


def save_markdown(script, result, mode="film"):
    """保存 Markdown 结果 + 分析层 JSON（记忆层存档），返回 Markdown 文件路径。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    md_path = os.path.join(OUTPUT_DIR, f"storyboard_{mode}_{timestamp}.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(build_markdown(script, result, mode))

    analysis = result.get("analysis")
    if analysis:
        json_path = os.path.join(OUTPUT_DIR, f"analysis_{mode}_{timestamp}.json")
        try:
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(analysis, f, ensure_ascii=False, indent=2)
        except Exception:
            pass  # JSON 存档失败不影响主流程

    return md_path
