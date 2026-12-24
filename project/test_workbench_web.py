# -*- coding: utf-8 -*-
import sys,tempfile,io,time
sys.stdout.reconfigure(encoding="utf-8")
import app as webapp
from batch_jobs import BatchManager
from project_store import ProjectRepository
from workbench_service import WorkbenchService
from model_routing import ModelConfigStore
from knowledge_store import KnowledgePackRepository


def _agent_web_context(temp):
 initial={
  "title":"温室来电","story_bible":{
   "characters":[{"id":"char-a","name":"阿青","identity":"温室管理员","age":"28","appearance":{"summary":"短发，深色工作服"},"base_costume":"深色工作服","core_desire":"确认来电真相"}],
   "locations":[{"id":"loc-greenhouse","name":"温室","stable_visual_description":"夜色中的玻璃温室"}],
   "props":[{"id":"prop-phone","name":"旧电话","stable_visual_description":"墨绿色转盘电话"}],
  },
  "preprocess":{
   "nodes":[{"id":"node-1","order":1,"node_type":"action","raw_text":"阿青握住旧电话。","text":"阿青握住旧电话。","source_start":0,"source_end":9,"parser_confidence":1.0}],
   "scenes":[{"id":"scene-1","order":1,"heading":"温室","node_ids":["node-1"]}],
  },
 }
 repo=ProjectRepository(temp); service=WorkbenchService(repo,lambda s,m:initial)
 webapp.workbench_service=service
 webapp.model_config_store=ModelConfigStore(temp+"/config")
 webapp.knowledge_repository=KnowledgePackRepository(temp+"/knowledge.json")
 pid=service.create_project("阿青握住旧电话。","film")["project_id"]
 return repo,webapp.app.test_client(),pid


def test_elaboration_asset_upload_binding_and_missing_prompt_web_flow():
 with tempfile.TemporaryDirectory() as temp:
  repo,client,pid=_agent_web_context(temp)
  elaboration={"scene_id":"scene-1","mode":"standard","target_duration":8,"items":[{
   "id":"el-1","kind":"negative_space","source_node_ids":["node-1"],"character_ids":["char-a"],
   "location_ids":["loc-greenhouse"],"prop_ids":["prop-phone"],"source_basis":"阿青握住旧电话。",
   "expansion_reason":"用留白延长犹豫","visual_action":"阿青握住旧电话，画面保留温室暗部。","dialogue":"","estimated_duration":4,
  }]}
  saved=client.put(f"/api/projects/{pid}/scenes/scene-1/elaboration",json=elaboration)
  assert saved.status_code==200 and saved.get_json()["status"]=="draft"
  locked=client.post(f"/api/projects/{pid}/scenes/scene-1/elaboration/review")
  assert locked.status_code==200 and locked.get_json()["status"]=="reviewed"

  fake_png=b"\x89PNG\r\n\x1a\n"+b"\0"*32
  uploaded=client.post(f"/api/projects/{pid}/assets",data={
   "file":(io.BytesIO(fake_png),"a.png"),"entity_type":"character","entity_id":"char-a","role":"identity","view":"front",
  },content_type="multipart/form-data")
  assert uploaded.status_code==201
  asset=uploaded.get_json(); assert asset["id"].startswith("asset-") and asset["url"]
  assert client.get(asset["url"]).status_code==200
  unknown_entity=client.post(f"/api/projects/{pid}/assets",data={
   "file":(io.BytesIO(fake_png),"unknown.png"),"entity_type":"character","entity_id":"char-missing","role":"identity","view":"front",
  },content_type="multipart/form-data")
  assert unknown_entity.status_code==422
  disguised=client.post(f"/api/projects/{pid}/assets",data={
   "file":(io.BytesIO(b"not an image"),"fake.png"),"entity_type":"character","entity_id":"char-a","role":"identity","view":"front",
  },content_type="multipart/form-data")
  assert disguised.status_code==415

  plan={"scene_id":"scene-1","beats":[{"id":"beat-1","order":1,"source_node_ids":["node-1"]}],"shots":[{
   "id":"shot-1","beat_id":"beat-1","order":1,"source_node_ids":["node-1"],"visible_character_ids":["char-a"],
   "primary_subject_ids":["char-a"],"subject_focus":"阿青与旧电话","subject_priority":"人物清晰","prop_ids":["prop-phone"],
   "location_id":"loc-greenhouse","primary_action":"握住旧电话","shot_size":"中景","camera_angle":"平视","movement_candidate":"固定","estimated_duration":4,
  }]}
  assert client.put(f"/api/projects/{pid}/scenes/scene-1/coarse-plan",json=plan).status_code==200
  binding=client.put(f"/api/projects/{pid}/scenes/scene-1/shots/shot-1/assets",json={"character_asset_ids":{"char-a":[asset["id"]]}})
  assert binding.status_code==200
  wrong_slot=client.put(f"/api/projects/{pid}/scenes/scene-1/shots/shot-1/assets",json={"location_asset_ids":[asset["id"]]})
  assert wrong_slot.status_code==422
  missing=client.get(f"/api/projects/{pid}/scenes/scene-1/shots/shot-1/missing-assets").get_json()["requirements"]
  assert {item["entity_type"] for item in missing}>={"location","prop","frame"}
  page=client.get(f"/projects/{pid}")
  assert page.status_code==200
  html=page.get_data(as_text=True)
  assert all(label in html for label in ("视觉细化台","素材库","缺图生图 Prompt","即梦任务包"))
  assert 'data-shot-asset-binding' in html and 'data-bind-assets' in html
  assert asset["id"] in html and "绑定本镜素材" in html

def main():
 with tempfile.TemporaryDirectory() as temp:
  initial={"title":"雨夜项目","story_bible":{"title":"雨夜","logline":"侦探在雨夜进入旧宅。","synopsis":"旧宅里的人和物都在误导她。","tone":"悬疑冷峻","characters":[{"id":"char-lin","name":"林岚","aliases":[],"identity":"年轻侦探","age":"28","gender":"女","personality":["敏锐"],"appearance":{"summary":"短发，灰色风衣，眼神锐利"},"base_costume":"灰色风衣","history":[],"core_desire":"找出真相","dramatic_function":"调查者","arc":""}],"locations":[{"id":"loc-house","name":"旧宅","aliases":[],"stable_visual_description":"雨夜中的维多利亚旧宅"}],"props":[{"id":"prop-lamp","name":"手电筒","aliases":[],"stable_visual_description":"冷白光金属手电"}],"art_direction_options":[]},"preprocess":{"nodes":[],"scenes":[{"id":"scene-1","order":1,"heading":"旧宅","node_ids":[]}]}}
  repo=ProjectRepository(temp); service=WorkbenchService(repo,lambda s,m:initial)
  webapp.workbench_service=service
  webapp.batch_manager=BatchManager(lambda pid,sid:{"scene_id":sid})
  webapp.model_config_store=ModelConfigStore(temp+"/config")
  webapp.knowledge_repository=KnowledgePackRepository(temp+"/knowledge.json")
  client=webapp.app.test_client()
  source="**【第一幕：进入】**\n**地点：** 旧宅。\n**林岚：** 有人吗？\n\n**【第二幕：发现】**\n**地点：** 走廊。\n**（门自己开了。）**"
  r=client.post("/projects",data={"script":source,"mode":"film"})
  assert r.status_code==302 and "/projects/" in r.location
  pid=r.location.rstrip("/").split("/")[-1]
  assert "雨夜项目" in client.get("/projects").get_data(as_text=True)
  page=client.get(f"/projects/{pid}")
  html=page.get_data(as_text=True)
  assert page.status_code==200 and "场次批量生成" in html and "scene-1" in html
  early=client.get(f"/api/projects/{pid}/export")
  early_text=early.get_data(as_text=True)
  assert early.status_code==200 and "人物小卡" in early_text and "主体锁定" not in early_text,"尚无编译结果时导出故事与人物小卡（不含 Prompt）"
  assert "生成输出框架" in html and "规则与切割参考" in html and "可见分析日志" in html
  assert "初次概括理解" in html and "主体清单" in html and "char-lin" in html and "prop-lamp" in html
  assert client.get("/projects/../bad").status_code in (404,308)
  batch=client.post(f"/api/projects/{pid}/scene-batches",json={"scene_ids":["scene-1"],"concurrency":1})
  assert batch.status_code==202 and batch.get_json()["batch_id"].startswith("batch-")
  state=client.get(f"/api/projects/{pid}/scene-batches/{batch.get_json()['batch_id']}").get_json()
  assert "events" in state and "stage" in state["scenes"]["scene-1"]
  assert state["stage"]=="full"
  plan={"scene_id":"scene-1","beats":[],"shots":[],"revision":1}
  assert client.put(f"/api/projects/{pid}/scenes/scene-1/coarse-plan",json=plan).status_code==200
  repo.write_artifact(pid,"storyboard_reviews","scene-1",{
   "initial_plan":plan,"initial_review":{"scores":{"narrative_completeness":7,"shot_logic":8,"rhythm":7,"performance":8,"continuity":9,"visual_expression":8,"shootability":8},"total_score":55,"issues":[],"summary":"初版可用"},
   "rewrite_triggered":True,"revised_plan":plan,"final_review":{"scores":{"narrative_completeness":9,"shot_logic":9,"rhythm":8,"performance":9,"continuity":9,"visual_expression":9,"shootability":9},"total_score":62,"issues":[{"severity":"warning","dimension":"rhythm","issue_type":"quality_issue","shot_ids":["shot-1"],"source_node_ids":[],"message":"节奏稍平","instruction":"缩短建立镜头"}],"summary":"修订后更清晰"},
   "selected_version":"revised","needs_manual_review":False,"error":""
  })
  editor_html=client.get(f"/projects/{pid}").get_data(as_text=True)
  assert "coarse-editor" in editor_html and "addShotRow" in editor_html and "data-editor-field" in editor_html
  assert "专业审查 62/70" in editor_html and "已自动修订一次" in editor_html and "节奏稍平" in editor_html
  assert "data-review-shot=\"shot-1\"" in editor_html and "初版 55" in editor_html and "修订版 62" in editor_html
  assert "review-comparison-chart" in editor_html and "评分提升 +7" in editor_html
  assert 'aria-label="叙事：初版 7 分，修订版 9 分"' in editor_html and "review-meter initial" in editor_html and "review-meter revised" in editor_html
  invalid=client.put(f"/api/projects/{pid}/scenes/scene-1/coarse-plan",json={"scene_id":"scene-1","beats":[],"shots":[{"id":"x","beat_id":"missing","source_node_ids":[],"shot_size":"坏","camera_angle":"平视"}]})
  assert invalid.status_code==422 and invalid.get_json()["field_errors"][0]["shot_index"]==0
  reviewed=client.post(f"/api/projects/{pid}/scenes/scene-1/review")
  assert reviewed.status_code==200 and reviewed.get_json()["revision"]==2
  assert client.post(f"/api/projects/{pid}/scenes/scene-1/enrich").status_code==200
  compiled=client.post(f"/api/projects/{pid}/scenes/scene-1/compile")
  assert compiled.status_code==200 and compiled.get_json()==[]
  coarse_batch=client.post(f"/api/projects/{pid}/scene-batches",json={"scene_ids":["scene-1"],"concurrency":1,"stage":"coarse"})
  assert coarse_batch.status_code==202
  cstate=client.get(f"/api/projects/{pid}/scene-batches/{coarse_batch.get_json()['batch_id']}").get_json()
  assert cstate["stage"]=="coarse","批量支持「仅粗分镜」阶段"
  assert client.post(f"/api/projects/{pid}/scene-batches",json={"scene_ids":["scene-1"],"stage":"bad"}).status_code==422
  job=client.post(f"/api/projects/{pid}/scenes/scene-1/jobs",json={"stage":"enrich"})
  assert job.status_code==202 and job.get_json()["batch_id"].startswith("batch-"),"单场「生成详细分镜」任务可启动"
  jid=job.get_json()["batch_id"]
  for _ in range(400):
   jstate=client.get(f"/api/projects/{pid}/scene-batches/{jid}").get_json()
   if jstate["status"] not in ("queued","running"): break
   time.sleep(.01)
  assert jstate["status"]=="success" and jstate["stage"]=="enrich","单场任务完成且阶段为 enrich"
  assert any("详细分镜" in item["stage"] for item in jstate["events"]),"单场任务输出逐镜推理日志"
  repo.write_artifact(pid,"enriched_scenes","scene-1",{"scene_id":"scene-1","shots":[{"id":"shot-1","display_id":"S001-SH003","subjects":{"primary_subject_ids":["char-lin"],"subject_focus":"林岚的眼睛","subject_action":"缓慢抬眼"},"composition":{},"timeline":[],"camera":{},"lighting":{},"audio":{},"continuity":{},"duration":{"total_seconds":4},"keyframe":{}}],"issues":[]})
  repo.write_artifact(pid,"compiled_prompts","scene-1",[{"shot_id":"shot-1","display_id":"S001-SH003","full_t2v_prompt":"镜头 S001-SH003。主体锁定：林岚。场景与构图：旧宅。","compact_t2v_prompt":"林岚缓慢抬眼","negative_prompt":"人物身份漂移","standard_video_prompt":"兼容版本","keyframe_prompt":"高潮帧","keyframe_negative_prompt":"变形","providers":{"jimeng":{"text":"即梦文本"},"kling":{"text":"可灵文本"},"reference_video":{"text":"[character1:林岚]"}}}])
  repo.save(pid,{"rule_audit":{"coarse_storyboard":[{"id":"builtin-film","name":"内置电影规则"}]}})
  prompt_html=client.get(f"/projects/{pid}").get_data(as_text=True)
  assert "S001-SH003" in prompt_html and "主体锁定" in prompt_html
  assert "通用完整版" in prompt_html and "通用精简版" in prompt_html
  assert "即梦" in prompt_html and "可灵" in prompt_html and "已应用规则" in prompt_html
  assert "scene-steps" in prompt_html and "next-step-hint" in prompt_html and "batchStage" in prompt_html
  assert "data-detail-edit" in prompt_html and "enriched-scene-1" in prompt_html
  assert "生成详细分镜" in prompt_html and "编辑本镜" in prompt_html
  assert "一键导出全部 Prompt" in prompt_html
  assert "一键导出全部结果" in prompt_html and "导出本场 Prompt" in prompt_html,"完成界面显示全局与单场导出按钮"
  assert "导出中心" in prompt_html and "人物小卡" in prompt_html and "一键全选" in prompt_html,"导出中心对话框含人物小卡与全选"
  exported=client.get(f"/api/projects/{pid}/scenes/scene-1/export")
  assert exported.status_code==200 and "主体锁定" in exported.get_data(as_text=True)
  assert "attachment" in exported.headers.get("Content-Disposition","")
  assert client.get(f"/api/projects/{pid}/scenes/scene-2/export").status_code==404
  all_export=client.get(f"/api/projects/{pid}/export")
  assert all_export.status_code==200 and "主体锁定" in all_export.get_data(as_text=True) and "scene-1" in all_export.get_data(as_text=True),"全场导出合并所有已编译场次"
  picked=client.get(f"/api/projects/{pid}/export?story=1&characters=char-lin&scenes=scene-1")
  picked_text=picked.get_data(as_text=True)
  assert picked.status_code==200 and "人物小卡" in picked_text and "林岚" in picked_text
  assert "固定主体" in picked_text and "写实人像摄影" in picked_text and "故事概述" in picked_text
  assert "主体锁定" in picked_text,"勾选导出含故事、人物小卡与场次 Prompt"
  json_export=client.get(f"/api/projects/{pid}/export?format=json&characters=char-lin&scenes=scene-1")
  assert json_export.status_code==200 and '"characters"' in json_export.get_data(as_text=True),"JSON 格式导出可用"
  edited=client.put(f"/api/projects/{pid}/scenes/scene-1/shots/shot-1",json={"subjects":{"subject_action":"突然回头"}})
  assert edited.status_code==200 and edited.get_json()["subjects"]["subject_action"]=="突然回头"
  assert repo.read_artifact(pid,"compiled_prompts","scene-1") is None
  settings=client.get("/settings/models").get_data(as_text=True)
  assert "API 密钥环境变量" in settings and "secret-value" not in settings
  rules_page=client.get("/settings/knowledge")
  rules_html=rules_page.get_data(as_text=True)
  assert rules_page.status_code==200 and "用户规则库" in rules_html
  assert "规则正文编辑" in rules_html and "data-edit-name" in rules_html
  added=client.post("/settings/models",data={"action":"profile","id":"main","name":"主模型","base_url":"https://api.example/v1","model":"chat","api_key_env":"KEY_MAIN"})
  assert added.status_code==302 and "主模型" in client.get("/settings/models").get_data(as_text=True)
  config=client.get(f"/api/projects/{pid}/configuration")
  assert config.status_code==200 and config.get_json()["knowledge_selection"]["pack_ids"]==["builtin-film"],"新项目默认启用电影化内置规则包（含模仿案例）"
  configured=client.put(f"/api/projects/{pid}/configuration",json={"knowledge_selection":{"mode":"single","pack_ids":["builtin-film"]},"route_overrides":{"scene_beats":{"primary_profile_id":"main","fallback_profile_id":""}}})
  assert configured.status_code==200 and configured.get_json()["effective_routes"]["scene_beats"]["source"]=="project"
  assert "secret-value" not in configured.get_data(as_text=True)
  assert client.put(f"/api/projects/{pid}/configuration",json={"knowledge_selection":{"mode":"single","pack_ids":["missing"]}}).status_code==422
  assert client.put(f"/api/projects/{pid}/configuration",json={"route_overrides":{"scene_beats":{"primary_profile_id":"missing"}}}).status_code==422
  packs=client.get("/api/knowledge-packs")
  assert packs.status_code==200 and len(packs.get_json()["packs"])==2
  created=client.post("/api/knowledge-packs",json={"name":"用户规则","description":"测试","content":"只保留可见动作"})
  assert created.status_code==201 and created.get_json()["source"]=="user"
  pack_id=created.get_json()["id"]
  changed=client.put(f"/api/knowledge-packs/{pack_id}",json={"enabled":False,"name":"用户规则 2"})
  assert changed.status_code==200 and not changed.get_json()["enabled"]
  uploaded=client.post("/api/knowledge-packs",data={"name":"上传规则","file":(io.BytesIO("舞台停顿必须保留".encode("utf-8")),"rule.md")},content_type="multipart/form-data")
  assert uploaded.status_code==201 and uploaded.get_json()["content"]=="舞台停顿必须保留"
  bad_file=client.post("/api/knowledge-packs",data={"name":"坏文件","file":(io.BytesIO(b"x"),"rule.pdf")},content_type="multipart/form-data")
  assert bad_file.status_code==415
  assert client.delete("/api/knowledge-packs/builtin-film").status_code==422
  assert client.delete(f"/api/knowledge-packs/{pack_id}").status_code==204
  resegmented=client.post(f"/api/projects/{pid}/resegment")
  assert resegmented.status_code==200 and resegmented.get_json()["scene_count"]==2
  refreshed=client.get(f"/projects/{pid}").get_data(as_text=True)
  assert "第一幕：进入" in refreshed and "第二幕：发现" in refreshed
  old_sid=repo.read_document(pid,"preprocess")["scenes"][0]["id"]
  repo.write_artifact(pid,"scene_plans",old_sid,{"scene_id":old_sid,"beats":[],"shots":[{"id":"old-c","order":1,"source_node_ids":[],"shot_size":"中景","camera_angle":"平视"}]})
  repo.write_artifact(pid,"enriched_scenes",old_sid,{"scene_id":old_sid,"shots":[{"id":"old-shot","scene_id":old_sid,"beat_id":"","order":1,"dialogue":None,"silence":None,"blocking":{},"camera":{},"lighting":{},"audio":{},"transition_in":None,"transition_out":None,"continuity":{},"duration":{"total_seconds":3},"keyframe":{},"status":"enriched","revision":2,"errors":[]}]})
  repo.write_artifact(pid,"compiled_prompts",old_sid,[{"shot_id":"old-shot","display_id":"S001-SH099","full_t2v_prompt":"旧版 Prompt","standard_video_prompt":"旧版标准"}])
  old_page=client.get(f"/projects/{pid}")
  old_html=old_page.get_data(as_text=True)
  assert old_page.status_code==200 and "S001-SH099" in old_html and "详细分镜（逐镜）" in old_html and "＋ 新增镜头" in old_html,"旧版本项目文件（缺 subjects 等新字段）也能正常打开"
  assert "删除项目" in client.get("/projects").get_data(as_text=True),"项目列表提供删除入口"
  assert client.delete(f"/api/projects/{pid}").status_code==204,"删除项目返回 204"
  assert client.get(f"/projects/{pid}").status_code==404,"删除后工作台不可访问"
  assert pid not in client.get("/projects").get_data(as_text=True),"删除后从项目列表移除"
  assert client.delete(f"/api/projects/{pid}").status_code==404,"重复删除返回 404"
 print("结论：工作台 Web 测试全部通过 ✅")
if __name__=="__main__": main()
