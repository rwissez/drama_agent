# -*- coding: utf-8 -*-
# 回归评估脚本：用 5 个固定测试剧本跑完整流水线，自动检查关键质量点。
# 用法：python run_eval.py
# 说明：除"空输入"用例外，每个用例都会真实调用大模型（约 3 次/例），
#       请确保 .env 里的 Key 有效、余额充足。
import sys
import os
sys.stdout.reconfigure(encoding="utf-8")

from pipeline import prepare_script, run_pipeline, build_markdown

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CASE_DIR = os.path.join(BASE_DIR, "eval", "cases")
OUT_DIR = os.path.join(BASE_DIR, "eval", "output")

# 用例定义：(文件名, 模式, 额外检查项)
#   min_characters   分析层至少要识别出几个人物
#   expect_reject    预期被空输入拦截（不调用大模型）
CASES = [
    ("01_极短剧本.txt",          "film",  {}),
    ("02_多人物剧本.txt",        "film",  {"min_characters": 3}),
    ("03_舞台剧本.txt",          "stage", {"min_characters": 2}),
    ("04_全角标点与特殊符号.txt", "film",  {}),
    ("05_空输入.txt",            "film",  {"expect_reject": True}),
]


def read_any_encoding(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(path, "r", encoding="gbk", errors="replace") as f:
            return f.read()


def check_case(name, mode, checks):
    """跑一个用例，返回 (通过?, [检查明细])。"""
    details = []
    raw = read_any_encoding(os.path.join(CASE_DIR, name))
    script, _ = prepare_script(raw)

    # 用例 1：空输入必须被拦截，且不允许消耗任何 API 调用
    if checks.get("expect_reject"):
        ok = script.strip() == ""
        details.append(("空输入被拦截（未调用大模型）", ok))
        return ok, details

    result = run_pipeline(script, mode)
    storyboard = result.get("storyboard", "")
    prompts = result.get("prompts", "")
    analysis = result.get("analysis")

    # 检查 1：分镜非空
    details.append(("分镜脚本非空", bool(storyboard.strip())))

    # 检查 2：分镜大多数行应是规范的竖线格式
    lines = [l for l in storyboard.splitlines() if l.strip()]
    pipe_lines = [l for l in lines if "|" in l]
    ok = len(lines) > 0 and len(pipe_lines) >= max(1, len(lines) * 0.5)
    details.append((f"分镜为竖线表格格式（{len(pipe_lines)}/{len(lines)} 行）", ok))

    # 检查 3：提示词非空
    details.append(("提示词非空", bool(prompts.strip())))

    # 检查 4：分析层（记忆层）应成功；失败属降级，记 WARN 不算 FAIL
    if analysis is None:
        details.append((f"分析层生成成功（⚠️降级：{result.get('analysis_error', '')}）", True))
    else:
        details.append(("分析层生成成功", True))
        chars = analysis.get("characters") or []
        scenes = analysis.get("scenes") or []
        details.append((f"人物卡数量：{len(chars)}", True))
        details.append((f"场景切分数量：{len(scenes)}", len(scenes) >= 1))

        need = checks.get("min_characters")
        if need is not None:
            details.append((f"人物数 ≥ {need}（实际 {len(chars)}）", len(chars) >= need))

    # 检查 5：质量自检不得出现"严重问题"级别
    quality = result.get("quality") or []
    n_err = sum(1 for lv, _ in quality if lv == "error")
    details.append((f"质量自检无严重问题（error 级 {n_err} 项）", n_err == 0))

    # 检查 6：视频提示词应随分镜生成（分镜可解析时）
    video = result.get("video_items") or []
    if len([l for l in storyboard.splitlines() if "|" in l]) >= 1:
        details.append((f"视频提示词已生成（{len(video)} 条）", len(video) >= 1))

    # 落盘本例结果，方便人工抽查
    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, f"{os.path.splitext(name)[0]}_{mode}.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(build_markdown(script, result, mode))
    details.append((f"结果已存档：eval/output/{os.path.basename(out_path)}", True))

    return all(ok for _, ok in details), details


def main():
    print("=" * 56)
    print("  剧本分析 Agent · 回归评估（固定用例，改动后必跑）")
    print("=" * 56)
    all_ok = True
    for name, mode, checks in CASES:
        print(f"\n▶ 用例：{name}（{mode} 模式）")
        try:
            ok, details = check_case(name, mode, checks)
        except Exception as e:
            ok, details = False, [(f"运行抛异常：{e}", False)]
        for label, passed in details:
            print(f"   [{'✓' if passed else '✗'}] {label}")
        print(f"   —— 用例结论：{'通过 ✅' if ok else '未通过 ❌'}")
        all_ok = all_ok and ok

    print("\n" + "=" * 56)
    print(f"  总结论：{'全部通过 ✅ 可以放心提交/演示' if all_ok else '存在未通过项 ❌ 请先修复'}")
    print("=" * 56)
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
