# -*- coding: utf-8 -*-
# 剧本分析 Agent —— 网页版入口
# 用法一：双击「启动网页版.bat」，浏览器会自动打开
# 用法二：在项目文件夹里运行  python app.py
#       然后浏览器会自动打开（或手动访问 http://127.0.0.1:5000）
import sys
import os
import json
import time
from io import BytesIO
sys.stdout.reconfigure(encoding="utf-8")

import threading
import webbrowser
from typing import Dict, List

from flask import Flask, request, render_template, send_from_directory, redirect, url_for, jsonify, abort, Response

from pipeline import prepare_script, run_pipeline, save_markdown, OUTPUT_DIR
from textparse import parse_board_table, strip_model_header, parse_prompt_items
import chart
import llm
import quality_check
from project_store import ProjectRepository
from workbench_service import WorkbenchService, DraftValidationError, ElaborationValidationError
from batch_jobs import BatchManager
from model_routing import ModelConfigStore, ModelProfile, TaskRoute, RoutedChatJSON, profile_chat_json, resolve_project_route
from domain.models import StoryBible
from domain.script_structure import PreprocessResult
from scene_planning import plan_scene
from shot_enrichment import enrich_scene_plan
from prompt_compilers import compile_scene_prompts
from domain.storyboard import ScenePlan
from domain.shot_spec import EnrichedScenePlan, ShotSpec
from dataclasses import asdict
from plugins.analyze_scene_beats import analyze_scene_beats
from plugins.make_coarse_storyboard import make_coarse_storyboard
from plugins import analyze_script as analyze_script_plugin
from preprocessing.parser import preprocess_script
from domain.legacy_adapter import story_bible_from_legacy
from plugins.enrich_shot import enrich_shot as enrich_shot_plugin
from knowledge_store import KnowledgePackRepository
from stage_prompting import call_stage_json
from storyboard_review import build_storyboard_rewrite_prompt, review_storyboard, run_review_rewrite_loop
from example_scripts import FILM_EXAMPLE_SCRIPT, STAGE_EXAMPLE_SCRIPT
from elaboration import ElaborationPlan, build_elaboration_prompt
from asset_library import (
    ShotAssetBinding, compile_missing_asset_prompts, delete_asset,
    load_asset_index, save_asset, set_asset_status,
)
from shot_presets import PRESET_CATALOG, apply_shot_preset
from jimeng_package import build_jimeng_package
from image_generation import ImageGenerationConfigStore, ImageProfile, generate_images
from image_jobs import ImageGenerationJobStore

app = Flask(__name__)

project_repository = ProjectRepository(os.path.join(os.path.dirname(__file__), "projects"))
model_config_store = ModelConfigStore(os.path.join(os.path.dirname(__file__), "config"))
image_config_store = ImageGenerationConfigStore(os.path.join(os.path.dirname(__file__), "config"))
_active_image_jobs = set()
knowledge_repository = KnowledgePackRepository(os.path.join(os.path.dirname(__file__), "config", "knowledge_packs.json"))


def _call_project_stage(stage, base_prompt, user_content, project_meta, tag=""):
    """规则解析先于路由选择，默认模型与项目模型共用同一提示词。"""
    route = resolve_project_route(project_meta or {}, model_config_store, stage)
    router = RoutedChatJSON(model_config_store, profile_chat_json)
    return call_stage_json(
        stage,
        base_prompt,
        user_content,
        project_meta or {},
        knowledge_repository,
        default_call=llm.chat_json,
        routed_call=lambda task, system, user, selected_route: router.call(
            task, system, user, route=selected_route
        ),
        route=route,
        tag=tag or stage,
    )


def _save_rule_audit(project_id, stage, audit):
    metadata = project_repository.get(project_id)
    rule_audit = dict(metadata.get("rule_audit") or {})
    rule_audit[stage] = list(audit or [])
    project_repository.save(project_id, {"rule_audit": rule_audit})

def _initialize_project(script, mode, configuration=None):
    preprocess = preprocess_script(script).to_dict()
    prompt=analyze_script_plugin.SYSTEM_PROMPT_STAGE if mode=="stage" else analyze_script_plugin.SYSTEM_PROMPT_FILM
    analysis, rules = _call_project_stage(
        "macro_analysis", prompt, script, configuration or {}, tag=analyze_script_plugin.NAME
    )
    bible=story_bible_from_legacy(analysis or {},mode,script).to_dict() if analysis else {}
    return {
        "title":(analysis or {}).get("title") or "未命名项目",
        "story_bible":bible,
        "preprocess":preprocess,
        "rule_audit":{"macro_analysis":rules.audit},
    }

workbench_service = WorkbenchService(project_repository, _initialize_project)

def _plan_project_scene(project_id, scene_id, progress=None, stage="full"):
    """批处理内的一场：coarse=只到粗分镜草稿（供审核），full=粗分镜→详细分镜→Prompt。"""
    if stage not in ("coarse", "full"):
        stage = "full"
    started = time.time()

    def elapsed():
        return f"（用时 {time.time() - started:.0f} 秒）"

    if progress: progress("读取场次", "读取预处理节点、人物卡和项目规则")
    preprocess = PreprocessResult.from_dict(project_repository.read_document(project_id, "preprocess"))
    bible = StoryBible.from_dict(project_repository.read_document(project_id, "story_bible"))
    project_meta=project_repository.get(project_id)
    selected=(project_meta.get("knowledge_selection") or {}).get("pack_ids") or []
    if progress:
        progress("规则注入", f"已加载 {len(selected)} 个规则包并注入各阶段提示词" if selected else "未选择用户规则包，使用内置 prompt 与程序切割规则")
    stage_audit={}
    stage_reasoning={}
    elaboration = project_repository.read_artifact(project_id, "elaborations", scene_id)
    if elaboration and elaboration.get("status") != "reviewed":
        raise ValueError("视觉细化草稿尚未锁定；请先在视觉细化台校验并锁定")
    if not elaboration:
        current_scene = next((item for item in preprocess.scenes if item.id == scene_id), None)
        if current_scene is None:
            raise ValueError("unknown scene")
        current_node_ids = set(current_scene.node_ids)
        current_nodes = [item for item in preprocess.nodes if item.id in current_node_ids]
        if progress: progress("视觉细化", "正在原剧本边界内补充反应、留白、特写、回溯与无对白镜头")
        target_duration = 30.0
        prompt = build_elaboration_prompt(current_scene, current_nodes, bible, "standard", target_duration)
        result, rules = _call_project_stage(
            "script_elaboration", prompt, "请按约束生成本场视觉细化草稿，只返回 JSON。",
            project_meta, tag="script_elaboration",
        )
        payload = dict(result or {})
        payload.update({
            "scene_id": scene_id, "mode": "standard", "target_duration": target_duration,
            "status": "draft",
        })
        saved_elaboration = workbench_service.save_elaboration_draft(
            project_id, scene_id, ElaborationPlan.from_dict(payload).to_dict()
        )
        elaboration = workbench_service.review_elaboration(project_id, scene_id)
        stage_audit["script_elaboration"] = rules.audit
        if progress:
            progress("视觉细化", f"生成并锁定 {len(saved_elaboration.get('items') or [])} 项受约束细化；已通过本地边界校验{elapsed()}")
    approved_elaboration = (
        list(elaboration.get("items") or [])
        if elaboration and elaboration.get("status") == "reviewed" else []
    )
    def beats(scene,nodes,story):
        if progress: progress("场次节拍", "大模型正在通读本场对白与动作，识别人物目标、冲突与情绪变化")
        def stage_call(system,user,tag=""):
            result,rules=_call_project_stage("scene_beats",system,user,project_meta,tag)
            stage_audit["scene_beats"]=rules.audit
            if isinstance(result,dict) and result.get("reasoning"):
                stage_reasoning["beats"]=str(result["reasoning"]).strip()
            return result
        rows=analyze_scene_beats(scene,nodes,story,chat_json_fn=stage_call)
        if progress:
            if stage_reasoning.get("beats"):
                progress("场次节拍", f"识别出 {len(rows)} 个节拍。模型思路：{stage_reasoning['beats']}{elapsed()}")
            else:
                progress("场次节拍", f"识别出 {len(rows)} 个节拍：{'；'.join((item.event or item.objective)[:22] for item in rows[:3])}{elapsed()}")
        return rows
    def shots(scene,nodes,beat_rows,story):
        if progress: progress("粗分镜", "大模型正在按视觉节拍拆镜：动作、对白、听者反应分别成镜，并选择景别、机位与运镜")
        def stage_call(system,user,tag=""):
            result,rules=_call_project_stage("coarse_storyboard",system,user,project_meta,tag)
            stage_audit["coarse_storyboard"]=rules.audit
            if isinstance(result,dict) and result.get("reasoning"):
                stage_reasoning["shots"]=str(result["reasoning"]).strip()
            return result
        rows=make_coarse_storyboard(
            scene,nodes,beat_rows,story,chat_json_fn=stage_call,
            elaboration_items=approved_elaboration,
        )
        if progress:
            if stage_reasoning.get("shots"):
                progress("粗分镜", f"共拆出 {len(rows)} 个镜头。模型思路：{stage_reasoning['shots']}{elapsed()}")
            else:
                progress("粗分镜", f"共拆出 {len(rows)} 个镜头，总时长约 {sum((item.estimated_duration or 0) for item in rows):g} 秒{elapsed()}")
        return rows
    plan_result = plan_scene(scene_id, preprocess, bible,beat_analyzer=beats,shot_generator=shots)
    def reviewer(current_plan, current_preprocess, current_bible):
        if progress: progress("专业审查", "审查者正在按叙事、镜头、节奏、表演、连续性、视觉和可拍摄性评分")
        def stage_call(system, user, tag=""):
            result, rules = _call_project_stage("storyboard_review", system, user, project_meta, tag)
            stage_audit["storyboard_review"] = rules.audit
            return result
        return review_storyboard(current_plan, current_preprocess, current_bible, stage_call)

    def rewriter(current_plan, review, current_preprocess, current_bible):
        if progress: progress("定向修订", f"初版得分 {review.total_score}/70，导演正在按审查意见完整重写一次")
        current_scene = next(item for item in current_preprocess.scenes if item.id == current_plan.scene_id)
        current_node_ids = set(current_scene.node_ids)
        current_nodes = [item for item in current_preprocess.nodes if item.id in current_node_ids]
        def stage_call(system, user, tag=""):
            rewrite_system, rewrite_user = build_storyboard_rewrite_prompt(system, user, current_plan, review)
            result, rules = _call_project_stage("storyboard_rewrite", rewrite_system, rewrite_user, project_meta, "rewrite_storyboard")
            stage_audit["storyboard_rewrite"] = rules.audit
            return result
        revised_shots = make_coarse_storyboard(
            current_scene, current_nodes, current_plan.beats, current_bible,
            chat_json_fn=stage_call,
            elaboration_items=approved_elaboration,
        )
        revised = ScenePlan(scene_id=current_plan.scene_id, beats=current_plan.beats, shots=revised_shots)
        for shot_order, shot in enumerate(sorted(revised.shots, key=lambda item: item.order), 1):
            shot.order = shot_order
            shot.display_id = f"S{current_scene.order:03d}-SH{shot_order:03d}"
        return revised

    review_bundle = run_review_rewrite_loop(plan_result, preprocess, bible, reviewer, rewriter)
    plan_result = review_bundle.selected_plan
    project_repository.write_artifact(project_id, "storyboard_reviews", scene_id, review_bundle.to_dict())
    for stage_name,audit in stage_audit.items(): _save_rule_audit(project_id,stage_name,audit)
    if progress: progress("保存草稿", "校验镜头字段并写入本地项目文件")
    workbench_service.save_coarse_draft(project_id, scene_id, plan_result.to_dict())
    if stage == "coarse":
        final_review = review_bundle.final_review or review_bundle.initial_review
        review_note = f"专业审查 {final_review.total_score}/70"
        if review_bundle.rewrite_triggered:
            review_note += "，已定向修订一次"
        if review_bundle.needs_manual_review:
            review_note += "，请重点人工检查"
        summary=(f"粗分镜草稿已就绪：共 {len(plan_result.shots)} 个镜头；{review_note}。"
                 "请在表格中检查、新增或调整镜头，满意后点「审核锁定」，再进入详细分镜。")
        if progress: progress("粗分镜完成", summary)
        return {"scene_id": scene_id, "shot_count": len(plan_result.shots), "prompt_count": 0, "summary": summary,
                "review_score": final_review.total_score, "rewrite_triggered": review_bundle.rewrite_triggered,
                "needs_manual_review": review_bundle.needs_manual_review}
    if progress: progress("审核粗分镜", "自动执行结构校验（节拍、人物、原文覆盖），锁定可继续细化的镜头表")
    reviewed = workbench_service.review_scene(project_id, scene_id)
    if progress: progress("详细分镜", "开始逐镜推演：每一镜都要展开动作、语气、转场与高潮定格帧，这是最慢的一步，完成一镜会立刻刷新日志")
    enriched = workbench_service.enrich_reviewed_scene(
        project_id, scene_id,
        lambda plan_data: _enrich_scene_with_progress(project_id, scene_id, plan_data, bible, progress),
    )
    if progress: progress("Prompt 编译", "确定性编译（不调用模型）：把详细分镜编译为标准视频、即梦、可灵和高潮剧照 Prompt")
    compiled = workbench_service.compile_enriched_scene(
        project_id, scene_id,
        lambda data: [item.to_dict() for item in compile_scene_prompts(
            EnrichedScenePlan(scene_id=data.get("scene_id",scene_id),shots=[ShotSpec.from_dict(x) for x in data.get("shots") or []],source_revision=int(data.get("source_revision",1))),
            bible,
        )],
    )
    if progress: progress("完成", f"本场完成：{len(plan_result.shots)} 个粗镜头，{len(compiled)} 条 Prompt{elapsed()}")
    final_review = review_bundle.final_review or review_bundle.initial_review
    return {"scene_id": scene_id, "shot_count": len(plan_result.shots), "enriched_count": len(enriched.get("shots") or []), "prompt_count": len(compiled),
            "review_score": final_review.total_score, "rewrite_triggered": review_bundle.rewrite_triggered,
            "needs_manual_review": review_bundle.needs_manual_review}


def _enrich_scene_with_progress(project_id, scene_id, plan_data, bible, progress=None):
    """逐镜丰富：边做边把每镜的模型思路、时间轴与高潮帧写进日志（全场最慢的一步）。"""
    plan = ScenePlan.from_dict(plan_data)
    ordered = sorted(plan.shots, key=lambda item: item.order)
    total = len(ordered)
    project_meta = workbench_service.repository.get(project_id)
    counter = [0]

    def one(shot, scene_plan, story, previous, next_shot):
        counter[0] += 1
        index = counter[0]
        if progress:
            action = (shot.primary_action or shot.narrative_purpose or "展开动作")[:16]
            progress("详细分镜", f"镜头 {index}/{total}（{shot.shot_size}·{shot.camera_angle}·{action}）：模型正在构思动作时间轴、语气与转场")
        captured = {}
        def stage_call(system, user, tag=""):
            result, rules = _call_project_stage("shot_enrichment", system, user, project_meta, tag)
            _save_rule_audit(project_id, "shot_enrichment", rules.audit)
            if isinstance(result, dict) and result.get("reasoning"):
                captured["reasoning"] = str(result["reasoning"]).strip()
            return result
        spec = enrich_shot_plugin(shot, scene_plan, story, previous, next_shot, chat_json_fn=stage_call)
        if progress:
            reason = captured.get("reasoning") or spec.reasoning
            line = f"镜头 {index}/{total} 完成：{len(spec.timeline)} 段时间轴 · {spec.duration.total_seconds:g} 秒 · 高潮帧「{spec.keyframe.description[:30]}」"
            if reason:
                line += f" · 思路：{reason[:60]}"
            progress("详细分镜", line)
        return spec

    result = asdict(enrich_scene_plan(plan, bible, shot_enricher=one))
    invalid = [x for x in result.get("shots") or [] if x.get("status") == "invalid"]
    if progress and invalid:
        progress("详细分镜", f"有 {len(invalid)} 个镜头未通过校验被标记，可在粗分镜表格中修改后重新生成")
    return result


def _enrich_scene_job(project_id, scene_id, progress=None):
    """单场任务：未审核则自动审核 → 逐镜细化 → 编译 Prompt，全程输出模型推理日志。"""
    started = time.time()

    def elapsed():
        return f"（用时 {time.time() - started:.0f} 秒）"

    if progress: progress("读取场次", "读取粗分镜草稿、人物卡与项目规则")
    repository = workbench_service.repository
    plan = repository.read_artifact(project_id, "scene_plans", scene_id)
    if not plan:
        raise ValueError("本场还没有粗分镜：请先在「场次批量生成」中生成粗分镜")
    if plan.get("status") != "reviewed":
        if progress: progress("审核粗分镜", "粗分镜尚未锁定，先自动执行结构校验并锁定镜头表")
        workbench_service.review_scene(project_id, scene_id)
        plan = repository.read_artifact(project_id, "scene_plans", scene_id)
    bible = StoryBible.from_dict(repository.read_document(project_id, "story_bible"))
    if progress: progress("详细分镜", "开始逐镜推演：每一镜都要展开动作、语气、转场与高潮定格帧，这是最慢的一步，完成一镜会立刻刷新日志")
    enriched = _enrich_scene_with_progress(project_id, scene_id, plan, bible, progress)
    workbench_service.enrich_reviewed_scene(project_id, scene_id, lambda data: enriched)
    if progress: progress("Prompt 编译", "确定性编译（不调用模型）：生成标准视频、即梦、可灵与高潮剧照 Prompt")
    compiled = workbench_service.compile_enriched_scene(
        project_id, scene_id,
        lambda data: [item.to_dict() for item in compile_scene_prompts(
            EnrichedScenePlan(scene_id=data.get("scene_id", scene_id), shots=[ShotSpec.from_dict(x) for x in data.get("shots") or []], source_revision=int(data.get("source_revision", 1))),
            bible,
        )],
    )
    if progress: progress("完成", f"本场完成：{len(plan.get('shots') or [])} 个粗镜头，{len(compiled)} 条 Prompt{elapsed()}")
    return {"scene_id": scene_id, "shot_count": len(plan.get("shots") or []), "enriched_count": len(enriched.get("shots") or []), "prompt_count": len(compiled)}

batch_manager = BatchManager(_plan_project_scene)

# 两种模式的表头（用于把竖线文本渲染成真正的 HTML 表格）
BOARD_HEADERS = {
    "film": ["镜头号", "景别", "运镜", "画面内容", "台词", "时长"],
    "stage": ["场次", "人物调度", "灯光", "舞台画面", "台词", "停顿/舞台指示"],
}

# 调用统计里把插件名翻译成"人话"
STEP_LABELS = {
    "analyze_script": "① 结构化分析（人物/场景/类型）",
    "make_storyboard": "② 生成影视分镜",
    "make_stage_storyboard": "② 生成舞台分镜",
    "make_prompts": "③ 生成绘图提示词",
    "make_stage_prompts": "③ 生成舞台视觉提示词",
}


@app.route("/download/<path:filename>")
def download(filename):
    """提供 output/ 目录下已生成文件的下载。"""
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)

@app.post("/projects")
def create_project_route():
    script = request.form.get("script", "")
    mode = request.form.get("mode", "film")
    if mode not in ("film", "stage"):
        mode = "film"
    if not script.strip():
        return "剧本内容不能为空", 400
    try:
        default_selection = '{"mode":"single","pack_ids":["builtin-' + mode + '"]}'
        configuration={
            "knowledge_selection": json.loads(request.form.get("knowledge_selection_json") or default_selection),
            "route_overrides": json.loads(request.form.get("route_overrides_json") or '{}'),
        }
        selection=configuration["knowledge_selection"]; selected_ids=selection.get("pack_ids") or []
        if selection.get("mode") not in ("single","parallel"): raise ValueError("规则组合模式无效")
        if selection.get("mode")=="single" and len(selected_ids)>1: raise ValueError("单独使用只能选择一个规则包")
        if selection.get("mode")=="parallel" and len(selected_ids)<2: raise ValueError("并行组合至少选择两个规则包")
        for pack_id in configuration["knowledge_selection"].get("pack_ids") or []: knowledge_repository.get(pack_id)
        for route in configuration["route_overrides"].values():
            model_config_store.get_profile(route.get("primary_profile_id",""))
            if route.get("fallback_profile_id"): model_config_store.get_profile(route["fallback_profile_id"])
    except (ValueError,KeyError,json.JSONDecodeError) as exc: return f"项目配置无效：{exc}",422
    project = workbench_service.create_project(script, mode if mode in ("film", "stage") else "film", configuration)
    return redirect(url_for("project_workbench", project_id=project["project_id"]))

@app.get("/projects")
def project_list():
    return render_template("projects.html", projects=workbench_service.repository.list_projects())

@app.delete("/api/projects/<project_id>")
def delete_project_route(project_id):
    """永久删除项目及其全部数据（需前端二次确认）。"""
    try:
        workbench_service.repository.delete(project_id)
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 404
    return "", 204

@app.get("/projects/<project_id>")
def project_workbench(project_id):
    try:
        meta = workbench_service.repository.get(project_id)
        bible = workbench_service.repository.read_document(project_id, "story_bible") or {}
        preprocess = workbench_service.repository.read_document(project_id, "preprocess") or {}
    except (ValueError, FileNotFoundError):
        abort(404)
    project_dir = workbench_service.repository.project_directory(project_id)
    assets = [item.to_dict() for item in load_asset_index(project_dir)]
    scenes=[]
    for scene in preprocess.get("scenes") or []:
        item=dict(scene); sid=item.get("id","")
        item["status"]=(meta.get("scene_statuses") or {}).get(sid,"pending")
        item["plan"]=_normalize_plan_artifact(workbench_service.repository.read_artifact(project_id,"scene_plans",sid))
        item["elaboration"]=workbench_service.repository.read_artifact(project_id,"elaborations",sid)
        item["review"]=workbench_service.repository.read_artifact(project_id,"storyboard_reviews",sid)
        item["enriched"]=_normalize_enriched_artifact(workbench_service.repository.read_artifact(project_id,"enriched_scenes",sid))
        item["compiled"]=_normalize_compiled_artifact(workbench_service.repository.read_artifact(project_id,"compiled_prompts",sid))
        binding_artifact = workbench_service.repository.read_artifact(project_id,"shot_asset_bindings",sid) or {}
        item["asset_bindings"] = dict(binding_artifact.get("bindings") or {})
        node_ids=set(item.get("node_ids") or [])
        item["source_nodes"]=[x for x in preprocess.get("nodes") or [] if x.get("id") in node_ids]
        scenes.append(item)
    return render_template(
        "workbench.html", project=meta, bible=bible, scenes=scenes,
        assets=assets, shot_presets=PRESET_CATALOG,
        image_profiles=[image_config_store.profile_status(item.id) for item in image_config_store.load_profiles() if item.enabled],
        image_jobs=_image_jobs_payload(project_id),
    )


def _normalize_plan_artifact(plan):
    """兼容旧版本粗分镜文件：补齐新增字段（status/revision/主体字段）。"""
    if not isinstance(plan, dict):
        return plan
    plan.setdefault("status", "draft")
    plan.setdefault("revision", 1)
    shots = []
    for shot in plan.get("shots") or []:
        if not isinstance(shot, dict):
            continue
        shot.setdefault("primary_subject_ids", list(shot.get("visible_character_ids") or [])[:1])
        shot.setdefault("subject_focus", "")
        shot.setdefault("subject_priority", "")
        shots.append(shot)
    plan["shots"] = shots
    for beat in plan.get("beats") or []:
        if isinstance(beat, dict):
            beat.setdefault("source_node_ids", [])
    return plan


def _normalize_enriched_artifact(enriched):
    """兼容旧版本详细分镜文件：用宽容解析补全 subjects/composition/timeline 等新字段。"""
    if not isinstance(enriched, dict):
        return enriched
    enriched.setdefault("issues", [])
    enriched.setdefault("source_revision", 1)
    shots = []
    for shot_data in enriched.get("shots") or []:
        if not isinstance(shot_data, dict):
            continue
        try:
            shots.append(ShotSpec.from_dict(shot_data).to_dict())
        except Exception:
            shots.append(shot_data)
    enriched["shots"] = shots
    return enriched


def _normalize_compiled_artifact(compiled):
    """兼容旧版本 Prompt 文件：确保每条记录都有 providers 等键。"""
    if not isinstance(compiled, list):
        return compiled
    for item in compiled:
        if isinstance(item, dict):
            item.setdefault("providers", {})
    return compiled


def _scene_context(project_id, scene_id):
    preprocess = PreprocessResult.from_dict(
        workbench_service.repository.read_document(project_id, "preprocess") or {}
    )
    scene = next((item for item in preprocess.scenes if item.id == scene_id), None)
    if scene is None:
        raise ValueError("unknown scene")
    node_ids = set(scene.node_ids)
    nodes = [item for item in preprocess.nodes if item.id in node_ids]
    bible = StoryBible.from_dict(
        workbench_service.repository.read_document(project_id, "story_bible") or {}
    )
    return preprocess, scene, nodes, bible


@app.post("/api/projects/<project_id>/scenes/<scene_id>/elaborate")
def generate_elaboration_route(project_id, scene_id):
    data = request.get_json(silent=True) or {}
    mode = str(data.get("mode") or "standard")
    if mode not in {"concise", "standard", "expressive"}:
        return jsonify(error="mode must be concise, standard or expressive"), 422
    try:
        target_duration = float(data.get("target_duration") or 30)
        _, scene, nodes, bible = _scene_context(project_id, scene_id)
        prompt = build_elaboration_prompt(scene, nodes, bible, mode, target_duration)
        project_meta = workbench_service.repository.get(project_id)
        result, rules = _call_project_stage(
            "script_elaboration", prompt,
            "请按上述约束生成本场视觉细化草稿，只返回 JSON。",
            project_meta, tag="script_elaboration",
        )
        payload = dict(result or {})
        payload.update({
            "scene_id": scene_id, "mode": mode,
            "target_duration": target_duration, "status": "draft",
        })
        plan = ElaborationPlan.from_dict(payload).to_dict()
        saved = workbench_service.save_elaboration_draft(project_id, scene_id, plan)
        _save_rule_audit(project_id, "script_elaboration", rules.audit)
        return jsonify(saved)
    except DraftValidationError as exc:
        return jsonify(exc.details), 422
    except ElaborationValidationError as exc:
        return jsonify(exc.details), 422
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


@app.put("/api/projects/<project_id>/scenes/<scene_id>/elaboration")
def save_elaboration_route(project_id, scene_id):
    try:
        return jsonify(workbench_service.save_elaboration_draft(
            project_id, scene_id, request.get_json(force=True) or {}
        ))
    except ElaborationValidationError as exc:
        return jsonify(exc.details), 422
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


@app.post("/api/projects/<project_id>/scenes/<scene_id>/elaboration/review")
def review_elaboration_route(project_id, scene_id):
    try:
        return jsonify(workbench_service.review_elaboration(project_id, scene_id))
    except ElaborationValidationError as exc:
        return jsonify(exc.details), 422
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


def _asset_payload(project_id):
    directory = workbench_service.repository.project_directory(project_id)
    return [
        {**item.to_dict(), "url": url_for("project_asset_file", project_id=project_id, asset_id=item.id)}
        for item in load_asset_index(directory)
    ]


def _project_asset_entities(project_id):
    """Return the only entity IDs users may attach project-local images to."""
    repository = workbench_service.repository
    bible = repository.read_document(project_id, "story_bible") or {}
    entities = {
        "character": {str(item.get("id") or "") for item in bible.get("characters") or []},
        "location": {str(item.get("id") or "") for item in bible.get("locations") or []},
        "prop": {str(item.get("id") or "") for item in bible.get("props") or []},
        "frame": set(),
    }
    preprocess = repository.read_document(project_id, "preprocess") or {}
    for scene in preprocess.get("scenes") or []:
        plan = repository.read_artifact(project_id, "scene_plans", str(scene.get("id") or "")) or {}
        entities["frame"].update(str(shot.get("id") or "") for shot in plan.get("shots") or [])
    return entities


def _validate_asset_binding(shot, binding, asset_by_id):
    """Reject cross-entity bindings so exported reference images stay semantically correct."""
    expected_characters = set(shot.get("visible_character_ids") or [])
    expected_props = set(shot.get("prop_ids") or [])
    expected_location = str(shot.get("location_id") or "")

    def require(asset_id, entity_type, entity_id):
        asset = asset_by_id.get(asset_id)
        if asset is None:
            raise ValueError("binding contains unknown asset")
        if asset.entity_type != entity_type or asset.entity_id != entity_id:
            raise ValueError(f"asset {asset_id} does not match {entity_type}/{entity_id}")

    for entity_id, asset_ids in binding.character_asset_ids.items():
        if entity_id not in expected_characters:
            raise ValueError("character binding is not visible in this shot")
        for asset_id in asset_ids:
            require(asset_id, "character", entity_id)
    if binding.location_asset_ids and not expected_location:
        raise ValueError("this shot has no location to bind")
    for asset_id in binding.location_asset_ids:
        require(asset_id, "location", expected_location)
    for entity_id, asset_ids in binding.prop_asset_ids.items():
        if entity_id not in expected_props:
            raise ValueError("prop binding is not present in this shot")
        for asset_id in asset_ids:
            require(asset_id, "prop", entity_id)
    shot_id = str(shot.get("id") or "")
    for asset_id in binding.first_frame_asset_ids + binding.last_frame_asset_ids:
        require(asset_id, "frame", shot_id)


def _image_job_store(project_id):
    directory = workbench_service.repository.project_directory(project_id)
    return ImageGenerationJobStore(directory / "assets" / "jobs")


def _image_jobs_payload(project_id):
    store = _image_job_store(project_id)
    store.recover_interrupted(_active_image_jobs)
    return list(store.list())


def _verified_missing_requirement(project_id, scene_id, shot_id, data):
    repository = workbench_service.repository
    plan = repository.read_artifact(project_id, "scene_plans", scene_id) or {}
    shot = next((item for item in plan.get("shots") or [] if item.get("id") == shot_id), None)
    if shot is None:
        raise ValueError("shot not found")
    artifact = repository.read_artifact(project_id, "shot_asset_bindings", scene_id) or {}
    binding = (artifact.get("bindings") or {}).get(shot_id) or {"shot_id": shot_id}
    bible = repository.read_document(project_id, "story_bible") or {}
    wanted = (
        str(data.get("entity_type") or ""), str(data.get("entity_id") or ""),
        str(data.get("role") or ""), str(data.get("view") or ""),
    )
    requirement = next((item for item in compile_missing_asset_prompts(bible, shot, binding) if (
        item.entity_type, item.entity_id, item.role, item.view
    ) == wanted), None)
    if requirement is None:
        raise ValueError("该素材不是当前镜头尚缺的有效需求")
    return shot, requirement


def _run_image_job(project_id, job_id):
    store = _image_job_store(project_id)
    try:
        job = store.transition(job_id, "running")
        profile = ImageProfile(**job["profile_snapshot"])
        requirement = job["requirement"]
        contents = generate_images(profile, job["prompt"], job.get("negative_prompt", ""))
        asset_ids = []
        directory = workbench_service.repository.project_directory(project_id)
        for index, content in enumerate(contents, 1):
            record = save_asset(
                directory, BytesIO(content), f"generated-{profile.id}-{index}.png",
                requirement["entity_type"], requirement["entity_id"], requirement["role"], requirement["view"],
                status="candidate", generation_job_id=job_id,
            )
            asset_ids.append(record.id)
        store.transition(job_id, "succeeded", asset_ids=asset_ids)
    except Exception as exc:
        try: store.transition(job_id, "failed", error=str(exc))
        except (KeyError, ValueError): pass
    finally:
        _active_image_jobs.discard(job_id)


def _start_image_job(project_id, job_id):
    _active_image_jobs.add(job_id)
    threading.Thread(target=_run_image_job, args=(project_id, job_id), daemon=True).start()


@app.get("/api/projects/<project_id>/assets")
def list_assets_route(project_id):
    try:
        return jsonify(assets=_asset_payload(project_id))
    except (ValueError, FileNotFoundError):
        abort(404)


@app.post("/api/projects/<project_id>/assets")
def upload_asset_route(project_id):
    upload = request.files.get("file")
    if upload is None:
        return jsonify(error="请选择图片"), 422
    try:
        entity_type = str(request.form.get("entity_type", "")).strip()
        entity_id = str(request.form.get("entity_id", "")).strip()
        entities = _project_asset_entities(project_id)
        if entity_type not in entities or entity_id not in entities[entity_type]:
            raise ValueError("素材实体不存在或类型不匹配")
        record = save_asset(
            workbench_service.repository.project_directory(project_id),
            upload.stream, upload.filename or "image",
            entity_type, entity_id,
            request.form.get("role", "reference"), request.form.get("view", "custom"),
        )
        payload = record.to_dict()
        payload["url"] = url_for("project_asset_file", project_id=project_id, asset_id=record.id)
        return jsonify(payload), 201
    except FileNotFoundError:
        abort(404)
    except ValueError as exc:
        status = 413 if "10 MB" in str(exc) else (415 if "supported image" in str(exc) else 422)
        return jsonify(error=str(exc)), status


@app.get("/api/projects/<project_id>/assets/<asset_id>/file")
def project_asset_file(project_id, asset_id):
    try:
        directory = workbench_service.repository.project_directory(project_id)
        record = next((item for item in load_asset_index(directory) if item.id == asset_id), None)
        if record is None:
            abort(404)
        return send_from_directory(directory / "assets" / "files", record.stored_filename)
    except (ValueError, FileNotFoundError):
        abort(404)


@app.delete("/api/projects/<project_id>/assets/<asset_id>")
def delete_asset_route(project_id, asset_id):
    try:
        repository = workbench_service.repository
        preprocess = repository.read_document(project_id, "preprocess") or {}
        artifacts = {}
        binding_records = []
        for scene in preprocess.get("scenes") or []:
            scene_id = scene.get("id", "")
            artifact = repository.read_artifact(project_id, "shot_asset_bindings", scene_id) or {"scene_id": scene_id, "bindings": {}}
            artifacts[scene_id] = artifact
            binding_records.extend((artifact.get("bindings") or {}).values())
        delete_asset(repository.project_directory(project_id), asset_id, binding_records)
        for scene_id, artifact in artifacts.items():
            repository.write_artifact(project_id, "shot_asset_bindings", scene_id, artifact)
        return "", 204
    except KeyError:
        abort(404)
    except (ValueError, FileNotFoundError):
        abort(404)


@app.put("/api/projects/<project_id>/scenes/<scene_id>/shots/<shot_id>/assets")
def bind_shot_assets_route(project_id, scene_id, shot_id):
    try:
        repository = workbench_service.repository
        plan = repository.read_artifact(project_id, "scene_plans", scene_id) or {}
        if not any(item.get("id") == shot_id for item in plan.get("shots") or []):
            raise ValueError("shot not found")
        binding = ShotAssetBinding.from_dict({**(request.get_json(silent=True) or {}), "shot_id": shot_id})
        asset_by_id = {item.id: item for item in load_asset_index(repository.project_directory(project_id))}
        shot = next(item for item in plan.get("shots") or [] if item.get("id") == shot_id)
        _validate_asset_binding(shot, binding, asset_by_id)
        artifact = repository.read_artifact(project_id, "shot_asset_bindings", scene_id) or {"scene_id": scene_id, "bindings": {}}
        artifact.setdefault("bindings", {})[shot_id] = binding.to_dict()
        repository.write_artifact(project_id, "shot_asset_bindings", scene_id, artifact, snapshot=True)
        selected_ids = {
            asset_id
            for values in list(binding.character_asset_ids.values()) + list(binding.prop_asset_ids.values())
            for asset_id in values
        }
        selected_ids.update(binding.location_asset_ids + binding.first_frame_asset_ids + binding.last_frame_asset_ids)
        for selected_id in selected_ids:
            set_asset_status(repository.project_directory(project_id), selected_id, "adopted")
        return jsonify(binding.to_dict())
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


@app.get("/api/projects/<project_id>/scenes/<scene_id>/shots/<shot_id>/missing-assets")
def missing_shot_assets_route(project_id, scene_id, shot_id):
    try:
        repository = workbench_service.repository
        plan = repository.read_artifact(project_id, "scene_plans", scene_id) or {}
        shot = next((item for item in plan.get("shots") or [] if item.get("id") == shot_id), None)
        if shot is None:
            raise ValueError("shot not found")
        artifact = repository.read_artifact(project_id, "shot_asset_bindings", scene_id) or {}
        binding = (artifact.get("bindings") or {}).get(shot_id) or {"shot_id": shot_id}
        bible = repository.read_document(project_id, "story_bible") or {}
        return jsonify(requirements=[item.to_dict() for item in compile_missing_asset_prompts(bible, shot, binding)])
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


@app.post("/api/projects/<project_id>/scenes/<scene_id>/shots/<shot_id>/generate-asset")
def generate_shot_asset_route(project_id, scene_id, shot_id):
    """Generate unbound candidates for one server-verified missing requirement."""
    try:
        data = request.get_json(silent=True) or {}
        repository = workbench_service.repository
        plan = repository.read_artifact(project_id, "scene_plans", scene_id) or {}
        shot = next((item for item in plan.get("shots") or [] if item.get("id") == shot_id), None)
        if shot is None:
            raise ValueError("shot not found")
        artifact = repository.read_artifact(project_id, "shot_asset_bindings", scene_id) or {}
        binding = (artifact.get("bindings") or {}).get(shot_id) or {"shot_id": shot_id}
        bible = repository.read_document(project_id, "story_bible") or {}
        requirements = compile_missing_asset_prompts(bible, shot, binding)
        wanted = (
            str(data.get("entity_type") or ""), str(data.get("entity_id") or ""),
            str(data.get("role") or ""), str(data.get("view") or ""),
        )
        requirement = next((item for item in requirements if (
            item.entity_type, item.entity_id, item.role, item.view
        ) == wanted), None)
        if requirement is None:
            raise ValueError("该素材不是当前镜头尚缺的有效需求")
        profile = image_config_store.get_profile(str(data.get("profile_id") or ""))
        generated = generate_images(profile, requirement.prompt, requirement.negative_prompt)
        records = []
        directory = repository.project_directory(project_id)
        for index, content in enumerate(generated, 1):
            record = save_asset(
                directory, BytesIO(content), f"generated-{profile.id}-{index}.png",
                requirement.entity_type, requirement.entity_id, requirement.role, requirement.view,
            )
            payload = record.to_dict()
            payload["url"] = url_for("project_asset_file", project_id=project_id, asset_id=record.id)
            records.append(payload)
        return jsonify(assets=records, auto_bound=False), 201
    except FileNotFoundError:
        abort(404)
    except (ValueError, RuntimeError) as exc:
        return jsonify(error=str(exc)), 422


@app.post("/api/projects/<project_id>/scenes/<scene_id>/shots/<shot_id>/image-jobs")
def create_image_job_route(project_id, scene_id, shot_id):
    try:
        data = request.get_json(silent=True) or {}
        _, requirement = _verified_missing_requirement(project_id, scene_id, shot_id, data)
        profile = image_config_store.get_profile(str(data.get("profile_id") or ""))
        job = _image_job_store(project_id).create({
            "project_id": project_id, "scene_id": scene_id, "shot_id": shot_id,
            "profile_id": profile.id, "profile_snapshot": asdict(profile),
            "requirement": requirement.to_dict(), "prompt": requirement.prompt,
            "negative_prompt": requirement.negative_prompt,
        })
        _start_image_job(project_id, job["id"])
        return jsonify(job), 202
    except FileNotFoundError:
        abort(404)
    except (ValueError, RuntimeError) as exc:
        return jsonify(error=str(exc)), 422


@app.get("/api/projects/<project_id>/image-jobs/<job_id>")
def get_image_job_route(project_id, job_id):
    try:
        job = _image_job_store(project_id).get(job_id)
        job["assets"] = [item for item in _asset_payload(project_id) if item["id"] in set(job.get("asset_ids") or [])]
        return jsonify(job)
    except (KeyError, ValueError, FileNotFoundError):
        abort(404)


@app.get("/api/projects/<project_id>/image-jobs")
def list_image_jobs_route(project_id):
    try:
        store = _image_job_store(project_id)
        store.recover_interrupted(_active_image_jobs)
        jobs = list(store.list())
        return jsonify(jobs=sorted(jobs, key=lambda item: item.get("created_at", ""), reverse=True))
    except (ValueError, FileNotFoundError):
        abort(404)


@app.post("/api/projects/<project_id>/image-jobs/<job_id>/retry")
def retry_image_job_route(project_id, job_id):
    try:
        job = _image_job_store(project_id).retry(job_id)
        _start_image_job(project_id, job["id"])
        return jsonify(job), 202
    except KeyError:
        abort(404)
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


@app.post("/api/projects/<project_id>/scenes/<scene_id>/shots/<shot_id>/assets/<asset_id>/adopt")
def adopt_generated_asset_route(project_id, scene_id, shot_id, asset_id):
    try:
        repository = workbench_service.repository
        plan = repository.read_artifact(project_id, "scene_plans", scene_id) or {}
        shot = next((item for item in plan.get("shots") or [] if item.get("id") == shot_id), None)
        if shot is None:
            raise ValueError("shot not found")
        directory = repository.project_directory(project_id)
        asset_by_id = {item.id: item for item in load_asset_index(directory)}
        asset = asset_by_id.get(asset_id)
        if asset is None:
            raise ValueError("asset not found")
        artifact = repository.read_artifact(project_id, "shot_asset_bindings", scene_id) or {"scene_id": scene_id, "bindings": {}}
        binding = ShotAssetBinding.from_dict((artifact.get("bindings") or {}).get(shot_id) or {"shot_id": shot_id})
        if asset.entity_type == "character":
            binding.character_asset_ids.setdefault(asset.entity_id, [])
            if asset.id not in binding.character_asset_ids[asset.entity_id]: binding.character_asset_ids[asset.entity_id].append(asset.id)
        elif asset.entity_type == "location":
            if asset.id not in binding.location_asset_ids: binding.location_asset_ids.append(asset.id)
        elif asset.entity_type == "prop":
            binding.prop_asset_ids.setdefault(asset.entity_id, [])
            if asset.id not in binding.prop_asset_ids[asset.entity_id]: binding.prop_asset_ids[asset.entity_id].append(asset.id)
        elif asset.entity_type == "frame" and asset.role == "last_frame":
            if asset.id not in binding.last_frame_asset_ids: binding.last_frame_asset_ids.append(asset.id)
        elif asset.entity_type == "frame":
            if asset.id not in binding.first_frame_asset_ids: binding.first_frame_asset_ids.append(asset.id)
        else:
            raise ValueError("unsupported asset type")
        _validate_asset_binding(shot, binding, asset_by_id)
        artifact.setdefault("bindings", {})[shot_id] = binding.to_dict()
        repository.write_artifact(project_id, "shot_asset_bindings", scene_id, artifact, snapshot=True)
        adopted = set_asset_status(directory, asset_id, "adopted")
        return jsonify(asset=adopted.to_dict(), binding=binding.to_dict())
    except (ValueError, FileNotFoundError, KeyError) as exc:
        return jsonify(error=str(exc)), 422


@app.post("/api/projects/<project_id>/scenes/<scene_id>/coarse-shots/<shot_id>/preset")
def apply_shot_preset_route(project_id, scene_id, shot_id):
    try:
        plan = workbench_service.repository.read_artifact(project_id, "scene_plans", scene_id)
        if not plan:
            raise ValueError("coarse plan not found")
        index = next((i for i, item in enumerate(plan.get("shots") or []) if item.get("id") == shot_id), None)
        if index is None:
            raise ValueError("shot not found")
        data = request.get_json(silent=True) or {}
        plan["shots"][index] = apply_shot_preset(plan["shots"][index], data.get("category"), data.get("value"))
        saved = workbench_service.save_coarse_draft(project_id, scene_id, plan)
        return jsonify(saved["shots"][index])
    except DraftValidationError as exc:
        return jsonify(exc.details), 422
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


@app.post("/api/projects/<project_id>/scenes/<scene_id>/shots/<shot_id>/suggest")
def suggest_shot_revision_route(project_id, scene_id, shot_id):
    try:
        repository = workbench_service.repository
        plan = repository.read_artifact(project_id, "scene_plans", scene_id)
        if not plan:
            raise ValueError("coarse plan not found")
        index = next((i for i, item in enumerate(plan.get("shots") or []) if item.get("id") == shot_id), None)
        if index is None:
            raise ValueError("shot not found")
        current = dict(plan["shots"][index])
        preprocess, scene, nodes, bible = _scene_context(project_id, scene_id)
        node_map = {item.id: item for item in nodes}
        context_nodes = [node_map[item].__dict__ for item in current.get("source_node_ids") or [] if item in node_map]
        reviewed = repository.read_artifact(project_id, "elaborations", scene_id) or {}
        instruction = str((request.get_json(silent=True) or {}).get("instruction") or "增强镜头的可拍摄性与表演细节")
        system = """你是单镜分镜修订助手。只修改一个镜头的表现层字段，不得新增剧情、对白、人物、地点、道具或原文依据。必须原样保留 id、display_id、order、beat_id、source_node_ids、visible_character_ids、primary_subject_ids、prop_ids、location_id、speaker_id 和 dialogue。可优化 narrative_purpose、primary_action、subject_focus、subject_priority、shot_size、camera_angle、movement_candidate、silence_seconds、estimated_duration、composition_hint、performance_hint、background_color、visual_treatment。只返回合法 JSON：{\"shot\":{...完整镜头...},\"reasoning\":\"60字内\"}。"""
        user = json.dumps({
            "instruction": instruction, "current_shot": current,
            "source_nodes": context_nodes,
            "approved_elaboration": reviewed.get("items") if reviewed.get("status") == "reviewed" else [],
            "previous_shot": plan.get("shots", [])[index - 1] if index > 0 else None,
            "next_shot": plan.get("shots", [])[index + 1] if index + 1 < len(plan.get("shots") or []) else None,
        }, ensure_ascii=False)
        result, rules = _call_project_stage("shot_revision", system, user, repository.get(project_id), tag="shot_revision")
        suggested = dict((result or {}).get("shot") or {})
        protected = {
            "id", "display_id", "order", "beat_id", "source_node_ids", "visible_character_ids",
            "primary_subject_ids", "prop_ids", "location_id", "speaker_id", "dialogue",
        }
        if any(suggested.get(key) != current.get(key) for key in protected):
            raise ValueError("AI 建议试图改写镜头身份、原文或实体引用")
        allowed = set(current) | {
            "narrative_purpose", "primary_action", "subject_focus", "subject_priority",
            "shot_size", "camera_angle", "movement_candidate", "silence_seconds",
            "estimated_duration", "composition_hint", "performance_hint", "background_color",
            "visual_treatment",
        }
        unknown = set(suggested) - allowed
        if unknown:
            raise ValueError("AI 建议包含未知字段")
        plan["shots"][index] = {**current, **suggested}
        saved = workbench_service.save_coarse_draft(project_id, scene_id, plan)
        _save_rule_audit(project_id, "shot_revision", rules.audit)
        return jsonify({"shot": saved["shots"][index], "reasoning": str((result or {}).get("reasoning") or "")})
    except DraftValidationError as exc:
        return jsonify(exc.details), 422
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


@app.post("/api/projects/<project_id>/jimeng-packages")
def build_jimeng_package_route(project_id):
    try:
        repository = workbench_service.repository
        project = repository.get(project_id)
        project_dir = repository.project_directory(project_id)
        preprocess = repository.read_document(project_id, "preprocess") or {}
        requested = set((request.get_json(silent=True) or {}).get("scene_ids") or [])
        scenes = []
        bindings = {}
        for scene in preprocess.get("scenes") or []:
            scene_id = scene.get("id", "")
            if requested and scene_id not in requested:
                continue
            plan = repository.read_artifact(project_id, "scene_plans", scene_id)
            enriched = repository.read_artifact(project_id, "enriched_scenes", scene_id)
            compiled = repository.read_artifact(project_id, "compiled_prompts", scene_id)
            if not plan or plan.get("status") != "reviewed" or not enriched or not compiled:
                raise ValueError(f"场次 {scene_id} 尚未锁定并完成 Prompt 编译")
            scenes.append({**scene, "enriched": enriched, "compiled": compiled})
            artifact = repository.read_artifact(project_id, "shot_asset_bindings", scene_id) or {}
            bindings.update(artifact.get("bindings") or {})
        if not scenes:
            raise ValueError("没有可打包的已编译场次")
        stamp = time.strftime("%Y%m%d-%H%M%S")
        package_id = f"jimeng-{stamp}-{int(time.time_ns() % 1000000):06d}"
        output = project_dir / "packages" / f"{package_id}.zip"
        manifest = build_jimeng_package(
            {**project, "project_dir": str(project_dir)}, scenes,
            repository.read_document(project_id, "story_bible") or {},
            [item.to_dict() for item in load_asset_index(project_dir)], bindings, output,
        )
        return jsonify({
            "package_id": package_id,
            "download_url": url_for("download_jimeng_package_route", project_id=project_id, package_id=package_id),
            "manifest": manifest.to_dict(),
        }), 201
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422


@app.get("/api/projects/<project_id>/jimeng-packages/<package_id>")
def download_jimeng_package_route(project_id, package_id):
    if not package_id.startswith("jimeng-") or not all(ch.isalnum() or ch in "-_" for ch in package_id):
        abort(404)
    try:
        directory = workbench_service.repository.project_directory(project_id) / "packages"
    except (ValueError, FileNotFoundError):
        abort(404)
    return send_from_directory(directory, f"{package_id}.zip", as_attachment=True)

@app.post("/api/projects/<project_id>/scene-batches")
def start_scene_batch(project_id):
    try: workbench_service.repository.get(project_id)
    except (ValueError,FileNotFoundError): abort(404)
    data=request.get_json(silent=True) or {}
    stage = data.get("stage") or "full"
    if stage not in ("coarse","full"): return jsonify(error="batch stage must be coarse or full"),422
    try: bid=batch_manager.start(project_id,data.get("scene_ids") or [],int(data.get("concurrency",1)),bool(data.get("regenerate")),stage)
    except ValueError as exc: return jsonify(error=str(exc)),422
    return jsonify(batch_id=bid),202

@app.post("/api/projects/<project_id>/scenes/<scene_id>/jobs")
def start_scene_job(project_id,scene_id):
    """单场「生成详细分镜」任务：走批量日志链路，边跑边推推理进度。"""
    try: workbench_service.repository.get(project_id)
    except (ValueError,FileNotFoundError): abort(404)
    data=request.get_json(silent=True) or {}
    if data.get("stage","enrich")!="enrich": return jsonify(error="unsupported job stage"),422
    try: bid=batch_manager.start(project_id,[scene_id],1,False,"enrich",worker=_enrich_scene_job)
    except ValueError as exc: return jsonify(error=str(exc)),422
    return jsonify(batch_id=bid),202

@app.post("/api/projects/<project_id>/resegment")
def resegment_project_route(project_id):
    try:
        result=workbench_service.resegment_project(project_id,preprocess_script)
    except (ValueError,FileNotFoundError) as exc:
        return jsonify(error=str(exc)),422
    return jsonify(scene_count=len(result.get("scenes") or []),warnings=result.get("warnings") or [])

@app.get("/api/projects/<project_id>/scene-batches/<batch_id>")
def scene_batch_status(project_id,batch_id):
    try: state=batch_manager.status(batch_id)
    except KeyError: abort(404)
    if state["project_id"] != project_id: abort(404)
    return jsonify(state)

@app.put("/api/projects/<project_id>/scenes/<scene_id>/coarse-plan")
def save_coarse_plan(project_id,scene_id):
    try: result=workbench_service.save_coarse_draft(project_id,scene_id,request.get_json(force=True))
    except DraftValidationError as exc: return jsonify(exc.details),422
    except (ValueError,FileNotFoundError) as exc: return jsonify(error=str(exc)),422
    return jsonify(result)

@app.post("/api/projects/<project_id>/scenes/<scene_id>/review")
def review_scene_route(project_id,scene_id):
    try: return jsonify(workbench_service.review_scene(project_id,scene_id))
    except (ValueError,FileNotFoundError) as exc: return jsonify(error=str(exc)),422

@app.post("/api/projects/<project_id>/scenes/<scene_id>/enrich")
def enrich_scene_route(project_id,scene_id):
    def run(plan_data):
        bible=StoryBible.from_dict(workbench_service.repository.read_document(project_id,"story_bible"))
        project_meta=workbench_service.repository.get(project_id)
        def one(shot,plan,story,previous,next_shot):
            def stage_call(system,user,tag=""):
                result,rules=_call_project_stage("shot_enrichment",system,user,project_meta,tag)
                _save_rule_audit(project_id,"shot_enrichment",rules.audit)
                return result
            return enrich_shot_plugin(shot,plan,story,previous,next_shot,chat_json_fn=stage_call)
        return asdict(enrich_scene_plan(ScenePlan.from_dict(plan_data),bible,shot_enricher=one))
    try: return jsonify(workbench_service.enrich_reviewed_scene(project_id,scene_id,run))
    except (ValueError,FileNotFoundError) as exc: return jsonify(error=str(exc)),422

@app.post("/api/projects/<project_id>/scenes/<scene_id>/compile")
def compile_scene_route(project_id,scene_id):
    def run(data):
        bible=StoryBible.from_dict(workbench_service.repository.read_document(project_id,"story_bible"))
        enriched=EnrichedScenePlan(scene_id=data.get("scene_id",scene_id),shots=[ShotSpec.from_dict(x) for x in data.get("shots") or []],source_revision=int(data.get("source_revision",1)))
        return [x.to_dict() for x in compile_scene_prompts(enriched,bible)]
    try: return jsonify(workbench_service.compile_enriched_scene(project_id,scene_id,run))
    except (ValueError,FileNotFoundError) as exc: return jsonify(error=str(exc)),422

@app.put("/api/projects/<project_id>/scenes/<scene_id>/shots/<shot_id>")
def update_enriched_shot_route(project_id, scene_id, shot_id):
    try:
        return jsonify(workbench_service.update_enriched_shot(
            project_id, scene_id, shot_id, request.get_json(force=True) or {}
        ))
    except (ValueError, FileNotFoundError) as exc:
        return jsonify(error=str(exc)), 422

def _compiled_markdown(compiled, heading, shot_level: int = 2) -> List[str]:
    lines = [heading, ""]
    for item in compiled:
        lines.append("#" * shot_level + f" {item.get('display_id') or item.get('shot_id')}")
        lines.append("")
        for key, title in (
            ("full_t2v_prompt", "通用完整版"),
            ("compact_t2v_prompt", "通用精简版"),
            ("negative_prompt", "负面词"),
            ("keyframe_prompt", "高潮剧照"),
            ("keyframe_negative_prompt", "高潮剧照负面词"),
        ):
            text = str(item.get(key) or "").strip()
            if text:
                lines.append("#" * (shot_level + 1) + f" {title}")
                lines.append("")
                lines.append(text)
                lines.append("")
        providers = item.get("providers") or {}
        for key, title in (("jimeng", "即梦"), ("kling", "可灵"), ("reference_video", "参考生视频")):
            provider = providers.get(key) or {}
            text = str(provider.get("text") or "").strip()
            if text:
                lines.append("#" * (shot_level + 1) + f" {title}")
                lines.append("")
                lines.append(text)
                lines.append("")
        lines.append("---")
        lines.append("")
    return lines


@app.get("/api/projects/<project_id>/scenes/<scene_id>/export")
def export_scene_prompts(project_id, scene_id):
    """一键导出：把已编译的单场 Prompt 打包成 Markdown 文件下载。"""
    try: workbench_service.repository.get(project_id)
    except (ValueError, FileNotFoundError): abort(404)
    compiled = workbench_service.repository.read_artifact(project_id, "compiled_prompts", scene_id)
    if not compiled:
        return jsonify(error="本场还没有编译 Prompt：请先点「编译 Prompt」"), 404
    markdown = "\n".join(_compiled_markdown(compiled, f"# 场次 {scene_id} · 视频 Prompt 导出"))
    return Response(
        markdown,
        mimetype="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="prompts-{scene_id}.md"'},
    )


def _character_card(character) -> Dict:
    appearance = character.appearance
    return {
        "id": character.id,
        "name": character.name,
        "identity": character.identity,
        "age": character.age,
        "gender": character.gender,
        "personality": list(character.personality),
        "appearance": appearance.summary,
        "hair": appearance.hair,
        "eyes": appearance.eyes,
        "body": appearance.body,
        "distinctive_features": list(appearance.distinctive_features),
        "costume": character.base_costume,
        "core_desire": character.core_desire,
        "dramatic_function": character.dramatic_function,
        "arc": character.arc,
    }


def _export_project_json(project_id, meta) -> Response:
    """按勾选内容导出 JSON：故事信息 / 人物小卡 / 道具 / 地点 / 各场次 Prompt。"""
    repo = workbench_service.repository
    bible = StoryBible.from_dict(repo.read_document(project_id, "story_bible"))
    preprocess = repo.read_document(project_id, "preprocess") or {}
    args = request.args
    selected_scenes = [x for x in (args.get("scenes") or "").split(",") if x]
    selected_chars = [x for x in (args.get("characters") or "").split(",") if x]
    selected_props = [x for x in (args.get("props") or "").split(",") if x]
    selected_locs = [x for x in (args.get("locations") or "").split(",") if x]
    include_story = args.get("story") == "1"

    payload = {
        "export_version": "2.0",
        "project": {"project_id": meta.get("project_id"), "title": meta.get("title"), "mode": meta.get("mode")},
    }
    if include_story:
        classification = bible.classification
        payload["story"] = {
            "synopsis": bible.synopsis,
            "logline": bible.logline,
            "tone": bible.tone,
            "themes": list(bible.themes),
            "classification": {
                "primary_type": classification.primary_type,
                "genre": list(classification.genre),
            },
        }
    if selected_chars:
        payload["characters"] = [
            _character_card(item)
            for item in bible.characters
            if item.id in selected_chars
        ]
    if selected_props:
        payload["props"] = [
            {"id": item.id, "name": item.name, "stable_visual_description": item.stable_visual_description}
            for item in bible.props if item.id in selected_props
        ]
    if selected_locs:
        payload["locations"] = [
            {"id": item.id, "name": item.name, "stable_visual_description": item.stable_visual_description}
            for item in bible.locations if item.id in selected_locs
        ]
    scenes_out = {}
    skipped = []
    for scene_id in selected_scenes:
        compiled = repo.read_artifact(project_id, "compiled_prompts", scene_id)
        if not compiled:
            skipped.append(scene_id)
            continue
        scene_meta = next((item for item in preprocess.get("scenes") or [] if item.get("id") == scene_id), {})
        shots = []
        for item in compiled:
            shots.append({
                "shot_id": item.get("shot_id"),
                "display_id": item.get("display_id"),
                "prompts": {key: item.get(key) for key in (
                    "full_t2v_prompt", "compact_t2v_prompt", "negative_prompt",
                    "keyframe_prompt", "keyframe_negative_prompt",
                ) if item.get(key)},
                "providers": item.get("providers") or {},
            })
        scenes_out[scene_id] = {
            "scene_id": scene_id,
            "order": scene_meta.get("order"),
            "heading": scene_meta.get("heading") or scene_meta.get("location") or scene_id,
            "status": (meta.get("scene_statuses") or {}).get(scene_id),
            "shot_count": len(shots),
            "shots": shots,
        }
    if scenes_out:
        payload["scenes"] = scenes_out
        if skipped:
            payload["skipped_scenes"] = skipped
    if not include_story and not selected_chars and not selected_props and not selected_locs and not scenes_out:
        return jsonify(error="没有可导出的内容：请至少勾选一项（含至少一个已编译的场次）"), 404
    return Response(
        json.dumps(payload, ensure_ascii=False, indent=2),
        mimetype="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="storyboard-export.json"'},
    )


def _character_card_markdown(character) -> List[str]:
    lines = [f"## 人物小卡 · {character.name}"]
    meta = "，".join(x for x in [character.identity, character.age, character.gender] if x)
    if meta:
        lines.append(f"- 身份：{meta}")
    fixed_parts = []
    appearance = character.appearance
    if appearance.summary:
        fixed_parts.append(appearance.summary)
    if appearance.hair:
        fixed_parts.append(f"发型：{appearance.hair}")
    if appearance.eyes:
        fixed_parts.append(f"眼睛：{appearance.eyes}")
    if appearance.body:
        fixed_parts.append(f"身形：{appearance.body}")
    if appearance.distinctive_features:
        fixed_parts.append("显著特征：" + "，".join(appearance.distinctive_features))
    if character.base_costume:
        fixed_parts.append("穿着" + character.base_costume)
    if fixed_parts:
        lines.append("- 固定主体（逐镜原样复制）：写实人像摄影，8k超高清，单反RAW原图，" + "，".join(fixed_parts))
    if character.personality:
        lines.append("- 性格：" + "、".join(character.personality))
    if character.core_desire:
        lines.append("- 核心欲望：" + character.core_desire)
    if character.dramatic_function:
        lines.append("- 戏剧功能：" + character.dramatic_function)
    if character.arc and character.arc != "无":
        lines.append("- 人物弧光：" + character.arc)
    lines.append("")
    return lines


def _story_section_markdown(meta, bible) -> List[str]:
    lines = ["## 故事概述", ""]
    lines.append(f"- 标题：{meta.get('title') or bible.title or '剧本项目'}")
    if bible.synopsis:
        lines.append(f"- 概述：{bible.synopsis}")
    if bible.tone:
        lines.append(f"- 基调：{bible.tone}")
    type_bits = [x for x in [bible.classification.primary_type, *(bible.classification.genre or [])] if x]
    if type_bits:
        lines.append("- 类型：" + " / ".join(type_bits))
    lines.append("")
    return lines


@app.get("/api/projects/<project_id>/export")
def export_project_prompts(project_id):
    """导出中心：勾选故事信息、人物小卡、道具、地点与场次 Prompt，打包下载。"""
    try: meta = workbench_service.repository.get(project_id)
    except (ValueError, FileNotFoundError): abort(404)
    if request.args.get("format") == "json":
        return _export_project_json(project_id, meta)
    repo = workbench_service.repository
    bible = StoryBible.from_dict(repo.read_document(project_id, "story_bible"))

    def ids_arg(name):
        return [item for item in (request.args.get(name) or "").split(",") if item]

    selected_story = request.args.get("story") == "1"
    selected_chars = ids_arg("characters")
    selected_props = ids_arg("props")
    selected_locs = ids_arg("locations")
    selected_scenes = ids_arg("scenes")
    has_selection = bool(request.args) and (selected_story or selected_chars or selected_props or selected_locs or selected_scenes)

    if not selected_scenes:
        selected_scenes = [
            scene_id for scene_id in (meta.get("scene_statuses") or {}).keys()
            if repo.read_artifact(project_id, "compiled_prompts", scene_id)
        ]
    if not has_selection:
        selected_story = True
        selected_chars = [item.id for item in bible.characters]
        selected_props = [item.id for item in bible.props]
        selected_locs = [item.id for item in bible.locations]

    title = str(meta.get("title") or bible.title or "剧本项目")
    lines = [f"# {title} · 分镜导出", ""]
    if selected_story:
        lines.extend(_story_section_markdown(meta, bible))
    for character in bible.characters:
        if character.id in selected_chars:
            lines.extend(_character_card_markdown(character))
    props = [item for item in bible.props if item.id in selected_props]
    if props:
        lines.append("## 道具清单")
        lines.append("")
        lines.extend(
            f"- {item.name}：{item.stable_visual_description}" if item.stable_visual_description else f"- {item.name}"
            for item in props
        )
        lines.append("")
    locations = [item for item in bible.locations if item.id in selected_locs]
    if locations:
        lines.append("## 地点清单")
        lines.append("")
        lines.extend(
            f"- {item.name}：{item.stable_visual_description}" if item.stable_visual_description else f"- {item.name}"
            for item in locations
        )
        lines.append("")
    total = 0
    for scene_id in selected_scenes:
        compiled = repo.read_artifact(project_id, "compiled_prompts", scene_id)
        if not compiled:
            continue
        lines.extend(_compiled_markdown(compiled, f"## 场次 {scene_id}", shot_level=3))
        lines.append("")
        total += len(compiled)
    if not (selected_story or props or locations or total or any(item.id in selected_chars for item in bible.characters)):
        return jsonify(error="没有可导出的内容：请至少勾选一项（含至少一个已编译的场次）"), 404
    markdown = "\n".join(lines)
    return Response(
        markdown,
        mimetype="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="all-prompts.md"'},
    )

@app.get("/api/knowledge-packs")
def list_knowledge_packs():
    return jsonify(packs=knowledge_repository.list())

@app.get("/api/model-profiles")
def list_model_profiles():
    return jsonify(profiles=[{"id":p.id,"name":p.name,"model":p.model,"base_url":p.base_url,"key_configured":bool(os.getenv(p.api_key_env))} for p in model_config_store.load_profiles() if p.enabled])

@app.post("/api/knowledge-packs")
def create_knowledge_pack():
    if request.files:
        upload=request.files.get("file")
        if upload is None or not upload.filename.lower().endswith((".md",".txt")):
            return jsonify(error="只支持 .md 和 .txt 规则文件"),415
        raw=upload.stream.read(800001)
        if len(raw)>800000:
            return jsonify(error="规则文件过大"),413
        try: content=raw.decode("utf-8")
        except UnicodeDecodeError: return jsonify(error="规则文件必须使用 UTF-8 编码"),422
        data={"name":request.form.get("name") or os.path.splitext(upload.filename)[0],"description":request.form.get("description",""),"content":content,"enabled":True}
    else:
        data=request.get_json(silent=True) or {}
    try: return jsonify(knowledge_repository.save_user(data)),201
    except ValueError as exc: return jsonify(error=str(exc)),422

@app.put("/api/knowledge-packs/<pack_id>")
def update_knowledge_pack(pack_id):
    try: return jsonify(knowledge_repository.update(pack_id,request.get_json(silent=True) or {}))
    except KeyError: abort(404)
    except ValueError as exc: return jsonify(error=str(exc)),422

@app.delete("/api/knowledge-packs/<pack_id>")
def delete_knowledge_pack(pack_id):
    try: knowledge_repository.delete(pack_id)
    except KeyError: abort(404)
    except ValueError as exc: return jsonify(error=str(exc)),422
    return "",204

PROJECT_ROUTE_STAGES=("macro_analysis","script_elaboration","scene_beats","coarse_storyboard","storyboard_review","storyboard_rewrite","shot_enrichment","shot_revision")

def _project_configuration_payload(project_id):
    meta=workbench_service.repository.get(project_id)
    config=workbench_service.repository.get_configuration(project_id)
    effective={}
    for stage in PROJECT_ROUTE_STAGES:
        route=resolve_project_route(meta,model_config_store,stage)
        if route:
            effective[stage]={"primary_profile_id":route.primary_profile_id,"fallback_profile_id":route.fallback_profile_id,"source":"project" if stage in config["route_overrides"] else "global"}
        else:
            effective[stage]={"primary_profile_id":"","fallback_profile_id":"","source":"fallback"}
    profiles=[]
    for profile in model_config_store.load_profiles():
        if not profile.enabled: continue
        profiles.append({"id":profile.id,"name":profile.name,"base_url":profile.base_url,"model":profile.model,"api_key_env":profile.api_key_env,"key_configured":bool(os.getenv(profile.api_key_env))})
    return {**config,"effective_routes":effective,"profiles":profiles}

@app.get("/api/projects/<project_id>/configuration")
def get_project_configuration(project_id):
    try: return jsonify(_project_configuration_payload(project_id))
    except (ValueError,FileNotFoundError): abort(404)

@app.put("/api/projects/<project_id>/configuration")
def put_project_configuration(project_id):
    data=request.get_json(silent=True) or {}
    try:
        workbench_service.repository.get(project_id)
        selection=data.get("knowledge_selection")
        if selection is not None:
            for pack_id in selection.get("pack_ids") or []:
                pack=knowledge_repository.get(pack_id)
                if not pack.get("enabled"): raise ValueError(f"knowledge pack is disabled: {pack_id}")
        overrides=data.get("route_overrides")
        if overrides is not None:
            for route in overrides.values():
                model_config_store.get_profile((route or {}).get("primary_profile_id",""))
                fallback=(route or {}).get("fallback_profile_id","")
                if fallback: model_config_store.get_profile(fallback)
        workbench_service.repository.save_configuration(project_id,data)
        return jsonify(_project_configuration_payload(project_id))
    except FileNotFoundError: abort(404)
    except (ValueError,KeyError) as exc: return jsonify(error=str(exc)),422

@app.route("/settings/models", methods=["GET", "POST"])
def model_settings():
    if request.method == "POST":
        action=request.form.get("action")
        if action=="profile":
            profiles=[x for x in model_config_store.load_profiles() if x.id!=request.form.get("id")]
            profiles.append(ModelProfile(request.form.get("id",""),request.form.get("name",""),request.form.get("base_url",""),request.form.get("model",""),request.form.get("api_key_env","")))
            model_config_store.save_profiles(profiles)
        elif action=="route":
            routes=[x for x in model_config_store.load_routes() if x.stage!=request.form.get("stage")]
            routes.append(TaskRoute(request.form.get("stage",""),request.form.get("primary_profile_id",""),request.form.get("fallback_profile_id","")))
            model_config_store.save_routes(routes)
        elif action=="image_profile":
            try:
                extra = json.loads(request.form.get("extra_parameters") or "{}")
                profiles=[x for x in image_config_store.load_profiles() if x.id!=request.form.get("id")]
                profiles.append(ImageProfile(
                    request.form.get("id", ""), request.form.get("name", ""),
                    request.form.get("base_url", ""), request.form.get("model", ""),
                    request.form.get("api_key_env", ""), request.form.get("size", "2K"),
                    int(request.form.get("count", "1")), int(request.form.get("timeout_seconds", "180")), extra,
                ))
                image_config_store.save_profiles(profiles)
            except (ValueError, json.JSONDecodeError) as exc:
                return f"图片模型配置无效：{exc}", 422
        return redirect(url_for("model_settings"))
    statuses=[]
    for profile in model_config_store.load_profiles():
        try: statuses.append(model_config_store.profile_status(profile.id))
        except ValueError: pass
    image_statuses=[]
    for profile in image_config_store.load_profiles():
        try: image_statuses.append(image_config_store.profile_status(profile.id))
        except ValueError: pass
    return render_template("model_settings.html",profiles=statuses,routes=model_config_store.load_routes(),image_profiles=image_statuses)

@app.get("/settings/knowledge")
def knowledge_settings():
    return render_template("knowledge_settings.html")


@app.route("/", methods=["GET", "POST"])
def index():
    script = ""
    error = ""
    warning = ""
    mode = "film"

    analysis = None
    analysis_json = ""
    analysis_error = ""
    board_rows = None
    board_headers = BOARD_HEADERS["film"]
    storyboard_raw = ""
    prompt_items = None
    prompts_raw = ""
    rhythm_svg = ""
    video_items = []
    props_list = []
    shooting_plan = []
    quality = []
    compiled_shot_prompts = []
    quality_summary = ""
    stats = []
    download_link = ""

    if request.method == "POST":
        script = request.form.get("script", "")
        mode = request.form.get("mode", "film")
        if mode not in ("film", "stage"):
            mode = "film"

        if script.strip() == "":
            error = "剧本内容不能为空，请粘贴一段剧本再点生成。"
        else:
            processed, warning = prepare_script(script)
            calls_before = llm.call_count()
            try:
                result = run_pipeline(processed, mode)
                path = save_markdown(processed, result, mode)
                download_link = "/download/" + os.path.basename(path)

                analysis = result.get("analysis")
                analysis_error = result.get("analysis_error", "")
                if analysis:
                    analysis_json = json.dumps(analysis, ensure_ascii=False, indent=2)
                    scenes = analysis.get("scenes") or []
                    if scenes:
                        rhythm_svg = chart.svg_curve(scenes)

                storyboard_raw = result.get("storyboard", "")
                board_headers = BOARD_HEADERS[mode]
                rows = parse_board_table(storyboard_raw)
                if rows is not None:
                    board_rows = strip_model_header(rows)

                prompts_raw = result.get("prompts", "")
                prompt_items = parse_prompt_items(prompts_raw)

                video_items = result.get("video_items") or []
                props_list = result.get("props_list") or []
                shooting_plan = result.get("shooting_plan") or []
                quality = result.get("quality") or []
                compiled_shot_prompts = result.get("compiled_shot_prompts") or []
                quality_summary = quality_check.summarize(quality)

                # 本次运行的调用统计（只取这次生成产生的记录）
                for rec in llm.recent_calls()[calls_before:]:
                    stats.append({
                        "step": STEP_LABELS.get(rec["tag"], rec["tag"]),
                        "seconds": rec["seconds"],
                        "tokens": (rec.get("prompt_tokens") or 0)
                                    + (rec.get("completion_tokens") or 0),
                    })
            except Exception as e:
                error = f"生成时出错了：{e}"

    return render_template(
        "index.html",
        script=script,
        error=error,
        warning=warning,
        mode=mode,
        analysis=analysis,
        analysis_json=analysis_json,
        analysis_error=analysis_error,
        board_rows=board_rows,
        board_headers=board_headers,
        storyboard_raw=storyboard_raw,
        prompt_items=prompt_items,
        prompts_raw=prompts_raw,
        rhythm_svg=rhythm_svg,
        video_items=video_items,
        props_list=props_list,
        shooting_plan=shooting_plan,
        quality=quality,
        quality_summary=quality_summary,
        compiled_shot_prompts=compiled_shot_prompts,
        stats=stats,
        download_link=download_link,
        film_example_script=FILM_EXAMPLE_SCRIPT,
        stage_example_script=STAGE_EXAMPLE_SCRIPT,
    )


if __name__ == "__main__":
    # 启动后延迟 1.5 秒自动打开浏览器（方便双击启动）
    def _open_browser():
        webbrowser.open("http://127.0.0.1:5000")

    threading.Timer(1.5, _open_browser).start()

    # host="127.0.0.1"：只在本机访问，不暴露到局域网
    app.run(host="127.0.0.1", port=5000, debug=False)
