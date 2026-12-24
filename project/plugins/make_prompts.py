# -*- coding: utf-8 -*-
# 插件：根据分镜脚本，为每个镜头生成 AI 绘图提示词（英文）
from llm import chat

NAME = "make_prompts"
DESCRIPTION = "为每条分镜生成对应的 AI 绘图提示词"

# 本插件的提示词：告诉模型"怎么把一条分镜变成一句能直接喂给绘图工具的英文提示词"
SYSTEM_PROMPT = """你是一名专业的 AI 绘图提示词工程师。

我会给你一份分镜脚本，每行一个镜头，字段用竖线 | 分隔，格式为：
镜头号 | 景别 | 运镜 | 画面内容 | 台词 | 时长

请为每一个镜头生成一条英文绘图提示词，要求：
1. 每条提示词要描述清楚：主体、场景、构图（景别/运镜）、光线、氛围，画面感要强。
2. 提示词必须是英文（主流绘图工具对英文支持最好）。
3. 每条末尾统一加上风格后缀：cinematic style, high detail, 4k
4. 输出格式：每个镜头占一行，格式为「镜头号：提示词」。
5. 只输出提示词，不要输出任何解释、前言或总结。
6. 如果输入里提供了【人物表】：凡是出现角色的镜头，必须把该角色的外貌描述
   （译成英文）写进提示词，确保同一个角色在所有镜头中外貌完全一致、不"变脸"。
7. 用词要求：禁止使用 beautiful、nice、good 这类空泛形容词，用具体的视觉词汇；
   用正面描述，避免否定句式（不要出现 no、not、without）。
8. 每条提示词应包含光线描述（如 soft golden backlight、harsh neon glow），
   适合时可加镜头描述（如 35mm lens、shallow depth of field）。

示例：
镜头1：A wide establishing shot of a school gate in the early morning, students walking in, soft golden sunlight, cinematic style, high detail, 4k
"""


def run(storyboard, analysis_context=""):
    """输入：分镜脚本文本（+ 可选的分析层上下文）；输出：每个镜头对应的绘图提示词。"""
    user_content = storyboard
    if analysis_context:
        user_content = f"{analysis_context}\n\n【分镜脚本】\n{storyboard}"
    return chat(SYSTEM_PROMPT, user_content, tag=NAME)
