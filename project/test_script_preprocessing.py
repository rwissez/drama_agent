# -*- coding: utf-8 -*-
"""剧本程序化切片测试（零 API）。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")

from domain.script_structure import PreprocessResult
from preprocessing.parser import preprocess_script


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"[✓] {label}")


SCRIPT = """1-1 旧宅客厅 [深夜] [内]
人物：林岚，周明
△门外雷声炸响。林岚握紧旧照片。
林岚（压低声音）：你终于来了。
（周明没有回答。）
沉默三秒。

1-2 旧宅走廊 [稍后] [内]
周明：照片不是我放的。
△林岚转身看向走廊尽头。
"""


def test_node_types_and_offsets():
    result = preprocess_script(SCRIPT)
    types = [node.node_type for node in result.nodes]
    check("heading" in types, "识别场景标题")
    check("character_list" in types, "识别人物行")
    check("action" in types, "识别动作行")
    check("dialogue" in types, "识别对白")
    check("note" in types, "识别括号备注")
    check("silence" in types, "识别沉默")
    dialogue = next(node for node in result.nodes if node.node_type == "dialogue")
    check(dialogue.speaker == "林岚", "提取说话人")
    check(dialogue.emotion == "压低声音", "提取对白情绪/表演提示")
    check(SCRIPT[dialogue.source_start:dialogue.source_end] == dialogue.raw_text, "节点偏移可回取原文")


def test_scene_grouping_and_coverage():
    first = preprocess_script(SCRIPT)
    second = preprocess_script(SCRIPT)
    check(len(first.scenes) == 2, "按显式标题生成两个场次")
    check([scene.id for scene in first.scenes] == [scene.id for scene in second.scenes], "场次 ID 稳定")
    check(first.scenes[0].location == "旧宅客厅", "提取场次地点")
    check(first.scenes[0].time_label == "深夜", "提取场次时间")
    check(first.scenes[0].interior_exterior == "内", "提取内外景")
    check(first.coverage_ratio == 1.0, "非空原文实现完整覆盖")
    restored = PreprocessResult.from_dict(first.to_dict())
    check(restored == first, "预处理结果可序列化往返")


def test_unformatted_fallback():
    text = "雨一直下。\n她望着窗外，没有说话。"
    result = preprocess_script(text)
    check(len(result.scenes) == 1, "无标题文本回退为单场")
    check(all(node.node_type in {"action", "note"} for node in result.nodes), "模糊叙述保守归类")
    check(result.coverage_ratio == 1.0, "无格式文本仍完整覆盖")


def test_markdown_stage_play_is_split_into_acts():
    text = """## 《第七次凝视》
**人物：**
* **林默（男，32岁）：** 编剧。

**【第一幕：坠落】**
**时间：** 午后。
**地点：** 林默的房间。
**（敲门声响起。）**
**苏晚（画外音）：** 林默，你在吗？

**【第二幕：拾起】**
**时间：** 傍晚。
**地点：** 楼栋入口。
**林默：** 信是谁写的？

**【第三幕：循环与过往】**
**时间：** 夜晚。
**地点：** 楼道/回忆。
**（林默第一次回头。）**

**【第四幕：凝视】**
**时间：** 深夜。
**地点：** 林默房间的窗口。
**林默（轻声）：** 我不怕了。
"""
    result = preprocess_script(text)
    check(len(result.scenes) == 4, "Markdown 话剧按四个幕次切分")
    check([scene.heading for scene in result.scenes] == ["第一幕：坠落", "第二幕：拾起", "第三幕：循环与过往", "第四幕：凝视"], "保留幕次名称")
    check(result.scenes[0].location == "林默的房间", "从幕次元数据提取地点")
    check(result.scenes[0].time_label == "午后", "从幕次元数据提取时间")
    scene_nodes = {node.id for scene in result.scenes for node in result.nodes if node.id in scene.node_ids}
    dialogue = [node for node in result.nodes if node.id in scene_nodes and node.node_type == "dialogue"]
    check([node.speaker for node in dialogue] == ["苏晚", "林默", "林默"], "识别 Markdown 加粗对白及表演提示")
    check(dialogue[0].emotion == "画外音" and dialogue[-1].emotion == "轻声", "提取 Markdown 对白语气")


def main():
    test_node_types_and_offsets()
    test_scene_grouping_and_coverage()
    test_unformatted_fallback()
    test_markdown_stage_play_is_split_into_acts()
    print("\n结论：程序化剧本切片测试全部通过 ✅")


if __name__ == "__main__":
    main()
