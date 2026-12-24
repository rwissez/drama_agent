# -*- coding: utf-8 -*-
"""视觉细化的持久化、审核门禁与下游失效规则。"""
import tempfile

from project_store import ProjectRepository
from workbench_service import WorkbenchService


def _initial_project():
    return {
        "title": "视觉细化测试",
        "story_bible": {
            "characters": [{"id": "char-a", "name": "阿青"}],
            "locations": [{"id": "loc-room", "name": "温室"}],
            "props": [{"id": "prop-phone", "name": "旧电话"}],
        },
        "preprocess": {
            "nodes": [{
                "id": "node-1", "order": 1, "node_type": "action",
                "raw_text": "阿青握住旧电话。", "text": "阿青握住旧电话。",
                "source_start": 0, "source_end": 9, "parser_confidence": 1.0,
            }],
            "scenes": [{"id": "scene-1", "order": 1, "node_ids": ["node-1"]}],
        },
    }


def _draft(status="draft"):
    return {
        "scene_id": "scene-1",
        "mode": "standard",
        "target_duration": 12,
        "status": status,
        "revision": 1,
        "items": [{
            "id": "el-1",
            "kind": "silent_hold",
            "source_node_ids": ["node-1"],
            "character_ids": ["char-a"],
            "location_ids": ["loc-room"],
            "prop_ids": ["prop-phone"],
            "source_basis": "阿青握住旧电话。",
            "expansion_reason": "保留人物犹豫的表演空间",
            "visual_action": "阿青握住旧电话，停顿并缓慢呼吸。",
            "dialogue": "",
            "estimated_duration": 4,
        }],
    }


def test_repository_accepts_elaboration_and_new_model_routes():
    with tempfile.TemporaryDirectory() as temp:
        repo = ProjectRepository(temp)
        project_id = repo.create("阿青握住旧电话。", "film")["project_id"]
        repo.write_artifact(project_id, "elaborations", "scene-1", _draft())
        assert repo.read_artifact(project_id, "elaborations", "scene-1")["items"][0]["id"] == "el-1"
        config = repo.save_configuration(project_id, {
            "route_overrides": {
                "script_elaboration": {"primary_profile_id": "deepseek"},
                "shot_revision": {"primary_profile_id": "deepseek"},
            }
        })
        assert set(config["route_overrides"]) == {"script_elaboration", "shot_revision"}


def test_elaboration_requires_review_and_modification_invalidates_downstream():
    with tempfile.TemporaryDirectory() as temp:
        repo = ProjectRepository(temp)
        service = WorkbenchService(repo, lambda script, mode: _initial_project())
        project_id = service.create_project("阿青握住旧电话。", "film")["project_id"]

        saved = service.save_elaboration_draft(project_id, "scene-1", _draft())
        assert saved["status"] == "draft"
        try:
            service.get_reviewed_elaboration(project_id, "scene-1")
        except ValueError as exc:
            assert "review" in str(exc).lower()
        else:
            raise AssertionError("未锁定的视觉细化不能进入分镜生成")

        reviewed = service.review_elaboration(project_id, "scene-1")
        assert reviewed["status"] == "reviewed"
        assert reviewed["revision"] == 2
        assert service.get_reviewed_elaboration(project_id, "scene-1")["items"][0]["id"] == "el-1"

        for kind in (
            "scene_plans", "storyboard_reviews", "enriched_scenes",
            "compiled_prompts", "shot_asset_bindings",
        ):
            repo.write_artifact(project_id, kind, "scene-1", {"old": True})

        changed = _draft()
        changed["items"][0]["estimated_duration"] = 5
        service.save_elaboration_draft(project_id, "scene-1", changed)
        for kind in (
            "scene_plans", "storyboard_reviews", "enriched_scenes",
            "compiled_prompts", "shot_asset_bindings",
        ):
            assert repo.read_artifact(project_id, kind, "scene-1") is None


if __name__ == "__main__":
    test_repository_accepts_elaboration_and_new_model_routes()
    test_elaboration_requires_review_and_modification_invalidates_downstream()
    print("视觉细化工作流测试通过")
