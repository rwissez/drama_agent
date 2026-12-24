# -*- coding: utf-8 -*-
import sys,tempfile
sys.stdout.reconfigure(encoding="utf-8")
from project_store import ProjectRepository
from model_routing import ModelConfigStore,ModelProfile,TaskRoute,resolve_project_route

def check(value,label):
 if not value: raise AssertionError(label)
 print(f"[✓] {label}")

def main():
 with tempfile.TemporaryDirectory() as temp:
  repo=ProjectRepository(temp+"/projects")
  project=repo.create("剧本","film")
  default=repo.get_configuration(project["project_id"])
  check(default=={"knowledge_selection":{"mode":"single","pack_ids":[]},"route_overrides":{}},"新项目具有空的安全配置")
  saved=repo.save_configuration(project["project_id"],{"knowledge_selection":{"mode":"parallel","pack_ids":["builtin-film","user-a","builtin-film"]},"route_overrides":{"scene_beats":{"primary_profile_id":"fast","fallback_profile_id":"safe"}}})
  check(saved["knowledge_selection"]["pack_ids"]==["builtin-film","user-a"],"规则包去重并保留顺序")
  check(saved["route_overrides"]["scene_beats"]["primary_profile_id"]=="fast","项目模型覆盖被持久化")
  try: repo.save_configuration(project["project_id"],{"knowledge_selection":{"mode":"parallel","pack_ids":["only-one"]}}); raise AssertionError("无效并行组合被保存")
  except ValueError: check(True,"并行组合至少需要两个规则包")
  try: repo.save_configuration(project["project_id"],{"route_overrides":{"unknown":{"primary_profile_id":"x"}}}); raise AssertionError("未知环节被保存")
  except ValueError: check(True,"模型覆盖仅允许四个环节")
  store=ModelConfigStore(temp+"/models")
  store.save_profiles([ModelProfile("global","全局","https://example/v1","m","KEY"),ModelProfile("fast","快速","https://example/v1","m","KEY")])
  store.save_routes([TaskRoute("scene_beats","global","")])
  override=resolve_project_route(repo.get(project["project_id"]),store,"scene_beats")
  check(override.primary_profile_id=="fast" and override.fallback_profile_id=="safe","项目路由优先于全局路由")
  fallback=resolve_project_route({},store,"scene_beats")
  check(fallback.primary_profile_id=="global","无项目覆盖时使用全局路由")
  check(resolve_project_route({},store,"shot_enrichment") is None,"没有任何路由时返回 None")
 print("\n结论：项目级配置测试全部通过 ✅")

if __name__=="__main__": main()
