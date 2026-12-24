# -*- coding: utf-8 -*-
# 纯代码绘图工具（不调用大模型、零成本）：
# 把分析层得到的"每段情绪强度"画成节奏曲线。
# - ascii_curve：命令行 / Markdown 里用的文字曲线
# - svg_curve：网页里用的矢量折线图（自绘 SVG，不依赖任何外部图表库，断网可用）

BLOCKS = "▁▂▃▄▅▆▇█"


def _xml_escape(text):
    """SVG 是 XML，特殊字符必须转义。"""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def ascii_curve(scenes):
    """把场景列表渲染成文字节奏曲线，例如：
     2/10 ██        第1段 · 平静
     8/10 ████████  第3段 · 恐惧
    """
    if not scenes:
        return ""
    lines = []
    for s in scenes:
        try:
            score = max(1, min(10, int(s.get("emotion_score", 0))))
        except (TypeError, ValueError):
            score = 1
        label = s.get("emotion_label", "")
        no = s.get("scene_no", "")
        bar = "█" * score
        lines.append(f"{score:>2}/10 {bar:<11}{BLOCKS[min(score, len(BLOCKS)) - 1]}  第{no}段 · {label}")
    return "\n".join(lines)


def svg_curve(scenes, width=760, height=250):
    """把场景列表渲染成 SVG 折线图字符串，直接内嵌进网页（离线可用）。"""
    n = len(scenes or [])
    if n == 0:
        return ""

    pad_l, pad_r, pad_t, pad_b = 46, 24, 30, 52
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    # 坐标点
    pts = []
    for i, s in enumerate(scenes):
        try:
            score = max(0, min(10, int(s.get("emotion_score", 0))))
        except (TypeError, ValueError):
            score = 0
        x = pad_l + (plot_w * (i / (n - 1) if n > 1 else 0.5))
        y = pad_t + plot_h * (1 - score / 10)
        pts.append((x, y, score, s))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'style="width:100%;height:auto;font-family:\'Microsoft YaHei\',sans-serif">'
    ]

    # 横向网格线 + 分数刻度（0/5/10）
    for v in (0, 5, 10):
        y = pad_t + plot_h * (1 - v / 10)
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" '
            f'stroke="#e3e8ef" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{pad_l - 10}" y="{y + 4:.1f}" text-anchor="end" '
            f'font-size="11" fill="#8a94a6">{v}</text>'
        )

    # 面积填充
    area = "M{:.1f},{:.1f} ".format(pts[0][0], pts[0][1])
    for x, y, _, _ in pts[1:]:
        area += "L{:.1f},{:.1f} ".format(x, y)
    area += "L{:.1f},{:.1f} L{:.1f},{:.1f} Z".format(
        pts[-1][0], pad_t + plot_h, pts[0][0], pad_t + plot_h
    )
    parts.append(f'<path d="{area}" fill="rgba(52,152,219,0.13)"/>')

    # 折线
    line = "M{:.1f},{:.1f} ".format(pts[0][0], pts[0][1])
    for x, y, _, _ in pts[1:]:
        line += "L{:.1f},{:.1f} ".format(x, y)
    parts.append(
        f'<path d="{line}" fill="none" stroke="#3498db" stroke-width="2.5" '
        f'stroke-linejoin="round" stroke-linecap="round"/>'
    )

    # 数据点 + 标签
    for x, y, score, s in pts:
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#fff" '
            f'stroke="#3498db" stroke-width="2.5"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{y - 11:.1f}" text-anchor="middle" '
            f'font-size="12" font-weight="bold" fill="#2c3e50">{score}</text>'
        )
        no = _xml_escape(s.get("scene_no", ""))
        label = _xml_escape(s.get("emotion_label", ""))
        parts.append(
            f'<text x="{x:.1f}" y="{pad_t + plot_h + 18}" text-anchor="middle" '
            f'font-size="11" fill="#5a6472">第{no}段</text>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{pad_t + plot_h + 34}" text-anchor="middle" '
            f'font-size="11" fill="#8a94a6">{label}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)
