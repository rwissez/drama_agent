# -*- coding: utf-8 -*-
"""项目工作台生命周期与审核门禁。"""
from copy import deepcopy
import inspect
from coarse_editor import normalize_coarse_draft, validate_coarse_draft

class DraftValidationError(ValueError):
    def __init__(self,details):
        super().__init__("coarse draft validation failed"); self.details=details

class ElaborationValidationError(ValueError):
    def __init__(self, details):
        super().__init__("elaboration validation failed")
        self.details = details

class WorkbenchService:
    def __init__(self, repository, initializer):
        self.repository=repository; self.initializer=initializer
    def create_project(self, script, mode, configuration=None):
        accepts_configuration=len(inspect.signature(self.initializer).parameters)>=3
        initial=self.initializer(script,mode,configuration) if configuration is not None and accepts_configuration else self.initializer(script,mode)
        config=configuration or {"knowledge_selection":{"mode":"single","pack_ids":[]},"route_overrides":{}}
        project=self.repository.create(script,mode,{"title":initial.get("title","未命名项目"),**config})
        pid=project["project_id"]
        self.repository.write_document(pid,"story_bible",initial.get("story_bible") or {})
        self.repository.write_document(pid,"preprocess",initial.get("preprocess") or {})
        statuses={x["id"]:"pending" for x in (initial.get("preprocess",{}).get("scenes") or [])}
        return self.repository.save(pid,{
            "status":"analyzed",
            "scene_statuses":statuses,
            "rule_audit":dict(initial.get("rule_audit") or {}),
        })
    def resegment_project(self,project_id,parser):
        """按当前解析规则重建幕次；旧镜头文件保留为本地历史但不再挂载。"""
        source=self.repository.read_script(project_id)
        result=parser(source).to_dict()
        self.repository.write_document(project_id,"preprocess",result)
        statuses={scene["id"]:"pending" for scene in result.get("scenes") or []}
        self.repository.save(project_id,{"status":"analyzed","scene_statuses":statuses,"last_error":""})
        return result

    @staticmethod
    def _elaboration_issue_details(issues):
        rows = []
        for issue in issues or []:
            if hasattr(issue, "to_dict"):
                rows.append(issue.to_dict())
            elif hasattr(issue, "__dict__"):
                rows.append(dict(issue.__dict__))
            elif isinstance(issue, dict):
                rows.append(dict(issue))
            else:
                rows.append({"code": "invalid_elaboration", "message": str(issue)})
        return {"field_errors": rows, "global_errors": []}

    def _validate_elaboration(self, project_id, scene_id, data):
        """Validate with the domain module while keeping persistence independent of Flask."""
        if str(data.get("scene_id") or scene_id) != scene_id:
            raise ElaborationValidationError({
                "field_errors": [{"field": "scene_id", "code": "scene_mismatch", "message": "场次 ID 不一致"}],
                "global_errors": [],
            })
        preprocess_data = self.repository.read_document(project_id, "preprocess") or {}
        if not any(item.get("id") == scene_id for item in preprocess_data.get("scenes") or []):
            raise ValueError("unknown scene")
        try:
            from elaboration import ElaborationPlan, validate_elaboration
            from domain.models import StoryBible
            from domain.script_structure import PreprocessResult
            plan = ElaborationPlan.from_dict(data)
            issues = validate_elaboration(
                plan,
                PreprocessResult.from_dict(preprocess_data),
                StoryBible.from_dict(self.repository.read_document(project_id, "story_bible") or {}),
            )
        except ImportError:
            issues = []
        if issues:
            raise ElaborationValidationError(self._elaboration_issue_details(issues))

    def _invalidate_scene_after_elaboration(self, project_id, scene_id):
        for kind in (
            "scene_plans", "storyboard_reviews", "enriched_scenes",
            "compiled_prompts", "shot_asset_bindings",
        ):
            self.repository.delete_artifact(project_id, kind, scene_id)

    def save_elaboration_draft(self, project_id, scene_id, data):
        payload = deepcopy(data or {})
        payload["scene_id"] = scene_id
        self._validate_elaboration(project_id, scene_id, payload)
        current = self.repository.read_artifact(project_id, "elaborations", scene_id)
        was_reviewed = bool(current and current.get("status") == "reviewed")
        payload["status"] = "draft"
        payload["revision"] = int((current or payload).get("revision", 1) or 1)
        self.repository.write_artifact(
            project_id, "elaborations", scene_id, payload, snapshot=was_reviewed
        )
        if was_reviewed:
            self._invalidate_scene_after_elaboration(project_id, scene_id)
        meta = self.repository.get(project_id)
        statuses = dict(meta.get("scene_statuses") or {})
        statuses[scene_id] = "elaboration_ready"
        self.repository.save(project_id, {"scene_statuses": statuses, "status": "review"})
        return payload

    def review_elaboration(self, project_id, scene_id):
        current = self.repository.read_artifact(project_id, "elaborations", scene_id)
        if not current:
            raise ValueError("elaboration not found")
        self._validate_elaboration(project_id, scene_id, current)
        reviewed = deepcopy(current)
        reviewed["status"] = "reviewed"
        reviewed["revision"] = int(current.get("revision", 1) or 1) + 1
        self.repository.write_artifact(project_id, "elaborations", scene_id, reviewed, snapshot=True)
        meta = self.repository.get(project_id)
        statuses = dict(meta.get("scene_statuses") or {})
        statuses[scene_id] = "elaboration_reviewed"
        self.repository.save(project_id, {"scene_statuses": statuses})
        return reviewed

    def get_reviewed_elaboration(self, project_id, scene_id):
        result = self.repository.read_artifact(project_id, "elaborations", scene_id)
        if not result or result.get("status") != "reviewed":
            raise ValueError("elaboration must be reviewed")
        return deepcopy(result)
    def save_coarse_draft(self,project_id,scene_id,data):
        current=self.repository.read_artifact(project_id,"scene_plans",scene_id)
        draft=normalize_coarse_draft(data,scene_id)
        bible=self.repository.read_document(project_id,"story_bible") or {}
        preprocess=self.repository.read_document(project_id,"preprocess") or {}
        scene=next((x for x in preprocess.get("scenes") or [] if x.get("id")==scene_id),None)
        if scene is None: raise ValueError("unknown scene")
        context={"scene_id":scene_id,"node_ids":scene.get("node_ids") or [],"beat_ids":[x.get("id") for x in draft.get("beats") or []],"character_ids":[x.get("id") for x in bible.get("characters") or []],"prop_ids":[x.get("id") for x in bible.get("props") or []],"location_ids":[x.get("id") for x in bible.get("locations") or []]}
        details=validate_coarse_draft(draft,context)
        if details["field_errors"] or details["global_errors"]: raise DraftValidationError(details)
        draft["revision"]=(current or data).get("revision",1); draft["status"]="draft"
        self.repository.write_artifact(project_id,"scene_plans",scene_id,draft,snapshot=bool(current and current.get("status")=="reviewed"))
        if current and current.get("status")=="reviewed":
            for kind in ("storyboard_reviews", "enriched_scenes", "compiled_prompts", "shot_asset_bindings"):
                self.repository.delete_artifact(project_id,kind,scene_id)
        meta=self.repository.get(project_id); statuses=dict(meta.get("scene_statuses") or {}); statuses[scene_id]="coarse_ready"
        self.repository.save(project_id,{"scene_statuses":statuses,"status":"review"})
        return draft
    def review_scene(self,project_id,scene_id):
        plan=self.repository.read_artifact(project_id,"scene_plans",scene_id)
        if not plan: raise ValueError("coarse plan not found")
        from domain.storyboard import ScenePlan
        from domain.models import StoryBible
        from domain.script_structure import PreprocessResult
        model=ScenePlan.from_dict(plan)
        errors=model.validate(
            PreprocessResult.from_dict(self.repository.read_document(project_id,"preprocess")),
            StoryBible.from_dict(self.repository.read_document(project_id,"story_bible")),
        )
        if errors: raise ValueError("; ".join(errors))
        reviewed=deepcopy(plan); reviewed["revision"]=int(plan.get("revision",1))+1; reviewed["status"]="reviewed"
        self.repository.write_artifact(project_id,"scene_plans",scene_id,reviewed,snapshot=True)
        meta=self.repository.get(project_id); statuses=dict(meta.get("scene_statuses") or {}); statuses[scene_id]="coarse_reviewed"
        self.repository.save(project_id,{"scene_statuses":statuses})
        return reviewed
    def enrich_reviewed_scene(self,project_id,scene_id,enricher):
        plan=self.repository.read_artifact(project_id,"scene_plans",scene_id)
        if not plan or plan.get("status")!="reviewed": raise ValueError("scene must be reviewed before enrichment")
        result=enricher(plan); self.repository.write_artifact(project_id,"enriched_scenes",scene_id,result)
        meta=self.repository.get(project_id); statuses=dict(meta.get("scene_statuses") or {}); statuses[scene_id]="enriched"
        self.repository.save(project_id,{"scene_statuses":statuses}); return result
    def compile_enriched_scene(self,project_id,scene_id,compiler):
        enriched=self.repository.read_artifact(project_id,"enriched_scenes",scene_id)
        if enriched is None: raise ValueError("scene must be enriched before compilation")
        result=compiler(enriched)
        self.repository.write_artifact(project_id,"compiled_prompts",scene_id,result)
        meta=self.repository.get(project_id); statuses=dict(meta.get("scene_statuses") or {}); statuses[scene_id]="compiled"
        self.repository.save(project_id,{"scene_statuses":statuses,"status":"compiled"}); return result

    def update_enriched_shot(self, project_id, scene_id, shot_id, changes):
        """Edit user-facing ShotSpec fields without allowing identity/source rewrites."""
        enriched = self.repository.read_artifact(project_id, "enriched_scenes", scene_id)
        if not enriched:
            raise ValueError("enriched scene not found")
        allowed = {
            "subjects": {"subject_focus", "subject_action", "subject_performance", "subject_priority"},
            "composition": {"description", "foreground", "midground", "background", "screen_direction"},
            "camera": {"shot_size", "angle", "primary_movement", "secondary_movement", "movement_speed", "focus_plan"},
            "lighting": {"description"},
            "audio": {"environment", "effects", "music"},
            "continuity": {"entry_requirements", "exit_facts"},
            "timeline": None,
            "negative_constraints": None,
        }
        unknown = set(changes or {}) - set(allowed)
        if unknown:
            raise ValueError("field not editable: " + ", ".join(sorted(unknown)))
        shot = next((item for item in enriched.get("shots") or [] if item.get("id") == shot_id), None)
        if shot is None:
            raise ValueError("shot not found")
        for field, value in (changes or {}).items():
            nested_allowed = allowed[field]
            if nested_allowed is None:
                shot[field] = deepcopy(value)
                continue
            if not isinstance(value, dict):
                raise ValueError(f"{field} must be an object")
            nested_unknown = set(value) - nested_allowed
            if nested_unknown:
                raise ValueError("field not editable: " + ", ".join(f"{field}.{key}" for key in sorted(nested_unknown)))
            current = dict(shot.get(field) or {})
            current.update(deepcopy(value))
            shot[field] = current
        self.repository.write_artifact(project_id, "enriched_scenes", scene_id, enriched, snapshot=True)
        self.repository.delete_artifact(project_id, "compiled_prompts", scene_id)
        meta = self.repository.get(project_id)
        statuses = dict(meta.get("scene_statuses") or {})
        statuses[scene_id] = "enriched"
        self.repository.save(project_id, {"scene_statuses": statuses, "status": "review"})
        return deepcopy(shot)
