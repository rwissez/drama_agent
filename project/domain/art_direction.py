# -*- coding: utf-8 -*-
"""全局美术方向候选与选择逻辑。"""
from __future__ import annotations

from copy import deepcopy
from typing import List

from .models import ArtDirectionOption, ScriptClassification, StoryBible


def default_art_directions(classification: ScriptClassification, mode: str) -> List[ArtDirectionOption]:
    """返回四个实体无关、可供用户选择的全局视觉方向。"""
    stage_note = "在电影化镜头中保留清晰的空间调度" if mode == "stage" else "保持连续剧式清晰叙事与轴线稳定"
    genre_text = "、".join(classification.genre) or "剧情"
    return [
        ArtDirectionOption(
            id="cinematic-realism",
            name="克制电影写实",
            description="自然材质与可信光线，控制夸张程度，强调表演细节。",
            rationale=f"适合{genre_text}叙事，{stage_note}。",
            positive_prompt="cinematic realism, natural texture, subtle film grain, motivated lighting, restrained color grading",
            negative_prompt="plastic skin, oversaturated colors, excessive glow, distorted anatomy, text, watermark",
            palette=["炭灰", "暖白", "低饱和蓝", "暗琥珀"],
            lighting_style="动机光，柔和主光与克制轮廓光",
            texture_and_medium="电影胶片质感，真实材质",
            camera_language="稳定构图，必要时缓慢推拉与表演特写",
        ),
        ArtDirectionOption(
            id="dramatic-realism",
            name="戏剧化写实",
            description="高对比光影与更强色彩分区，突出人物冲突和情绪峰值。",
            rationale=f"强化{genre_text}的戏剧冲突，同时维持真实空间。",
            positive_prompt="dramatic cinematic realism, high contrast lighting, controlled color separation, volumetric atmosphere, expressive composition",
            negative_prompt="flat lighting, random neon, muddy colors, exaggerated fantasy elements, text, watermark",
            palette=["深黑", "冷青", "暗红", "钨丝暖黄"],
            lighting_style="高对比侧光与局部逆光",
            texture_and_medium="精致数字电影质感",
            camera_language="反应特写、视线匹配与情绪性推镜",
        ),
        ArtDirectionOption(
            id="theatrical-expressionism",
            name="舞台表现主义",
            description="利用阴影、色块和空间压缩外化人物心理，但保持主体可辨识。",
            rationale=f"适合将{genre_text}中的心理张力转化为电影化视觉隐喻。",
            positive_prompt="cinematic expressionism, sculpted shadows, symbolic color fields, theatrical depth, graphic composition",
            negative_prompt="literal stage recording, chaotic abstraction, unreadable subjects, low detail, text, watermark",
            palette=["墨黑", "象牙白", "情绪主色", "金属灰"],
            lighting_style="雕塑感硬光、局部色光与深阴影",
            texture_and_medium="舞台质感与电影摄影融合",
            camera_language="空间重构、荷兰角与主观视角谨慎使用",
        ),
        ArtDirectionOption(
            id="painterly-animation",
            name="绘画感动画",
            description="以统一笔触、柔化材质和层次化色块形成适合 AI 视频的动画视觉。",
            rationale=f"为{genre_text}提供稳定且易延展的 AI 动画画面。",
            positive_prompt="painterly animation, coherent brushwork, layered color shapes, cinematic lighting, consistent character rendering",
            negative_prompt="photorealistic skin, inconsistent linework, flicker, noisy detail, deformed hands, text, watermark",
            palette=["靛蓝", "赭石", "灰绿", "柔白"],
            lighting_style="柔化体积光与综合色块光影",
            texture_and_medium="数字绘画与二维动画融合",
            camera_language="清晰轮廓、稳定主体与流畅运动方向",
        ),
    ]


def select_art_direction(story_bible: StoryBible, option_id: str) -> StoryBible:
    """返回带选择结果的副本，避免意外修改调用方状态。"""
    available = {item.id for item in story_bible.art_direction_options}
    if option_id not in available:
        raise ValueError(f"Unknown art direction: {option_id}")
    selected = deepcopy(story_bible)
    selected.selected_art_direction_id = option_id
    return selected
