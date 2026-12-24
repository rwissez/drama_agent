# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding="utf-8")
from coarse_editor import normalize_coarse_draft, validate_coarse_draft


def test_primary_subject_must_be_visible_and_subject_focus_is_required_for_empty_shot():
 context_data=context()
 base={"scene_id":"scene-1","shots":[{
  "id":"shot-1","beat_id":"beat-1","source_node_ids":["node-1","node-2"],
  "visible_character_ids":["char-a"],"primary_subject_ids":["char-b"],
  "subject_focus":"char-b","prop_ids":[],"location_id":"loc-1","primary_action":"抬头",
  "shot_size":"近景","camera_angle":"平视","movement_candidate":"固定","estimated_duration":2}]}
 result=validate_coarse_draft(normalize_coarse_draft(base,"scene-1"),context_data)
 assert any(item["field"]=="primary_subject_ids" for item in result["field_errors"])

 base["shots"][0].update(visible_character_ids=[],primary_subject_ids=[],subject_focus="")
 result=validate_coarse_draft(normalize_coarse_draft(base,"scene-1"),context_data)
 assert any(item["field"]=="subject_focus" for item in result["field_errors"])

def check(x,l):
 if not x: raise AssertionError(l)
 print(f"[✓] {l}")

def context():
 return {
  "scene_id":"scene-1","node_ids":["node-1","node-2"],"beat_ids":["beat-1"],
  "character_ids":["char-a","char-b"],"prop_ids":["prop-x"],"location_ids":["loc-1"]}

def main():
 raw={"scene_id":"scene-1","beats":[{"id":"beat-1","order":1,"source_node_ids":["node-1","node-2"]}],"shots":[
  {"id":"shot-old","beat_id":"beat-1","order":8,"source_node_ids":["node-1"],"visible_character_ids":["char-a"],"prop_ids":[],"location_id":"loc-1","primary_action":"抬头","shot_size":"近景","camera_angle":"平视","movement_candidate":"固定","estimated_duration":2},
  {"id":"","beat_id":"beat-1","order":2,"source_node_ids":["node-2"],"visible_character_ids":["char-b"],"prop_ids":["prop-x"],"location_id":"loc-1","primary_action":"转身","shot_size":"中景","camera_angle":"平视","movement_candidate":"跟随","estimated_duration":3}]}
 normalized=normalize_coarse_draft(raw,"scene-1")
 check([x["order"] for x in normalized["shots"]]==[1,2],"保存时按表格顺序重排 order")
 check(normalized["shots"][0]["id"]=="shot-old" and normalized["shots"][1]["id"].startswith("shot-user-"),"保留旧 ID 并为新增镜头生成安全 ID")
 check(validate_coarse_draft(normalized,context())=={"field_errors":[],"global_errors":[]},"合法草稿通过字段校验")
 bad=normalize_coarse_draft(raw,"scene-1"); bad["shots"][0].update(visible_character_ids=["char-a"],speaker_id="char-b",dialogue="一句话",estimated_duration=-1,source_node_ids=[])
 result=validate_coarse_draft(bad,context())
 fields={(x["shot_index"],x["field"]) for x in result["field_errors"]}
 check((0,"speaker_id") in fields and (0,"estimated_duration") in fields and (0,"source_node_ids") in fields,"返回可定位到单元格的字段错误")
 check(any("node-1" in x for x in result["global_errors"]),"返回原文覆盖缺失错误")
 print("\n结论：粗分镜编辑服务测试全部通过 ✅")
if __name__=="__main__": main()
