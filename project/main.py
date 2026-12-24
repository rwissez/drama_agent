# -*- coding: utf-8 -*-
# 剧本分析 Agent —— 命令行入口
# 用法一：python main.py                 （然后粘贴剧本，输完另起一行输入 END 结束）
# 用法二：python main.py 剧本.txt        （影视分镜，默认）
# 用法三：python main.py --stage 剧本.txt（舞台分镜）
import sys
import os
sys.stdout.reconfigure(encoding="utf-8")

from pipeline import prepare_script, run_pipeline, save_markdown, MODE_LABELS
import chart
import llm


def _read_file_any_encoding(path):
    """按 UTF-8 读取；失败则回退 GBK（Windows 记事本默认编码）。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(path, "r", encoding="gbk", errors="replace") as f:
            return f.read()


def read_script():
    """读入剧本文本：优先读命令行指定的文件，否则从终端粘贴。"""
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        path = args[0]
        if not os.path.exists(path):
            print(f"找不到文件：{path}")
            return ""
        return _read_file_any_encoding(path)

    print("请粘贴剧本文本（可以多行），")
    print("粘贴完后，另起一行输入 END 并回车，即开始生成：")
    lines = []
    while True:
        line = input()
        if line.strip().upper() == "END":
            break
        lines.append(line)
    return "\n".join(lines)


def print_analysis(analysis, analysis_error):
    """在终端打印分析层结果（类型识别 / 人物卡 / 节奏曲线）。"""
    print("=" * 46)
    print("【剧本分析总览】")
    print("-" * 46)
    if not analysis:
        print(f"（分析层未生成：{analysis_error}）")
        print("=" * 46)
        return

    genre = analysis.get("genre") or {}
    print(f"标题：{analysis.get('title', '（未识别）')}")
    print(f"类型识别：{genre.get('name', '（未识别）')}")
    print(f"判断依据：{genre.get('basis', '')}")
    print(f"风格建议：{genre.get('style_advice', '')}")
    print()

    chars = analysis.get("characters") or []
    if chars:
        print("人物卡：")
        for c in chars:
            print(f"  · {c.get('name', '?')}（{c.get('role', '')}）")
            print(f"      外貌：{c.get('appearance', '')}")
            print(f"      性格：{c.get('personality', '')}　关系：{c.get('relationship', '无')}")
            print(f"      变化：{c.get('arc', '无')}")
        print()

    scenes = analysis.get("scenes") or []
    if scenes:
        print("情节节奏曲线：")
        print(chart.ascii_curve(scenes))
    print("=" * 46)


def main():
    mode = "stage" if "--stage" in sys.argv else "film"

    print("=" * 46)
    print(f"  剧本分析 Agent —— 命令行版（{MODE_LABELS.get(mode, mode)}）")
    print("=" * 46)
    script = read_script()

    if script.strip() == "":
        print("（没有检测到任何内容，程序结束。）")
        return

    script, warning = prepare_script(script)
    if warning:
        print(warning)

    print("\n正在分析剧本结构、生成分镜脚本和提示词，请稍候……\n")

    try:
        result = run_pipeline(script, mode)
        saved_path = save_markdown(script, result, mode)
    except Exception as e:
        print(f"❌ 生成失败：{e}")
        print("（请检查网络、.env 里的 API Key 后重试。）")
        return

    print_analysis(result.get("analysis"), result.get("analysis_error", ""))
    print()
    print("【分镜脚本】")
    print("-" * 46)
    print(result.get("storyboard", ""))
    print("-" * 46)
    print()
    print("【提示词】")
    print("-" * 46)
    print(result.get("prompts", ""))
    print("-" * 46)

    # 质量自检摘要
    quality = result.get("quality") or []
    if quality:
        icon = {"pass": "✅", "warn": "⚠️", "error": "❌"}
        print()
        print("【质量自检】")
        print("-" * 46)
        for level, text in quality:
            print(f" {icon.get(level, '·')} {text}")
        from quality_check import summarize
        print(f" 结论：{summarize(quality)}")

    # 本次调用统计
    calls = llm.recent_calls()
    if calls:
        total_s = sum(c["seconds"] for c in calls)
        total_t = sum((c.get("prompt_tokens") or 0) + (c.get("completion_tokens") or 0)
                      for c in calls)
        print()
        print(f"📊 本次共调用大模型 {len(calls)} 次，总耗时 {total_s:.0f} 秒，约 {total_t} tokens")

    print(f"\n📄 结果已保存到：{saved_path}")


if __name__ == "__main__":
    main()
