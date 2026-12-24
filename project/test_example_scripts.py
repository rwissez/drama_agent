# -*- coding: utf-8 -*-
"""新版路演示例剧本测试（零 API）。"""
from pathlib import Path

from example_scripts import FILM_EXAMPLE_SCRIPT, STAGE_EXAMPLE_SCRIPT
from preprocessing.parser import preprocess_script


def test_film_example_exercises_storyboard_review_capabilities():
    parsed = preprocess_script(FILM_EXAMPLE_SCRIPT)
    assert 250 <= len(FILM_EXAMPLE_SCRIPT) <= 1200
    assert len(parsed.nodes) >= 8
    for marker in ("手机", "来电显示", "停顿", "画面右侧", "钥匙"):
        assert marker in FILM_EXAMPLE_SCRIPT


def test_stage_example_exercises_blocking_light_sound_and_silence():
    assert 180 <= len(STAGE_EXAMPLE_SCRIPT) <= 1000
    for marker in ("舞台左侧", "灯光", "声音", "停顿", "信封"):
        assert marker in STAGE_EXAMPLE_SCRIPT


def test_command_line_and_offline_sample_features_use_new_example():
    root = Path(__file__).parent
    assert (root / "sample_script.txt").read_text(encoding="utf-8").strip() == FILM_EXAMPLE_SCRIPT
    generator = (root / "make_demo_sample.py").read_text(encoding="utf-8")
    assert "FILM_EXAMPLE_SCRIPT" in generator
    assert "雨夜便利店" not in generator
