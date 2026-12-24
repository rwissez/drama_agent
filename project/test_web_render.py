# -*- coding: utf-8 -*-
# 网页渲染冒烟测试（零 API 消耗，可无限次运行）
# 原理：用一份"固定的假结果"替换真实的大模型调用，
#       只验证「网页模板能不能把结果正确渲染出来」。
# 附带效果：道具/统筹/视频提示词/质量自检这些纯代码模块也被顺带测试。
# 用法：python test_web_render.py
import sys
sys.stdout.reconfigure(encoding="utf-8")

import app as webapp
import video_prompts
import plan
import quality_check
import pipeline
from domain.legacy_adapter import story_bible_from_legacy

FAKE_RESULT = {
    "analysis": {
        "title": "测试剧",
        "genre": {"name": "悬疑", "basis": "测试依据", "style_advice": "测试风格建议"},
        "characters": [
            {"name": "角色甲", "appearance": "30岁男性，戴黑框眼镜，穿灰色风衣",
             "personality": "沉稳", "role": "主角", "arc": "无", "relationship": "角色乙的旧识"},
            {"name": "角色乙", "appearance": "25岁女性，马尾辫，白色卫衣",
             "personality": "机敏", "role": "配角", "arc": "由怀疑到信任",
             "relationship": "角色甲的旧识"},
        ],
        "scenes": [
            {"scene_no": 1, "location": "咖啡馆", "time": "傍晚",
             "characters": ["角色甲", "角色乙"], "summary": "两人初次碰面",
             "props": ["咖啡杯", "旧照片"],
             "emotion_label": "紧张", "emotion_score": 5},
            {"scene_no": 2, "location": "咖啡馆", "time": "夜晚",
             "characters": ["角色甲"], "summary": "真相揭开",
             "props": ["旧照片"],
             "emotion_label": "兴奋", "emotion_score": 9},
        ],
    },
    "analysis_error": "",
    "storyboard": (
        "镜头1 | 中景 | 固定 | 咖啡馆内，角色甲推门而入 | （无台词） | 4秒\n"
        "镜头2 | 特写 | 推 | 角色乙手中的咖啡杯微微晃动 | 你来了。 | 3秒"
    ),
    "prompts": (
        "镜头1：A medium shot of a man in a gray trench coat entering a cafe, cinematic style, high detail, 4k\n"
        "镜头2：A close-up of a trembling coffee cup, warm evening light, cinematic style, high detail, 4k"
    ),
}

# 用真实的纯代码模块补齐其余字段（顺带测试了这些模块本身）
FAKE_RESULT["video_items"] = video_prompts.build_video_prompts(
    FAKE_RESULT["storyboard"], FAKE_RESULT["prompts"], "film")
FAKE_RESULT["props_list"] = plan.build_props_list(FAKE_RESULT["analysis"])
FAKE_RESULT["shooting_plan"] = plan.build_shooting_plan(FAKE_RESULT["analysis"])
FAKE_RESULT["quality"] = quality_check.run_checks(FAKE_RESULT, "film")
FAKE_RESULT["schema_version"] = "2.0"
FAKE_RESULT["story_bible"] = story_bible_from_legacy(
    FAKE_RESULT["analysis"], "film", "任意剧本内容"
).to_dict()
FAKE_RESULT["story_bible_error"] = ""
from preprocessing.parser import preprocess_script
FAKE_RESULT["preprocess_preview"] = preprocess_script(
    "1-1 咖啡馆 [傍晚] [内]\n角色甲：你来了。\n△角色乙放下咖啡杯。"
).to_dict()
FAKE_RESULT["preprocess_preview_error"] = ""
FAKE_RESULT["compiled_shot_prompts"] = [{
    "shot_id": "shot-web-1",
    "standard_video_prompt": "标准视频：林岚缓慢抬眼，连续性稳定。",
    "keyframe_prompt": "高潮剧照：林岚抬眼，照片清晰可见。",
    "keyframe_negative_prompt": "人物变形，道具消失",
    "providers": {
        "jimeng": {"provider": "jimeng", "text": "即梦平台：电影化连续镜头，林岚缓慢抬眼。"},
        "kling": {"provider": "kling", "text": "可灵平台：4秒，林岚缓慢抬眼。"},
    },
}]

# 用假结果替换真实调用（不联网、不花钱）
webapp.run_pipeline = lambda script, mode="film": FAKE_RESULT
webapp.save_markdown = lambda script, result, mode="film": "output/fake_test.md"

client = webapp.app.test_client()

# ---------- 用例 1：GET 首页应正常渲染 ----------
r = client.get("/")
assert r.status_code == 200, f"GET 首页失败：{r.status_code}"
html = r.get_data(as_text=True)
assert "剧本分析 Agent" in html
assert "温室来电" in html and "灯灭之前" in html and "sample-btn" in html
assert "雨夜便利店" not in html and "《旧屋》" not in html
print("[✓] GET 首页渲染正常")

# ---------- 用例 2：空输入 POST 应显示友好错误 ----------
r = client.post("/", data={"script": "   ", "mode": "film"})
html = r.get_data(as_text=True)
assert "剧本内容不能为空" in html
print("[✓] 空输入被友好拦截")

# ---------- 用例 3：纯代码模块自测 ----------
assert FAKE_RESULT["video_items"], "视频提示词转换失败"
assert "static camera" in FAKE_RESULT["video_items"][0][1], "运镜映射缺失（固定→static camera）"
assert "slow push-in" in FAKE_RESULT["video_items"][1][1], "运镜映射缺失（推→slow push-in）"
assert any(p["prop"] == "旧照片" and "第1段" in p["scenes"] and "第2段" in p["scenes"]
           for p in FAKE_RESULT["props_list"]), "道具清单汇总错误"
assert len(FAKE_RESULT["shooting_plan"]) == 1, "场景统筹应按地点合并"
assert not any(lv == "error" for lv, _ in FAKE_RESULT["quality"]), "假数据不应触发严重问题"
print("[✓] 视频提示词转换（含运镜映射）")
print("[✓] 道具清单汇总（跨段落合并）")
print("[✓] 场景统筹（按地点合并）")
print("[✓] 质量自检无误报")

# ---------- 用例 3b：Markdown 展示美术方向候选 ----------
markdown = pipeline.build_markdown("任意剧本内容", FAKE_RESULT, "film")
assert "美术方向候选" in markdown, "Markdown 缺少美术方向候选"
for option in FAKE_RESULT["story_bible"]["art_direction_options"]:
    assert option["name"] in markdown, f"Markdown 缺少美术方向：{option['name']}"
assert "正向约束" in markdown and "负向约束" in markdown, "Markdown 缺少美术约束"
assert "程序切片预览" in markdown and "dialogue" in markdown and "action" in markdown, "Markdown 缺少程序切片预览"
assert "标准详细镜头 Prompt" in markdown and "即梦平台" in markdown and "可灵平台" in markdown, "Markdown 缺少详细 Prompt 编译结果"

without_bible = dict(FAKE_RESULT)
without_bible["story_bible"] = None
assert "美术方向候选" not in pipeline.build_markdown("任意剧本内容", without_bible, "film")
print("[✓] Markdown 美术方向候选渲染正常")

# ---------- 用例 4：完整结果应渲染出所有模块 ----------
r = client.post("/", data={"script": "任意剧本内容", "mode": "film"})
assert r.status_code == 200, f"POST 失败：{r.status_code}"
html = r.get_data(as_text=True)

checks = [
    ("分析总览-标题",   "《测试剧》"),
    ("类型徽章",        "悬疑"),
    ("判断依据",        "测试依据"),
    ("人物卡-名字",     "角色甲"),
    ("人物卡-外貌",     "黑框眼镜"),
    ("人物卡-关系",     "旧识"),
    ("道具清单-道具",   "咖啡杯"),
    ("场景统筹-地点",   "咖啡馆"),
    ("节奏曲线 SVG",    "<svg"),
    ("场景表-道具列",   "旧照片"),
    ("分镜表格-表头",   "景别"),
    ("分镜表格-内容",   "角色甲推门而入"),
    ("提示词-标签",     "镜头1"),
    ("提示词-内容",     "trench coat"),
    ("视频提示词-运镜", "slow push-in"),
    ("视频提示词-台词", "dialogue:"),
    ("视频提示词-台词内容", "你来了。"),
    ("详细Prompt-标准", "标准视频：林岚缓慢抬眼"),
    ("详细Prompt-高潮剧照", "高潮剧照：林岚抬眼"),
    ("详细Prompt-即梦", "即梦平台：电影化连续镜头"),
    ("详细Prompt-可灵", "可灵平台：4秒"),
    ("质量自检卡片",    "质量自检报告"),
    ("复制按钮",        "copy-btn"),
    ("下载链接",        "/download/fake_test.md"),
]
failed = []
for label, marker in checks:
    if marker in html:
        print(f"[✓] {label}")
    else:
        failed.append(label)
        print(f"[✗] {label}（页面里找不到标志文本：{marker}）")

# ---------- 用例 5：舞台模式表头切换 ----------
r = client.post("/", data={"script": "任意剧本内容", "mode": "stage"})
html = r.get_data(as_text=True)
assert "人物调度" in html, "舞台模式表头未切换"
print("[✓] 舞台模式表头切换正常")

print()
if failed:
    print(f"结论：{len(failed)} 项未通过 ❌  {failed}")
    sys.exit(1)
print("结论：网页渲染与纯代码模块全部通过 ✅（本测试零 API 消耗）")
