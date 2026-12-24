# -*- coding: utf-8 -*-
"""详细分镜层测试（零 API）。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")

from domain.models import CharacterProfile, LocationProfile, PropProfile, StoryBible
from domain.storyboard import CoarseShot, DramaticBeat, ScenePlan
from domain.shot_spec import (
    ClimaxKeyframe, ContinuityContract, DialogueTrack, DurationPlan,
    ShotSpec, ShotState, TimedEvent,
)
from preprocessing.parser import preprocess_script
from plugins.enrich_shot import enrich_shot
from plugins.analyze_scene_beats import ScenePlanningError
from shot_enrichment import enrich_scene_plan, format_detailed_storyboard_markdown


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"[✓] {label}")


SCRIPT = """1-1 旧宅客厅 [深夜] [内]
人物：林岚，周明
△林岚握紧旧照片。
林岚：你终于来了。
沉默三秒。
周明：照片不是我放的。
"""


def fixtures():
    parsed = preprocess_script(SCRIPT)
    scene = parsed.scenes[0]
    bible = StoryBible(
        characters=[CharacterProfile(id="char-lin", name="林岚"), CharacterProfile(id="char-zhou", name="周明")],
        locations=[LocationProfile(id="loc-house", name="旧宅客厅")],
        props=[PropProfile(id="prop-photo", name="旧照片")],
    )
    beat = DramaticBeat(id="beat-1", order=1, source_node_ids=list(scene.node_ids))
    split = max(1, len(scene.node_ids) // 2)
    shots = [
        CoarseShot(id="shot-1", beat_id="beat-1", order=1, source_node_ids=scene.node_ids[:split],
                   narrative_purpose="建立质问", visible_character_ids=["char-lin"], prop_ids=["prop-photo"],
                   location_id="loc-house", primary_action="林岚握紧照片", dialogue="你终于来了。",
                   speaker_id="char-lin", estimated_duration=4),
        CoarseShot(id="shot-2", beat_id="beat-1", order=2, source_node_ids=scene.node_ids[split:],
                   narrative_purpose="展示否认", visible_character_ids=["char-zhou"], prop_ids=[],
                   location_id="loc-house", primary_action="周明否认", dialogue="照片不是我放的。",
                   speaker_id="char-zhou", silence_seconds=3, estimated_duration=7),
    ]
    return parsed, bible, ScenePlan(scene_id=scene.id, beats=[beat], shots=shots)


def test_optional_states_and_round_trip():
    spec = ShotSpec(
        id="shot-1", scene_id="scene-1", beat_id="beat-1", order=1,
        start_state=ShotState(description="林岚站在门边"),
        development=[], climax_state=None, end_state=None,
        duration=DurationPlan(action_seconds=2, total_seconds=2),
        keyframe=ClimaxKeyframe(source_state="start", description="林岚凝视门外"),
    )
    restored = ShotSpec.from_dict(spec.to_dict())
    check(restored == spec, "ShotSpec 可序列化且发展/高潮/结束状态可缺省")
    check(restored.climax_state is None and restored.end_state is None, "不强迫镜头具备四段状态")


def test_enrich_shot_with_optional_states():
    parsed, bible, plan = fixtures()
    shot = plan.shots[0]
    calls = []

    def fake_chat(system_prompt, user_content, tag=""):
        calls.append((system_prompt, user_content, tag))
        return {"shot": {
            "start_state": {"description": "林岚站在门边", "character_positions": {"char-lin": "画面左侧"},
                            "prop_states": {"prop-photo": "右手持有"}},
            "development": [{"at_seconds": 1.0, "description": "林岚握紧照片"}],
            "climax_state": None,
            "end_state": {"description": "林岚抬眼", "character_positions": {"char-lin": "画面左侧"},
                          "prop_states": {"prop-photo": "右手持有"}},
            "dialogue": {"speaker_id": "char-lin", "text": "你终于来了。", "emotion": "克制",
                         "pace": "慢", "volume": "低", "emphasis": ["终于"], "pauses": [], "start_seconds": 1, "end_seconds": 3},
            "silence": None,
            "blocking": {"description": "原地握紧照片", "screen_direction": "面向画面右侧"},
            "camera": {"shot_size": "近景", "angle": "平视", "primary_movement": "缓慢推镜", "secondary_movement": None,
                       "movement_speed": "慢", "focus_plan": "焦点保持在眼睛"},
            "lighting": {"description": "冷色侧光"},
            "audio": {"environment": ["雷声"], "effects": [], "music": "低沉铺底"},
            "transition_in": None, "transition_out": {"kind": "视线匹配剪辑", "anchor": "林岚望向画面右侧"},
            "continuity": {"entry_requirements": [], "exit_facts": ["林岚位于画面左侧", "照片在林岚右手"]},
            "duration": {"action_setup_seconds": 0.5, "action_seconds": 1, "dialogue_seconds": 2,
                         "reaction_seconds": 0.5, "silence_seconds": 0, "transition_buffer_seconds": 0.2,
                         "total_seconds": 4.2, "calculation_notes": ["慢速台词"]},
            "keyframe": {"source_state": "end", "description": "林岚抬眼凝视门外", "selection_reason": "情绪峰值"}
        }}

    spec = enrich_shot(shot, plan, bible, previous_end_state=None, next_shot=plan.shots[1], chat_json_fn=fake_chat)
    check(spec.climax_state is None and spec.end_state is not None, "丰富插件接受缺省高潮状态")
    check(spec.keyframe.source_state == "end", "高潮帧可选择实际存在的结束状态")
    check(abs(spec.duration.total_seconds - 4.2) < 0.001, "保留可解释的时长分解")
    prompt = calls[0][0] + calls[0][1]
    check("不要求凑齐四段" in prompt and plan.shots[1].narrative_purpose in prompt, "Prompt 声明可选状态并携带下一镜意图")
    check(calls[0][2] == "enrich_shot", "丰富调用具有日志标签")

    def no_keyframe_chat(*args, **kwargs):
        return {"shot": {
            "start_state": {"description": "周明独自站在门口"},
            "development": [], "climax_state": None, "end_state": None,
            "dialogue": None, "silence": None, "blocking": {}, "camera": {},
            "lighting": {}, "audio": {}, "transition_in": None, "transition_out": None,
            "continuity": {}, "duration": {"total_seconds": 2}, "keyframe": {}
        }}

    fallback = enrich_shot(shot, plan, bible, None, None, chat_json_fn=no_keyframe_chat)
    check(fallback.keyframe.source_state == "start" and fallback.keyframe.description == "周明独自站在门口",
          "缺少高潮时自动以现有稳定状态生成定格帧")


def test_enrich_shot_rejects_invalid_timeline():
    _, bible, plan = fixtures()
    shot = plan.shots[0]

    def fake_chat(*args, **kwargs):
        return {"shot": {
            "subjects": {"primary_subject_ids": ["char-lin"], "subject_focus": "林岚右手"},
            "composition": {"screen_direction": "面向画面右侧"},
            "start_state": {"description": "林岚握住照片"},
            "development": [], "climax_state": None, "end_state": None,
            "timeline": [
                {"start_seconds": 0, "end_seconds": 3, "description": "握紧"},
                {"start_seconds": 2, "end_seconds": 5, "description": "抬眼"},
            ],
            "dialogue": None, "silence": None, "blocking": {}, "camera": {},
            "lighting": {}, "audio": {}, "transition_in": None, "transition_out": None,
            "continuity": {}, "duration": {"total_seconds": 4},
            "keyframe": {"source_state": "start", "description": "林岚握住照片"},
        }}

    try:
        enrich_shot(shot, plan, bible, None, None, chat_json_fn=fake_chat)
    except ScenePlanningError as exc:
        assert "timeline" in str(exc)
    else:
        raise AssertionError("重叠且越界的时间轴应拒绝")


def test_enrichment_orchestration_and_failure_isolation():
    _, bible, plan = fixtures()
    seen_previous = []

    def fake_enricher(shot, scene_plan, story_bible, previous_end_state, next_shot):
        seen_previous.append(previous_end_state.description if previous_end_state else None)
        if shot.id == "shot-2":
            raise ValueError("模型输出无效")
        return ShotSpec(
            id=shot.id, scene_id=scene_plan.scene_id, beat_id=shot.beat_id, order=shot.order,
            source_node_ids=shot.source_node_ids, visible_character_ids=shot.visible_character_ids,
            prop_ids=shot.prop_ids, location_id=shot.location_id,
            start_state=ShotState(description="林岚握照片"),
            end_state=ShotState(description="林岚抬眼"),
            continuity=ContinuityContract(exit_facts=["照片在林岚右手"]),
            keyframe=ClimaxKeyframe(source_state="end", description="林岚抬眼"),
        )

    result = enrich_scene_plan(plan, bible, shot_enricher=fake_enricher)
    check(len(result.shots) == 2, "批量丰富保留全部镜头")
    check(result.shots[0].status == "enriched" and result.shots[1].status == "invalid", "单镜失败被隔离并标记")
    check(result.shots[1].errors == ["模型输出无效"], "失败原因可观测")
    check(seen_previous == [None, "林岚抬眼"], "下一镜收到上一镜结束状态")


def test_continuity_validation_and_markdown():
    _, bible, plan = fixtures()

    def fake_enricher(shot, scene_plan, story_bible, previous_end_state, next_shot):
        entry = [] if shot.order == 1 else ["照片在周明左手"]
        exit_facts = ["照片在林岚右手"] if shot.order == 1 else []
        return ShotSpec(
            id=shot.id, scene_id=scene_plan.scene_id, beat_id=shot.beat_id, order=shot.order,
            narrative_purpose=shot.narrative_purpose, source_node_ids=shot.source_node_ids,
            visible_character_ids=shot.visible_character_ids, prop_ids=shot.prop_ids, location_id=shot.location_id,
            start_state=ShotState(description="开始"), development=[TimedEvent(at_seconds=1, description="动作")],
            dialogue=DialogueTrack(speaker_id=shot.speaker_id or "", text=shot.dialogue or ""),
            continuity=ContinuityContract(entry_requirements=entry, exit_facts=exit_facts),
            duration=DurationPlan(total_seconds=shot.estimated_duration),
            keyframe=ClimaxKeyframe(source_state="start", description="主体清晰的稳定状态"),
        )

    result = enrich_scene_plan(plan, bible, shot_enricher=fake_enricher)
    check(any(issue.category == "continuity" for issue in result.issues), "发现相邻镜头连续性冲突")
    markdown = format_detailed_storyboard_markdown(result)
    check("详细分镜表" in markdown and "主体清晰的稳定状态" in markdown, "输出详细传统分镜表和定格帧")
    check("连续性问题" in markdown, "Markdown 展示连续性问题")


def main():
    test_optional_states_and_round_trip()
    test_enrich_shot_with_optional_states()
    test_enrichment_orchestration_and_failure_isolation()
    test_continuity_validation_and_markdown()
    print("\n结论：详细分镜层测试全部通过 ✅")


if __name__ == "__main__":
    main()
