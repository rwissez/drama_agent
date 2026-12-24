# -*- coding: utf-8 -*-
# 剧本分析 Agent —— 网页版入口
# 用法一：双击「启动网页版.bat」，浏览器会自动打开
# 用法二：在项目文件夹里运行  python app.py
#       然后浏览器会自动打开（或手动访问 http://127.0.0.1:5000）
import sys
import os
import json
sys.stdout.reconfigure(encoding="utf-8")

import threading
import webbrowser

from flask import Flask, request, render_template, send_from_directory

from pipeline import prepare_script, run_pipeline, save_markdown, OUTPUT_DIR
from textparse import parse_board_table, strip_model_header, parse_prompt_items
import chart
import llm
import quality_check

app = Flask(__name__)

# 两种模式的表头（用于把竖线文本渲染成真正的 HTML 表格）
BOARD_HEADERS = {
    "film": ["镜头号", "景别", "运镜", "画面内容", "台词", "时长"],
    "stage": ["场次", "人物调度", "灯光", "舞台画面", "台词", "停顿/舞台指示"],
}

# 调用统计里把插件名翻译成"人话"
STEP_LABELS = {
    "analyze_script": "① 结构化分析（人物/场景/类型）",
    "make_storyboard": "② 生成影视分镜",
    "make_stage_storyboard": "② 生成舞台分镜",
    "make_prompts": "③ 生成绘图提示词",
    "make_stage_prompts": "③ 生成舞台视觉提示词",
}


@app.route("/download/<path:filename>")
def download(filename):
    """提供 output/ 目录下已生成文件的下载。"""
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)


@app.route("/", methods=["GET", "POST"])
def index():
    script = ""
    error = ""
    warning = ""
    mode = "film"

    analysis = None
    analysis_json = ""
    analysis_error = ""
    board_rows = None
    board_headers = BOARD_HEADERS["film"]
    storyboard_raw = ""
    prompt_items = None
    prompts_raw = ""
    rhythm_svg = ""
    video_items = []
    props_list = []
    shooting_plan = []
    quality = []
    quality_summary = ""
    stats = []
    download_link = ""

    if request.method == "POST":
        script = request.form.get("script", "")
        mode = request.form.get("mode", "film")
        if mode not in ("film", "stage"):
            mode = "film"

        if script.strip() == "":
            error = "剧本内容不能为空，请粘贴一段剧本再点生成。"
        else:
            processed, warning = prepare_script(script)
            calls_before = llm.call_count()
            try:
                result = run_pipeline(processed, mode)
                path = save_markdown(processed, result, mode)
                download_link = "/download/" + os.path.basename(path)

                analysis = result.get("analysis")
                analysis_error = result.get("analysis_error", "")
                if analysis:
                    analysis_json = json.dumps(analysis, ensure_ascii=False, indent=2)
                    scenes = analysis.get("scenes") or []
                    if scenes:
                        rhythm_svg = chart.svg_curve(scenes)

                storyboard_raw = result.get("storyboard", "")
                board_headers = BOARD_HEADERS[mode]
                rows = parse_board_table(storyboard_raw)
                if rows is not None:
                    board_rows = strip_model_header(rows)

                prompts_raw = result.get("prompts", "")
                prompt_items = parse_prompt_items(prompts_raw)

                video_items = result.get("video_items") or []
                props_list = result.get("props_list") or []
                shooting_plan = result.get("shooting_plan") or []
                quality = result.get("quality") or []
                quality_summary = quality_check.summarize(quality)

                # 本次运行的调用统计（只取这次生成产生的记录）
                for rec in llm.recent_calls()[calls_before:]:
                    stats.append({
                        "step": STEP_LABELS.get(rec["tag"], rec["tag"]),
                        "seconds": rec["seconds"],
                        "tokens": (rec.get("prompt_tokens") or 0)
                                    + (rec.get("completion_tokens") or 0),
                    })
            except Exception as e:
                error = f"生成时出错了：{e}"

    return render_template(
        "index.html",
        script=script,
        error=error,
        warning=warning,
        mode=mode,
        analysis=analysis,
        analysis_json=analysis_json,
        analysis_error=analysis_error,
        board_rows=board_rows,
        board_headers=board_headers,
        storyboard_raw=storyboard_raw,
        prompt_items=prompt_items,
        prompts_raw=prompts_raw,
        rhythm_svg=rhythm_svg,
        video_items=video_items,
        props_list=props_list,
        shooting_plan=shooting_plan,
        quality=quality,
        quality_summary=quality_summary,
        stats=stats,
        download_link=download_link,
    )


if __name__ == "__main__":
    # 启动后延迟 1.5 秒自动打开浏览器（方便双击启动）
    def _open_browser():
        webbrowser.open("http://127.0.0.1:5000")

    threading.Timer(1.5, _open_browser).start()

    # host="127.0.0.1"：只在本机访问，不暴露到局域网
    app.run(host="127.0.0.1", port=5000, debug=False)
