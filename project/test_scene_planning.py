# -*- coding: utf-8 -*-
"""戏剧节拍与粗分镜规划测试（零 API）。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")

from domain.models import CharacterProfile, LocationProfile, PropProfile, ScriptClassification, StoryBible
from domain.storyboard import CoarseShot, DramaticBeat, ScenePlan
from preprocessing.parser import preprocess_script
from plugins.analyze_scene_beats import ScenePlanningError, analyze_scene_beats
from plugins.make_coarse_storyboard import make_coarse_storyboard
from scene_planning import format_scene_plan_markdown, plan_scene


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"[✓] {label}")


SCRIPT = """1-1 旧宅客厅 [深夜] [内]
人物：林岚，周明
△门外雷声炸响。林岚握紧旧照片。
林岚（压低声音）：你终于来了。
沉默三秒。
周明：照片不是我放的。
"""


def fixtures():
    parsed = preprocess_script(SCRIPT)
    bible = StoryBible(
        title="雨夜来客",
        classification=ScriptClassification(primary_type="话剧电影化", director_strategy_id="stage_to_cinematic_v1"),
        characters=[
            CharacterProfile(id="char-lin", name="林岚"),
            CharacterProfile(id="char-zhou", name="周明"),
        ],
        locations=[LocationProfile(id="loc-house", name="旧宅客厅")],
        props=[PropProfile(id="prop-photo", name="旧照片")],
    )
    node_ids = [node.id for node in parsed.nodes]
    dialogue_nodes = [node for node in parsed.nodes if node.node_type == "dialogue"]
    beat = DramaticBeat(
        id="beat-1", order=1, objective_character_id="char-lin",
        objective="逼周明说出真相", conflict="周明否认", event="林岚质问周明",
        emotional_change="克制转为逼迫", information_change="周明否认放置照片",
        source_node_ids=node_ids,
    )
    shots = [
        CoarseShot(
            id="shot-1", beat_id="beat-1", order=1,
            source_node_ids=node_ids[:3], narrative_purpose="建立空间与压力",
            visible_character_ids=["char-lin"], prop_ids=["prop-photo"],
            location_id="loc-house", primary_action="林岚握紧旧照片",
            shot_size="中景", camera_angle="平视", movement_candidate="缓慢推镜",
            estimated_duration=4.0,
        ),
        CoarseShot(
            id="shot-2", beat_id="beat-1", order=2,
            source_node_ids=node_ids[3:], narrative_purpose="完成质问与否认",
            visible_character_ids=["char-lin", "char-zhou"], prop_ids=["prop-photo"],
            location_id="loc-house", primary_action="周明沉默后否认",
            shot_size="近景", camera_angle="过肩", movement_candidate="固定",
            dialogue="照片不是我放的。", speaker_id="char-zhou",
            silence_seconds=3.0, estimated_duration=7.0,
        ),
    ]
    return parsed, bible, beat, shots, dialogue_nodes


def test_models_round_trip_and_validation():
    parsed, bible, beat, shots, _ = fixtures()
    plan = ScenePlan(scene_id=parsed.scenes[0].id, beats=[beat], shots=shots)
    restored = ScenePlan.from_dict(plan.to_dict())
    check(restored == plan, "ScenePlan 可序列化往返")
    check(plan.validate(parsed, bible) == [], "合法场次规划通过校验")

    invalid = ScenePlan.from_dict(plan.to_dict())
    invalid.shots[1].order = 1
    invalid.shots[0].visible_character_ids = ["char-missing"]
    invalid.shots[0].source_node_ids = ["node-missing"]
    invalid.shots[0].speaker_id = "char-zhou"
    invalid.shots[0].dialogue = "一句台词"
    errors = invalid.validate(parsed, bible)
    check(any("duplicate shot order" in item for item in errors), "检测重复镜头顺序")
    check(any("unknown character" in item for item in errors), "检测未知人物引用")
    check(any("unknown source node" in item for item in errors), "检测未知源节点引用")

    uncovered = ScenePlan(scene_id=parsed.scenes[0].id, beats=[beat], shots=[shots[0]])
    check(any("uncovered source nodes" in item for item in uncovered.validate(parsed, bible)), "检测未覆盖源节点")


def test_beat_analyzer():
    parsed, bible, _, _, _ = fixtures()
    scene = parsed.scenes[0]
    nodes = [node for node in parsed.nodes if node.id in scene.node_ids]
    calls = []

    def fake_chat(system_prompt, user_content, tag=""):
        calls.append((system_prompt, user_content, tag))
        return {"beats": [{
            "order": 1,
            "objective_character_id": "char-lin",
            "objective": "迫使周明回应",
            "conflict": "周明沉默并否认",
            "event": "林岚以旧照片质问",
            "emotional_change": "压抑转为对抗",
            "information_change": "周明否认放置照片",
            "source_node_ids": [node.id for node in nodes],
        }]}

    beats = analyze_scene_beats(scene, nodes, bible, chat_json_fn=fake_chat)
    check(len(beats) == 1 and beats[0].id.startswith("beat-"), "节拍分析生成稳定节拍模型")
    prompt = calls[0][0] + calls[0][1]
    check(scene.id in prompt and nodes[0].id in prompt, "节拍 Prompt 包含场次和节点 ID")
    check("char-lin" in prompt and "话剧电影化" in prompt, "节拍 Prompt 包含实体和电影化策略")
    check(calls[0][2] == "analyze_scene_beats", "节拍调用具有日志标签")

    def bad_chat(*args, **kwargs):
        return {"beats": [{"order": 1, "source_node_ids": ["node-unknown"]}]}

    try:
        analyze_scene_beats(scene, nodes, bible, chat_json_fn=bad_chat)
    except ScenePlanningError as exc:
        check("unknown source node" in str(exc), "拒绝节拍中的未知节点")
    else:
        raise AssertionError("未知节点应拒绝")

    try:
        analyze_scene_beats(scene, nodes, bible, chat_json_fn=lambda *args, **kwargs: {"beats": []})
    except ScenePlanningError:
        check(True, "拒绝空节拍结果")
    else:
        raise AssertionError("空节拍应拒绝")


def test_coarse_storyboard_generator():
    parsed, bible, beat, _, _ = fixtures()
    scene = parsed.scenes[0]
    nodes = [node for node in parsed.nodes if node.id in scene.node_ids]
    calls = []

    def fake_chat(system_prompt, user_content, tag=""):
        calls.append((system_prompt, user_content, tag))
        return {"shots": [{
            "order": 1,
            "beat_id": beat.id,
            "source_node_ids": [node.id for node in nodes],
            "narrative_purpose": "建立压迫并完成质问",
            "visible_character_ids": ["char-lin", "char-zhou"],
            "prop_ids": ["prop-photo"],
            "location_id": "loc-house",
            "primary_action": "林岚握紧照片逼问，周明否认",
            "shot_size": "MEDIUM",
            "camera_angle": "eye_level",
            "movement_candidate": "slow_push_in",
            "dialogue": "照片不是我放的。",
            "speaker_id": "char-zhou",
            "silence_seconds": 3,
            "estimated_duration": 8,
        }]}

    shots = make_coarse_storyboard(scene, nodes, [beat], bible, chat_json_fn=fake_chat)
    check(len(shots) == 1 and shots[0].id.startswith("shot-"), "粗分镜生成稳定镜头模型")
    check(shots[0].shot_size == "中景" and shots[0].camera_angle == "平视", "规范化景别和机位枚举")
    check(shots[0].movement_candidate == "缓慢推镜", "规范化运镜候选")
    prompt = calls[0][0] + calls[0][1]
    check("每镜头只含一个主要动作" in prompt and beat.id in prompt, "粗分镜 Prompt 包含拆镜规则和节拍 ID")
    check(calls[0][2] == "make_coarse_storyboard", "粗分镜调用具有日志标签")

    system_prompt = calls[0][0]
    check("情绪反转拆镜示例" in system_prompt, "粗分镜 Prompt 包含情绪反转的多镜正例")
    check("线索揭示与相邻镜连续示例" in system_prompt, "粗分镜 Prompt 包含线索揭示和相邻连续性正例")
    check("错误合并" in system_prompt and "断轴" in system_prompt, "粗分镜 Prompt 同时说明合并动作与断轴反例")

    def bad_entity(*args, **kwargs):
        data = fake_chat("", "")
        data["shots"][0]["visible_character_ids"] = ["char-missing"]
        return data

    try:
        make_coarse_storyboard(scene, nodes, [beat], bible, chat_json_fn=bad_entity)
    except ScenePlanningError as exc:
        check("unknown character" in str(exc), "拒绝粗分镜中的未知实体")
    else:
        raise AssertionError("未知实体应拒绝")


def test_coarse_storyboard_rejects_unknown_primary_subject():
    parsed, bible, beat, _, _ = fixtures()
    scene = parsed.scenes[0]
    nodes = [node for node in parsed.nodes if node.id in scene.node_ids]

    def fake_chat(*args, **kwargs):
        return {"shots": [{
            "order": 1, "beat_id": beat.id,
            "source_node_ids": [node.id for node in nodes],
            "narrative_purpose": "发现线索",
            "visible_character_ids": ["char-lin"],
            "primary_subject_ids": ["char-missing"],
            "subject_focus": "未知人物", "subject_priority": "主体保持清晰",
            "prop_ids": ["prop-photo"], "location_id": "loc-house",
            "primary_action": "抬头", "shot_size": "近景", "camera_angle": "平视",
            "movement_candidate": "固定", "dialogue": None, "speaker_id": None,
            "silence_seconds": 0, "estimated_duration": 4,
        }]}

    try:
        make_coarse_storyboard(scene, nodes, [beat], bible, chat_json_fn=fake_chat)
    except ScenePlanningError as exc:
        assert "unknown primary subject" in str(exc)
    else:
        raise AssertionError("未知主主体应拒绝")


def test_coarse_storyboard_repairs_empty_first_result():
    parsed, bible, beat, _, _ = fixtures()
    scene = parsed.scenes[0]
    nodes = [node for node in parsed.nodes if node.id in scene.node_ids]
    calls = []

    def flaky_chat(system_prompt, user_content, tag=""):
        calls.append(user_content)
        if len(calls) == 1:
            return {"shots": []}
        return {"shots": [{
            "order": 1, "beat_id": beat.id,
            "source_node_ids": [node.id for node in nodes],
            "narrative_purpose": "完整覆盖当前视觉节拍",
            "visible_character_ids": ["char-lin", "char-zhou"],
            "prop_ids": ["prop-photo"], "location_id": "loc-house",
            "primary_action": "林岚举起旧照片逼问周明",
            "shot_size": "中景", "camera_angle": "平视",
            "movement_candidate": "缓慢推镜", "dialogue": None,
            "speaker_id": None, "silence_seconds": 0, "estimated_duration": 5,
        }]}

    shots = make_coarse_storyboard(scene, nodes, [beat], bible, chat_json_fn=flaky_chat)
    check(len(shots) == 1 and len(calls) == 2, "粗分镜空结果会携带校验意见自动重试")
    check("上一次" in calls[1] and "视觉节拍" in calls[1], "语义重试明确要求逐视觉节拍拆镜")


def test_coarse_storyboard_retries_uncovered_nodes_instead_of_appending():
    parsed, bible, beat, _, _ = fixtures()
    scene = parsed.scenes[0]
    nodes = [node for node in parsed.nodes if node.id in scene.node_ids]

    def row(node_ids, action="按原文推进"):
        return {
            "order": 1, "beat_id": beat.id, "source_node_ids": node_ids,
            "narrative_purpose": "保持叙事顺序", "visible_character_ids": ["char-lin"],
            "primary_subject_ids": ["char-lin"], "subject_focus": "林岚",
            "subject_priority": "人物保持清晰", "prop_ids": [], "location_id": "loc-house",
            "primary_action": action, "shot_size": "中景", "camera_angle": "平视",
            "movement_candidate": "固定", "dialogue": None, "speaker_id": None,
            "silence_seconds": 0, "estimated_duration": 4,
        }

    calls = []
    def repaired_chat(system_prompt, user_content, tag=""):
        calls.append(user_content)
        if len(calls) == 1:
            return {"shots": [row([node.id for node in nodes[1:]])]}
        return {"shots": [row([node.id for node in nodes], "重试后完整覆盖")]}

    shots = make_coarse_storyboard(scene, nodes, [beat], bible, chat_json_fn=repaired_chat)
    check(len(calls) == 2 and shots[0].primary_action == "重试后完整覆盖", "遗漏节点触发完整结果重试")
    check(nodes[0].id in calls[1] and "遗漏" in calls[1], "重试意见包含遗漏节点")

    calls = []
    def still_missing(system_prompt, user_content, tag=""):
        calls.append(user_content)
        return {"shots": [row([node.id for node in nodes[1:]])]}

    try:
        make_coarse_storyboard(scene, nodes, [beat], bible, chat_json_fn=still_missing)
    except ScenePlanningError as exc:
        check("uncovered source nodes" in str(exc) and len(calls) == 2, "二次遗漏明确报错且不追加伪镜头")
    else:
        raise AssertionError("二次遗漏应拒绝")


def test_scene_orchestration():
    parsed, bible, beat, shots, _ = fixtures()
    calls = []

    def beat_analyzer(scene, nodes, story_bible):
        calls.append(("beats", scene.id, len(nodes)))
        return [beat]

    def shot_generator(scene, nodes, beats, story_bible):
        calls.append(("shots", scene.id, len(beats)))
        return shots

    plan = plan_scene(
        parsed.scenes[0].id, parsed, bible,
        beat_analyzer=beat_analyzer, shot_generator=shot_generator,
    )
    check([item[0] for item in calls] == ["beats", "shots"], "按节拍后粗分镜的顺序编排")
    check(plan.scene_id == parsed.scenes[0].id and len(plan.shots) == 2, "生成完整 ScenePlan")
    markdown = format_scene_plan_markdown(plan)
    check("粗分镜审核表" in markdown and "林岚握紧旧照片" in markdown, "输出传统粗分镜 Markdown 表")
    check(markdown.index("shot-1") < markdown.index("shot-2"), "粗分镜按顺序输出")

    try:
        plan_scene("scene-missing", parsed, bible, beat_analyzer, shot_generator)
    except ScenePlanningError:
        check(True, "拒绝规划不存在的场次")
    else:
        raise AssertionError("不存在场次应拒绝")

    def invalid_shots(*args):
        return shots[:1]

    try:
        plan_scene(parsed.scenes[0].id, parsed, bible, beat_analyzer, invalid_shots)
    except ScenePlanningError as exc:
        check("uncovered source nodes" in str(exc), "编排层拒绝未通过校验的规划")
    else:
        raise AssertionError("无效规划应拒绝")


def main():
    test_models_round_trip_and_validation()
    test_beat_analyzer()
    test_coarse_storyboard_generator()
    test_coarse_storyboard_repairs_empty_first_result()
    test_coarse_storyboard_retries_uncovered_nodes_instead_of_appending()
    test_scene_orchestration()
    print("\n结论：场次规划测试全部通过 ✅")


if __name__ == "__main__":
    main()
