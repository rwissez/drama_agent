# -*- coding: utf-8 -*-
"""专业分镜审查与单次重写闭环测试（零 API）。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")

from domain.models import CharacterProfile, LocationProfile, ScriptClassification, StoryBible
from domain.storyboard import CoarseShot, DramaticBeat, ScenePlan
from preprocessing.parser import preprocess_script
from storyboard_review import (
    ReviewIssue,
    StoryboardReview,
    review_storyboard,
    run_hard_checks,
    run_review_rewrite_loop,
    should_rewrite,
    build_storyboard_rewrite_prompt,
)


DIMENSIONS = {
    "narrative_completeness": 8,
    "shot_logic": 8,
    "rhythm": 8,
    "performance": 8,
    "continuity": 8,
    "visual_expression": 8,
    "shootability": 8,
}


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"[✓] {label}")


def fixtures():
    parsed = preprocess_script("""1-1 旧宅客厅 [深夜] [内]
人物：林岚
△林岚握紧照片。
林岚：你终于来了。
""")
    bible = StoryBible(
        title="雨夜来客",
        classification=ScriptClassification(primary_type="悬疑"),
        characters=[CharacterProfile(id="char-lin", name="林岚")],
        locations=[LocationProfile(id="loc-house", name="旧宅客厅")],
    )
    node_ids = list(parsed.scenes[0].node_ids)
    beat = DramaticBeat(
        id="beat-1", order=1, objective_character_id="char-lin",
        objective="等待来客", conflict="对方迟到", event="林岚质问",
        source_node_ids=node_ids,
    )
    shot = CoarseShot(
        id="shot-1", beat_id="beat-1", order=1,
        source_node_ids=node_ids, narrative_purpose="建立质问",
        visible_character_ids=["char-lin"], primary_subject_ids=["char-lin"],
        subject_focus="林岚和手中照片", location_id="loc-house",
        primary_action="林岚握紧照片并质问", dialogue="你终于来了。",
        speaker_id="char-lin", estimated_duration=5,
    )
    return parsed, bible, ScenePlan(scene_id=parsed.scenes[0].id, beats=[beat], shots=[shot])


def make_review(total=56, issues=None):
    quotient, remainder = divmod(total, 7)
    scores = {name: quotient + (1 if index < remainder else 0) for index, name in enumerate(DIMENSIONS)}
    return StoryboardReview(scores=scores, issues=issues or [], summary="审查完成")


def test_review_domain():
    parsed, bible, plan = fixtures()
    check(not should_rewrite(make_review(55)), "55 分且无关键遗漏不触发重写")
    check(should_rewrite(make_review(54)), "54 分触发重写")
    omission = ReviewIssue(
        severity="critical", dimension="narrative_completeness", issue_type="plot_omission",
        shot_ids=["shot-1"], source_node_ids=[parsed.scenes[0].node_ids[0]],
        message="关键线索缺失", instruction="补回照片特写",
    )
    check(should_rewrite(make_review(70, [omission])), "关键剧情遗漏覆盖高分并触发重写")
    restored = StoryboardReview.from_dict(make_review(54, [omission]).to_dict())
    check(restored.total_score == 54 and restored.issues[0].shot_ids == ["shot-1"], "审查报告可序列化并保留定位")

    broken = ScenePlan.from_dict(plan.to_dict())
    broken.shots[0].estimated_duration = -1
    broken.shots[0].speaker_id = "char-missing"
    hard = run_hard_checks(broken, parsed, bible)
    check(any(item.issue_type == "invalid_reference" for item in hard), "硬检查定位未知实体引用")
    check(any(item.issue_type == "invalid_duration" for item in hard), "硬检查拒绝负时长")


def test_model_review_and_loop():
    parsed, bible, plan = fixtures()
    captured = {}
    response = {
        "scores": DIMENSIONS,
        "issues": [],
        "summary": "结构完整",
    }
    def review_call(system, user, tag=""):
        captured["system"] = system
        return response
    review = review_storyboard(plan, parsed, bible, review_call)
    check(review.total_score == 56, "模型审查解析七维分数")
    check("逐镜定位示例" in captured["system"], "审查 Prompt 包含逐镜定位示例")
    check("动作捆绑" in captured["system"] and "相邻镜连续" in captured["system"], "审查 Prompt 明确检查动作捆绑和相邻连续性")

    reviewer_scores = [54, 52]
    calls = {"review": 0, "rewrite": 0}
    def reviewer(current, preprocess, story):
        score = reviewer_scores[calls["review"]]
        calls["review"] += 1
        return make_review(score)
    def rewriter(current, review, preprocess, story):
        calls["rewrite"] += 1
        revised = ScenePlan.from_dict(current.to_dict())
        revised.shots[0].narrative_purpose = "修订后的质问"
        return revised
    bundle = run_review_rewrite_loop(plan, parsed, bible, reviewer, rewriter)
    check(calls == {"review": 2, "rewrite": 1}, "低分只重写一次并复审一次")
    check(bundle.selected_version == "revised" and bundle.final_review.total_score == 52, "复审仍低分时停止循环并保留修订版")

    calls = {"review": 0, "rewrite": 0}
    accepted = run_review_rewrite_loop(plan, parsed, bible, lambda *args: make_review(55), rewriter)
    check(not accepted.rewrite_triggered and accepted.selected_version == "initial", "达标初版不会调用重写")

    def failed_rewriter(*args):
        raise RuntimeError("模型暂不可用")
    fallback = run_review_rewrite_loop(plan, parsed, bible, lambda *args: make_review(54), failed_rewriter)
    check(fallback.selected_version == "initial" and fallback.needs_manual_review, "重写失败保留初版并转人工")


def test_rewrite_prompt_preserves_good_shots_and_repairs_local_issues():
    parsed, bible, plan = fixtures()
    issue = ReviewIssue(
        severity="warning", dimension="shot_logic", issue_type="quality_issue",
        shot_ids=["shot-1"], source_node_ids=[parsed.scenes[0].node_ids[0]],
        message="动作捆绑", instruction="拆开动作与对白",
    )
    review = make_review(54, [issue])
    system, user = build_storyboard_rewrite_prompt("导演基础规则", "场次输入", plan, review)
    check("完整替代版" in system and "保留未被指出问题的镜头设计" in system, "重写只定向修复并输出完整版本")
    check("相邻镜连续" in system and "source_node_ids" in system, "重写完成连续性与原文覆盖复核")
    check("shot-1" in user and "动作捆绑" in user, "重写输入携带可定位的审查意见")


if __name__ == "__main__":
    test_review_domain()
    test_model_review_and_loop()
    test_rewrite_prompt_preserves_good_shots_and_repairs_local_issues()
    print("\n结论：专业分镜审查测试全部通过 ✅")
