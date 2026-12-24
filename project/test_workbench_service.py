# -*- coding: utf-8 -*-
import sys,tempfile
sys.stdout.reconfigure(encoding="utf-8")
from project_store import ProjectRepository
from workbench_service import WorkbenchService


def test_structured_shot_edit_invalidates_compiled_prompt():
    with tempfile.TemporaryDirectory() as temp:
        repo = ProjectRepository(temp)
        initial = {"title": "测试", "story_bible": {}, "preprocess": {"nodes": [], "scenes": []}}
        service = WorkbenchService(repo, lambda script, mode: initial)
        project_id = service.create_project("剧本", "film")["project_id"]
        repo.write_artifact(project_id, "enriched_scenes", "scene-1", {
            "scene_id": "scene-1", "shots": [{
                "id": "shot-1", "display_id": "S001-SH001",
                "subjects": {"primary_subject_ids": ["char-a"], "subject_action": "抬头"},
                "composition": {}, "timeline": [], "camera": {}, "lighting": {}, "audio": {},
                "continuity": {}, "negative_constraints": [],
            }],
        })
        repo.write_artifact(project_id, "compiled_prompts", "scene-1", [{"shot_id": "shot-1"}])
        updated = service.update_enriched_shot(
            project_id, "scene-1", "shot-1", {"subjects": {"subject_action": "缓慢抬头"}}
        )
        assert updated["subjects"]["subject_action"] == "缓慢抬头"
        assert updated["subjects"]["primary_subject_ids"] == ["char-a"]
        assert repo.read_artifact(project_id, "compiled_prompts", "scene-1") is None
        try:
            service.update_enriched_shot(project_id, "scene-1", "shot-1", {"id": "changed"})
        except ValueError as exc:
            assert "not editable" in str(exc)
        else:
            raise AssertionError("内部镜头 ID 不得编辑")

def check(x,l):
    if not x: raise AssertionError(l)
    print(f"[✓] {l}")

def main():
  with tempfile.TemporaryDirectory() as temp:
    repo=ProjectRepository(temp)
    initial={"title":"测试项目","story_bible":{"characters":[],"locations":[],"props":[]},"preprocess":{"nodes":[],"scenes":[{"id":"scene-1","order":1,"node_ids":[]}]},"rule_audit":{"macro_analysis":[{"id":"builtin-film"}]}}
    service=WorkbenchService(repo, initializer=lambda script,mode:initial)
    project=service.create_project("剧本", "film")
    pid=project["project_id"]
    check(repo.get(pid)["status"]=="analyzed", "创建项目后保存初始分析")
    check(repo.get(pid)["rule_audit"]["macro_analysis"][0]["id"]=="builtin-film", "创建项目保存宏观分析规则审计")
    plan={"scene_id":"scene-1","beats":[],"shots":[],"revision":1,"status":"draft"}
    saved=service.save_coarse_draft(pid,"scene-1",plan)
    check(saved["revision"]==1 and saved["status"]=="draft", "保存草稿不增加修订号")
    invalid={"scene_id":"scene-1","beats":[],"shots":[{"id":"x","beat_id":"missing","source_node_ids":[],"shot_size":"错误景别","camera_angle":"平视"}]}
    try: service.save_coarse_draft(pid,"scene-1",invalid)
    except Exception as exc: check(bool(getattr(exc,"details",{}).get("field_errors")),"非法草稿返回字段级错误且拒绝保存")
    else: raise AssertionError("非法草稿应拒绝")
    reviewed=service.review_scene(pid,"scene-1")
    check(reviewed["revision"]==2 and reviewed["status"]=="reviewed", "审核锁定递增修订号")
    service.repository.write_artifact(pid,"enriched_scenes","scene-1",{"old":True})
    service.repository.write_artifact(pid,"compiled_prompts","scene-1",{"old":True})
    service.repository.write_artifact(pid,"storyboard_reviews","scene-1",{"old":True})
    service.repository.write_artifact(pid,"shot_asset_bindings","scene-1",{"bindings":{"shot-1":{"shot_id":"shot-1"}}})
    service.save_coarse_draft(pid,"scene-1",dict(plan, editor_note="changed"))
    check(repo.read_artifact(pid,"enriched_scenes","scene-1") is None and repo.read_artifact(pid,"compiled_prompts","scene-1") is None, "修改审核后粗分镜使下游失效")
    check(repo.read_artifact(pid,"storyboard_reviews","scene-1") is None and repo.read_artifact(pid,"shot_asset_bindings","scene-1") is None, "修改审核后粗分镜清除旧审查与旧素材绑定")
    try: service.enrich_reviewed_scene(pid,"scene-1",lambda plan: {})
    except ValueError: check(True,"未审核草稿禁止丰富")
    else: raise AssertionError("应阻止丰富")
    service.review_scene(pid,"scene-1")
    enriched=service.enrich_reviewed_scene(pid,"scene-1",lambda plan:{"scene_id":"scene-1","shots":[]})
    compiled=service.compile_enriched_scene(pid,"scene-1",lambda data:[{"shot_id":"s1"}])
    check(enriched["scene_id"]=="scene-1" and compiled[0]["shot_id"]=="s1", "审核后可以丰富并编译")
  print("\n结论：工作台生命周期测试全部通过 ✅")
if __name__=="__main__": main()
