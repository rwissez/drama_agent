# -*- coding: utf-8 -*-
"""标准、高潮帧、即梦与可灵 Prompt 编译测试（零 API）。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")

from domain.models import ArtDirectionOption, CharacterProfile, LocationProfile, PropProfile, StoryBible
from domain.shot_spec import (
    BlockingPlan, CameraPlan, ClimaxKeyframe, ContinuityContract, DialogueTrack,
    DurationPlan, EnrichedScenePlan, LightingPlan, ShotSpec, ShotState,
    TimedEvent, TransitionPlan,
    SubjectSpec, CompositionSpec, TimelineEvent,
)
from prompt_compilers import compile_scene_prompts, compile_shot_prompts


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"[✓] {label}")


def fixtures():
    bible = StoryBible(
        characters=[CharacterProfile(id="char-lin", name="林岚", base_costume="深灰风衣")],
        locations=[LocationProfile(id="loc-house", name="旧宅客厅", stable_visual_description="深夜旧宅，木质墙面")],
        props=[PropProfile(id="prop-photo", name="旧照片", stable_visual_description="边角磨损的黑白旧照片")],
        art_direction_options=[
            ArtDirectionOption(id="art-film", name="克制电影写实", positive_prompt="冷色电影光，真实材质",
                               negative_prompt="人物变形，多余肢体", camera_language="克制缓慢运镜"),
            ArtDirectionOption(id="art-b", name="B"), ArtDirectionOption(id="art-c", name="C"),
        ],
        selected_art_direction_id="art-film",
    )
    shot = ShotSpec(
        id="shot-1", scene_id="scene-1", beat_id="beat-1", order=1,
        display_id="S001-SH003",
        narrative_purpose="揭示怀疑", visible_character_ids=["char-lin"], prop_ids=["prop-photo"], location_id="loc-house",
        subjects=SubjectSpec(primary_subject_ids=["char-lin"], subject_focus="林岚的眼睛与右手照片",
                             subject_action="缓慢抬眼", subject_performance="克制、警觉",
                             subject_priority="林岚始终占据视觉中心"),
        composition=CompositionSpec(description="林岚位于左侧三分线", foreground="虚化门框",
                                    midground="林岚", background="旧宅木墙", screen_direction="面向画面右侧"),
        timeline=[TimelineEvent(0, 2, "握紧照片并保持身体静止"), TimelineEvent(2, 4.2, "缓慢抬眼望向门口")],
        negative_constraints=["不要增加其他人物", "照片不得换手"],
        start_state=ShotState(description="林岚站在画面左侧，右手握照片"),
        development=[TimedEvent(at_seconds=1.2, description="林岚缓慢抬眼")],
        end_state=ShotState(description="林岚望向门口，照片仍在右手"),
        dialogue=DialogueTrack(speaker_id="char-lin", text="你终于来了。", emotion="克制", pace="慢", volume="低"),
        blocking=BlockingPlan(description="原地握紧照片", screen_direction="面向画面右侧"),
        camera=CameraPlan(shot_size="近景", angle="平视", primary_movement="缓慢推镜", movement_speed="慢", focus_plan="焦点落在双眼"),
        lighting=LightingPlan(description="窗外冷光切过半张脸"),
        transition_out=TransitionPlan(kind="视线匹配剪辑", anchor="望向画面右侧"),
        continuity=ContinuityContract(entry_requirements=["林岚位于画面左侧"], exit_facts=["照片仍在林岚右手"]),
        duration=DurationPlan(total_seconds=4.2),
        keyframe=ClimaxKeyframe(source_state="end", description="林岚抬眼望向门口，右手照片完整可见", selection_reason="情绪峰值"),
        status="enriched",
    )
    return bible, shot


def test_compile_one_shot():
    bible, shot = fixtures()
    result = compile_shot_prompts(shot, bible)
    check(result.shot_id == "shot-1" and result.to_dict()["shot_id"] == "shot-1", "编译结果可序列化")
    check("林岚" in result.standard_video_prompt and "1.2秒" in result.standard_video_prompt, "标准视频 Prompt 按时间描述主体与事件")
    check("视线匹配剪辑" in result.standard_video_prompt and "照片仍在林岚右手" in result.standard_video_prompt,
          "标准视频 Prompt 保留转场和连续性")
    check("旧照片" in result.standard_video_prompt and "边角磨损" in result.keyframe_prompt,
          "视频与高潮剧照 Prompt 填入道具主体描述")
    check("自然口部活动" in result.standard_video_prompt and "准确说出" not in result.standard_video_prompt,
          "视频 Prompt 只描述台词表演而不要求模型配音")
    check("林岚抬眼望向门口" in result.keyframe_prompt and "人物变形" in result.keyframe_negative_prompt,
          "高潮剧照 Prompt 使用定格帧和全局负面约束")
    check(result.providers["jimeng"].provider == "jimeng" and result.providers["kling"].provider == "kling",
          "生成即梦和可灵两个平台版本")
    check(result.providers["jimeng"].text != result.providers["kling"].text, "平台编译器具有不同编排")
    for provider in result.providers.values():
        check("林岚" in provider.text and "缓慢推镜" in provider.text, f"{provider.provider} 不改变镜头核心事实")
    check("写实人像摄影" in result.keyframe_prompt and "8k超高清" in result.keyframe_prompt,
          "高潮剧照带统一画质前缀（固定主体规范）")
    check("固定主体" in result.standard_video_prompt and "道具与交互" in result.standard_video_prompt,
          "标准视频 Prompt 声明固定主体与道具交互")
    check("背景" in result.standard_video_prompt and "旧宅木墙" in result.standard_video_prompt,
          "标准视频 Prompt 写清背景环境")
    check("你终于来了。" in result.standard_video_prompt and "你终于来了。" in result.compact_t2v_prompt,
          "完整台词写入标准与精简 Prompt（后期配音）")
    check("畸形五官" in result.negative_prompt and "重滤镜" in result.negative_prompt,
          "负面词包含标准固定负面清单")


def test_compile_scene_and_reject_invalid_shot():
    bible, shot = fixtures()
    scene = EnrichedScenePlan(scene_id="scene-1", shots=[shot])
    compiled = compile_scene_prompts(scene, bible)
    check(len(compiled) == 1 and compiled[0].shot_id == shot.id, "按场编译全部有效镜头")

    shot.status = "invalid"
    try:
        compile_shot_prompts(shot, bible)
    except ValueError as exc:
        check("invalid" in str(exc), "拒绝编译失败镜头")
    else:
        raise AssertionError("无效镜头不应进入 Prompt 编译")


def test_t2v_compiler_is_subject_first_multi_version_and_deterministic():
    bible, shot = fixtures()
    first = compile_shot_prompts(shot, bible)
    second = compile_shot_prompts(shot, bible)
    assert first.to_dict() == second.to_dict()
    assert first.display_id == "S001-SH003"
    assert first.full_t2v_prompt.startswith("镜头 S001-SH003")
    assert first.full_t2v_prompt.index("主体锁定") < first.full_t2v_prompt.index("场景与构图")
    assert "0-2秒" in first.full_t2v_prompt
    assert first.compact_t2v_prompt != first.full_t2v_prompt
    assert "人物身份漂移" in first.negative_prompt
    assert "[character1:" not in first.full_t2v_prompt
    assert "[character1:" in first.providers["reference_video"].text


def main():
    test_compile_one_shot()
    test_compile_scene_and_reject_invalid_shot()
    print("\n结论：Prompt 编译器测试全部通过 ✅")


if __name__ == "__main__":
    main()
