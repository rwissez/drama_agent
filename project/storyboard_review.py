# -*- coding: utf-8 -*-
"""专业粗分镜审查与最多一次的自动修订编排。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Callable, Dict, List, Optional

from domain.models import StoryBible
from domain.script_structure import PreprocessResult
from domain.storyboard import ScenePlan
from storyboard_examples import REVIEW_STORYBOARD_FEWSHOT, REWRITE_STORYBOARD_GUIDANCE


DIMENSIONS = (
    "narrative_completeness",
    "shot_logic",
    "rhythm",
    "performance",
    "continuity",
    "visual_expression",
    "shootability",
)
REWRITE_THRESHOLD = 55


@dataclass
class ReviewIssue:
    severity: str
    dimension: str
    issue_type: str
    message: str
    instruction: str
    shot_ids: List[str] = field(default_factory=list)
    source_node_ids: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict) -> "ReviewIssue":
        return cls(
            severity=str(data.get("severity") or "warning"),
            dimension=str(data.get("dimension") or "shot_logic"),
            issue_type=str(data.get("issue_type") or "quality_issue"),
            message=str(data.get("message") or "").strip(),
            instruction=str(data.get("instruction") or "").strip(),
            shot_ids=[str(item) for item in data.get("shot_ids") or []],
            source_node_ids=[str(item) for item in data.get("source_node_ids") or []],
        )


@dataclass
class StoryboardReview:
    scores: Dict[str, int]
    issues: List[ReviewIssue] = field(default_factory=list)
    summary: str = ""

    def __post_init__(self) -> None:
        if set(self.scores) != set(DIMENSIONS):
            missing = sorted(set(DIMENSIONS) - set(self.scores))
            extra = sorted(set(self.scores) - set(DIMENSIONS))
            raise ValueError(f"review dimensions mismatch; missing={missing}, extra={extra}")
        self.scores = {name: int(self.scores[name]) for name in DIMENSIONS}
        if any(score < 0 or score > 10 for score in self.scores.values()):
            raise ValueError("review dimension score must be between 0 and 10")

    @property
    def total_score(self) -> int:
        return sum(self.scores.values())

    def to_dict(self) -> Dict:
        data = asdict(self)
        data["total_score"] = self.total_score
        return data

    @classmethod
    def from_dict(cls, data: Dict) -> "StoryboardReview":
        return cls(
            scores=dict(data.get("scores") or {}),
            issues=[ReviewIssue.from_dict(item) for item in data.get("issues") or []],
            summary=str(data.get("summary") or "").strip(),
        )


@dataclass
class ReviewBundle:
    initial_plan: ScenePlan
    initial_review: StoryboardReview
    rewrite_triggered: bool = False
    revised_plan: Optional[ScenePlan] = None
    final_review: Optional[StoryboardReview] = None
    selected_version: str = "initial"
    needs_manual_review: bool = False
    error: str = ""

    def to_dict(self) -> Dict:
        return {
            "initial_plan": self.initial_plan.to_dict(),
            "initial_review": self.initial_review.to_dict(),
            "rewrite_triggered": self.rewrite_triggered,
            "revised_plan": self.revised_plan.to_dict() if self.revised_plan else None,
            "final_review": (self.final_review or self.initial_review).to_dict(),
            "selected_version": self.selected_version,
            "needs_manual_review": self.needs_manual_review,
            "error": self.error,
        }

    @property
    def selected_plan(self) -> ScenePlan:
        if self.selected_version == "revised" and self.revised_plan is not None:
            return self.revised_plan
        return self.initial_plan


def should_rewrite(review: StoryboardReview) -> bool:
    if review.total_score < REWRITE_THRESHOLD:
        return True
    return any(
        issue.severity == "critical" and issue.issue_type == "plot_omission"
        for issue in review.issues
    )


def run_hard_checks(plan: ScenePlan, preprocess: PreprocessResult, bible: StoryBible) -> List[ReviewIssue]:
    issues: List[ReviewIssue] = []
    for error in plan.validate(preprocess, bible):
        issue_type = "plot_omission" if error.startswith("uncovered source nodes:") else "invalid_reference"
        source_ids = [item.strip() for item in error.split(":", 1)[1].split(",")] if issue_type == "plot_omission" else []
        issues.append(ReviewIssue(
            severity="critical",
            dimension="narrative_completeness" if issue_type == "plot_omission" else "continuity",
            issue_type=issue_type,
            message=error,
            instruction="补齐遗漏原文并保持叙事顺序" if issue_type == "plot_omission" else "修正未知或不一致的引用",
            source_node_ids=source_ids,
        ))
    for shot in plan.shots:
        if shot.estimated_duration <= 0:
            issues.append(ReviewIssue(
                severity="critical", dimension="shootability", issue_type="invalid_duration",
                message=f"镜头 {shot.id} 时长必须大于 0",
                instruction="为镜头设置可执行的正数时长", shot_ids=[shot.id],
                source_node_ids=list(shot.source_node_ids),
            ))
    return issues


def _review_payload(plan: ScenePlan, preprocess: PreprocessResult, bible: StoryBible) -> Dict:
    scene = next(item for item in preprocess.scenes if item.id == plan.scene_id)
    node_ids = set(scene.node_ids)
    return {
        "story": {"title": bible.title, "tone": bible.tone, "themes": bible.themes},
        "source_nodes": [asdict(item) for item in preprocess.nodes if item.id in node_ids],
        "scene_plan": plan.to_dict(),
    }


def review_storyboard(
    plan: ScenePlan,
    preprocess: PreprocessResult,
    bible: StoryBible,
    chat_json_fn: Callable,
) -> StoryboardReview:
    system = """你是独立的电影分镜审查者，只审查，不改写分镜。按七个维度各给 0-10 分：
narrative_completeness 叙事完整性、shot_logic 镜头合理性、rhythm 节奏、performance 表演、continuity 连续性、visual_expression 视觉表现、shootability 可拍摄性。
问题必须引用输入中真实的 shot_ids 和 source_node_ids，并给出可以执行的修改指令。关键剧情遗漏使用 issue_type=plot_omission、severity=critical。
输出合法 JSON：{"scores":{"narrative_completeness":8,"shot_logic":8,"rhythm":8,"performance":8,"continuity":8,"visual_expression":8,"shootability":8},"issues":[{"severity":"critical|warning|info","dimension":"七个维度之一","issue_type":"plot_omission|continuity_break|unshootable_shot|quality_issue","shot_ids":["shot-id"],"source_node_ids":["node-id"],"message":"问题","instruction":"修改指令"}],"summary":"总评"}""" + REVIEW_STORYBOARD_FEWSHOT
    data = chat_json_fn(system, json.dumps(_review_payload(plan, preprocess, bible), ensure_ascii=False), tag="review_storyboard") or {}
    review = StoryboardReview.from_dict(data)
    valid_shots = {item.id for item in plan.shots}
    scene = next(item for item in preprocess.scenes if item.id == plan.scene_id)
    valid_nodes = set(scene.node_ids)
    for issue in review.issues:
        if any(item not in valid_shots for item in issue.shot_ids):
            raise ValueError("review references unknown shot")
        if any(item not in valid_nodes for item in issue.source_node_ids):
            raise ValueError("review references unknown source node")
    hard = run_hard_checks(plan, preprocess, bible)
    review.issues = hard + review.issues
    return review


def build_storyboard_rewrite_prompt(
    base_system: str,
    base_user: str,
    plan: ScenePlan,
    review: StoryboardReview,
) -> tuple[str, str]:
    """把可定位审查意见转换成一次完整重写所需的提示词。"""
    system = str(base_system or "") + "\n\n" + REWRITE_STORYBOARD_GUIDANCE
    user = (
        str(base_user or "")
        + "\n\n初版 ScenePlan："
        + json.dumps(plan.to_dict(), ensure_ascii=False)
        + "\n审查报告："
        + json.dumps(review.to_dict(), ensure_ascii=False)
    )
    return system, user


def run_review_rewrite_loop(
    initial_plan: ScenePlan,
    preprocess: PreprocessResult,
    bible: StoryBible,
    reviewer: Callable[[ScenePlan, PreprocessResult, StoryBible], StoryboardReview],
    rewriter: Callable[[ScenePlan, StoryboardReview, PreprocessResult, StoryBible], ScenePlan],
) -> ReviewBundle:
    try:
        initial_review = reviewer(initial_plan, preprocess, bible)
    except Exception as exc:
        fallback = StoryboardReview(scores={name: 0 for name in DIMENSIONS}, summary="审查失败")
        return ReviewBundle(initial_plan, fallback, needs_manual_review=True, error=str(exc))
    bundle = ReviewBundle(initial_plan, initial_review, final_review=initial_review)
    if not should_rewrite(initial_review):
        return bundle
    bundle.rewrite_triggered = True
    try:
        revised = rewriter(initial_plan, initial_review, preprocess, bible)
        errors = revised.validate(preprocess, bible)
        if errors:
            raise ValueError("; ".join(errors))
        final_review = reviewer(revised, preprocess, bible)
    except Exception as exc:
        bundle.needs_manual_review = True
        bundle.error = str(exc)
        return bundle
    bundle.revised_plan = revised
    bundle.final_review = final_review
    bundle.selected_version = "revised"
    bundle.needs_manual_review = should_rewrite(final_review)
    return bundle
