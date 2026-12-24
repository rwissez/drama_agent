# -*- coding: utf-8 -*-
"""粗分镜表格草稿的服务器端规范化与字段级校验。"""
from copy import deepcopy
import uuid

SHOT_SIZES={"大特写","特写","近景","中景","全景","远景","大远景"}
ANGLES={"平视","俯视","仰视","鸟瞰","过肩","荷兰角","主观视角"}

def _list(value):
 if isinstance(value,list): return list(dict.fromkeys(str(x) for x in value if str(x)))
 if not value: return []
 return list(dict.fromkeys(x.strip() for x in str(value).split(",") if x.strip()))

def normalize_coarse_draft(data,scene_id):
 result=deepcopy(data or {}); result["scene_id"]=scene_id; result["status"]="draft"
 shots=[]
 for index,item in enumerate(result.get("shots") or [],1):
  source_row=item or {}
  row=dict(source_row)
  row["id"]=str(row.get("id") or ("shot-user-"+uuid.uuid4().hex[:10]))
  row["order"]=index
  for key in ("source_node_ids","visible_character_ids","primary_subject_ids","prop_ids"): row[key]=_list(row.get(key))
  for key in ("beat_id","display_id","narrative_purpose","location_id","primary_action","subject_focus","subject_priority","shot_size","camera_angle","movement_candidate","composition_hint","performance_hint","background_color","visual_treatment"):
   row[key]=str(row.get(key) or "").strip()
  if "primary_subject_ids" not in source_row:
   row["primary_subject_ids"] = row["visible_character_ids"][:1]
  if "subject_focus" not in source_row and not row["primary_subject_ids"]:
   row["subject_focus"] = row["primary_action"]
  row["dialogue"]=(str(row.get("dialogue")).strip() if row.get("dialogue") else None)
  row["speaker_id"]=(str(row.get("speaker_id")).strip() if row.get("speaker_id") else None)
  for key in ("silence_seconds","estimated_duration"):
   try: row[key]=float(row.get(key) or 0)
   except (TypeError,ValueError): row[key]=-1
  shots.append(row)
 result["shots"]=shots
 return result

def validate_coarse_draft(data,context):
 field_errors=[]; global_errors=[]
 valid={key:set(context.get(key) or []) for key in ("node_ids","beat_ids","character_ids","prop_ids","location_ids")}
 covered=set()
 def error(i,field,message): field_errors.append({"shot_index":i,"field":field,"message":message})
 for i,shot in enumerate(data.get("shots") or []):
  if shot.get("beat_id") not in valid["beat_ids"]: error(i,"beat_id","请选择有效戏剧节拍")
  nodes=shot.get("source_node_ids") or []
  if not nodes: error(i,"source_node_ids","新增或现有镜头必须选择原文节点")
  elif any(x not in valid["node_ids"] for x in nodes): error(i,"source_node_ids","包含未知原文节点")
  covered.update(x for x in nodes if x in valid["node_ids"])
  chars=shot.get("visible_character_ids") or []
  if any(x not in valid["character_ids"] for x in chars): error(i,"visible_character_ids","包含未知人物")
  primary=shot.get("primary_subject_ids") or []
  if any(x not in chars for x in primary): error(i,"primary_subject_ids","主体人物必须在可见人物中")
  if not primary and not shot.get("subject_focus"): error(i,"subject_focus","无人物主体镜头必须填写道具或场景焦点")
  if any(x not in valid["prop_ids"] for x in (shot.get("prop_ids") or [])): error(i,"prop_ids","包含未知道具")
  if shot.get("location_id") and shot["location_id"] not in valid["location_ids"]: error(i,"location_id","请选择有效地点")
  if shot.get("dialogue") and not shot.get("speaker_id"): error(i,"speaker_id","有对白时必须选择说话人")
  if shot.get("speaker_id") and shot["speaker_id"] not in chars: error(i,"speaker_id","说话人必须在可见人物中")
  if shot.get("estimated_duration",0)<0: error(i,"estimated_duration","时长不能为负数")
  if shot.get("silence_seconds",0)<0: error(i,"silence_seconds","沉默不能为负数")
  if shot.get("shot_size") not in SHOT_SIZES: error(i,"shot_size","请选择有效景别")
  if shot.get("camera_angle") not in ANGLES: error(i,"camera_angle","请选择有效机位")
 missing=sorted(valid["node_ids"]-covered)
 if missing: global_errors.append("未覆盖原文节点："+"、".join(missing))
 return {"field_errors":field_errors,"global_errors":global_errors}
