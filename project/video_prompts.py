# -*- coding: utf-8 -*-
# 视频生成提示词转换（纯代码，零 API 成本）
# 灵感来源：开源项目 PenShot（story-shot-agent）面向视频模型的提示词思路。
# 做法：把"分镜的运镜/灯光信息"和"已生成的英文绘图提示词"拼装成
#       可直接投喂文生视频工具（即梦 / 可灵 / Sora 等）的提示词。
from textparse import parse_board_table, strip_model_header, parse_prompt_items, prompt_num

# 运镜中文 → 视频模型常用的英文运镜术语
FILM_CAMERA_MOVES = (
    ("推", "slow push-in"),
    ("拉", "slow pull-out"),
    ("摇", "panning shot"),
    ("移", "lateral tracking shot"),
    ("跟", "following shot"),
    ("升降", "crane shot"),
    ("手持", "handheld camera"),
    ("固定", "static camera"),
)


def _camera_en(move_text):
    move_text = move_text or ""
    for cn, en in FILM_CAMERA_MOVES:
        if cn in move_text:
            return en
    return "static camera"


def _dialogue_suffix(dialogue):
    """台词字段 → 视频提示词的台词后缀；无台词返回空串。"""
    d = (dialogue or "").strip()
    if not d or d in ("（无台词）", "(无台词)", "无台词", "（无）", "(无)", "无"):
        return ""
    return f' | dialogue: "{d}"'


def build_video_prompts(storyboard, prompts, mode="film"):
    """把分镜表 + 英文绘图提示词拼装成视频生成提示词。

    返回 [(标签, 提示词)]；无法解析时返回空列表。
    """
    rows = parse_board_table(storyboard)
    if rows is None:
        return []
    rows = strip_model_header(rows)

    # 序号 → 英文提示词 的映射（按镜头号对齐，而不是简单按顺序）
    en_map = {}
    en_list = []
    for label, text in (parse_prompt_items(prompts) or []):
        n = prompt_num(label)
        if n is not None:
            en_map[n] = text
        en_list.append(text)

    items = []
    for idx, row in enumerate(rows):
        label_cell = row[0]
        n = prompt_num(label_cell)
        en = en_map.get(n) if n is not None else None
        if en is None and idx < len(en_list):
            en = en_list[idx]
        if en is None:
            continue

        if mode == "stage":
            # 舞台模式：场次 | 调度 | 灯光 | 画面 | 台词 | 停顿
            lighting = row[2] if len(row) > 2 else ""
            dialogue = row[4] if len(row) > 4 else ""
            label = f"第{_num_or(label_cell, idx + 1)}场"
            line = f"{label}：[lighting cue: {lighting}] {en}{_dialogue_suffix(dialogue)}"
        else:
            # 影视模式：镜头号 | 景别 | 运镜 | 画面 | 台词 | 时长
            move = row[2] if len(row) > 2 else ""
            dialogue = row[4] if len(row) > 4 else ""
            duration = row[5] if len(row) > 5 else ""
            label = f"镜头{_num_or(label_cell, idx + 1)}"
            line = (f"{label}：[{_camera_en(move)}, {duration}] "
                    f"{en}{_dialogue_suffix(dialogue)}")
        items.append((label, line))
    return items


def _num_or(label_cell, fallback):
    n = prompt_num(label_cell)
    return n if n is not None else fallback
