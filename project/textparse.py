# -*- coding: utf-8 -*-
# 共享的文本解析工具：把模型输出的"竖线表格 / 逐行提示词"解析成结构化数据。
# 网页版、视频提示词转换、质量自检都复用这一份，保证行为一致。
import re

_PROMPT_LINE = re.compile(
    r"^(镜头\s*\d+|第\s*\d+\s*场|场次\s*\d+|Shot\s*\d+|Scene\s*\d+)\s*[：:]\s*(.+)$"
)


def parse_board_table(text, expected_cols=6):
    """把「a | b | c …」形式的分镜文本解析成表格行。
    大多数行能解析才返回行列表，否则返回 None（调用方退回纯文本展示）。"""
    rows = []
    total = 0
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        total += 1
        cells = [c.strip() for c in line.split("|")]
        while cells and cells[0] == "":
            cells.pop(0)
        while cells and cells[-1] == "":
            cells.pop()
        if len(cells) == expected_cols:
            rows.append(cells)
    if total == 0:
        return None
    return rows if len(rows) >= max(1, total * 0.6) else None


def strip_model_header(rows, keywords=("镜头号", "场次")):
    """模型偶尔会把表头也输出一行，识别并去掉（页面用自己的表头）。"""
    if rows and any(k in str(rows[0]) for k in keywords):
        return rows[1:]
    return rows


def parse_prompt_items(text):
    """把「镜头1：xxx」逐行解析成 [(标签, 内容)]；解析不了返回 None。"""
    items = []
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    if not lines:
        return None
    for line in lines:
        m = _PROMPT_LINE.match(line)
        if m:
            items.append((m.group(1), m.group(2)))
    return items if len(items) >= max(1, len(lines) * 0.6) else None


def prompt_num(label):
    """从「镜头3」「第2场」这类标签里提取序号；提不出返回 None。"""
    m = re.search(r"(\d+)", label or "")
    return int(m.group(1)) if m else None
