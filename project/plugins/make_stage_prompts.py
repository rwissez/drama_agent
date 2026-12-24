# -*- coding: utf-8 -*-
# 插件：为每个舞台场次生成英文「舞台视觉提示词」（用于舞美/灯光设计参考）
from llm import chat

NAME = "make_stage_prompts"
DESCRIPTION = "为每个舞台场次生成舞台视觉提示词（舞美/灯光设计参考）"

SYSTEM_PROMPT = """你是一名专业的舞台美术与灯光设计提示词专家。

我会给你一份舞台分镜脚本，每行一场，字段用竖线 | 分隔，格式为：
场次 | 人物调度 | 灯光 | 舞台画面 | 台词 | 停顿/舞台指示

请为每一场生成一句英文舞台视觉提示词，用于舞美/灯光设计参考，要求：
1. 描述清楚：舞台布景、道具、灯光、氛围、人物站位。
2. 提示词必须是英文（方便对接绘图/设计工具）。
3. 每句末尾统一加上风格后缀：theatrical stage design, dramatic lighting, 4k
4. 每一场占一行，格式为「场次：提示词」。
5. 只输出提示词，不要输出任何解释、前言或总结。
6. 如果输入里提供了【人物表】：凡是出现角色的场次，必须把该角色的造型描述
   （译成英文）写进提示词，确保同一个角色在所有场次中造型完全一致。
7. 用词要求：禁止使用 beautiful、nice、good 这类空泛形容词，用具体的视觉词汇；
   用正面描述，避免否定句式（不要出现 no、not、without）。
8. 灯光要写具体：色温、方向、强度（如 warm amber wash from stage left）。

示例：
第1场：A traditional Chinese living room on stage with a sofa and a grandfather clock, warm yellow lighting, theatrical stage design, dramatic lighting, 4k
"""


def run(stage_storyboard, analysis_context=""):
    """输入：舞台分镜脚本文本（+ 可选的分析层上下文）；输出：每个场次对应的舞台视觉提示词。"""
    user_content = stage_storyboard
    if analysis_context:
        user_content = f"{analysis_context}\n\n【舞台分镜脚本】\n{stage_storyboard}"
    return chat(SYSTEM_PROMPT, user_content, tag=NAME)
