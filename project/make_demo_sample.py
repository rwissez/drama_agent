# -*- coding: utf-8 -*-
# 生成"离线演示样片"：跑一次完整流水线，把结果存成 demo/离线样片.md
# 用途：演示当天即使断网，也能直接打开这份样片展示全部新功能
import sys
import os
sys.stdout.reconfigure(encoding="utf-8")

from pipeline import run_pipeline, build_markdown

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SCRIPT = """《雨夜便利店》

深夜十一点，大雨倾盆。街角便利店的灯箱在雨幕里晕开一团暖光。

林小满推开玻璃门，收起还在滴水的伞。收银台后的店员抬头看了她一眼。

"欢迎光临。"店员的声音懒懒的。

林小满径直走向最后一排货架，慢慢蹲下来，目光扫过一排排牛奶。她的指尖在一块玻璃瓶上停了一下。

门外，一个穿着黑雨衣的男人隔着橱窗，正一动不动地盯着她。

林小满猛地抬头——窗外只剩下倾泻而下的雨。"""

print("正在生成离线样片（需要调用 3 次大模型，请稍候）……")
result = run_pipeline(SCRIPT, mode="film")

header_note = "本文件由程序预先生成，用于演示当天断网时也能展示完整效果。"
content = build_markdown(SCRIPT, result, mode="film", header_note=header_note)

demo_dir = os.path.join(BASE_DIR, "demo")
os.makedirs(demo_dir, exist_ok=True)
path = os.path.join(demo_dir, "离线样片.md")
with open(path, "w", encoding="utf-8") as f:
    f.write(content)

print("已生成离线样片：", path)
