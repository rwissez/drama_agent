# -*- coding: utf-8 -*-
"""进程内场次批量任务。"""
import inspect, threading, uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

class BatchManager:
 def __init__(self, worker): self.worker=worker; self._batches={}; self._lock=threading.Lock()
 def _event(self,bid,scene_id,stage,message):
  item={"time":datetime.now().isoformat(timespec="seconds"),"scene_id":scene_id,"stage":stage,"message":message}
  with self._lock:
   state=self._batches[bid]
   state.setdefault("events",[]).append(item)
   if len(state["events"])>80: state["events"]=state["events"][-80:]
   if scene_id in state["scenes"]:
    state["scenes"][scene_id]["stage"]=stage
    state["scenes"][scene_id]["message"]=message
 def start(self,project_id,scene_ids,concurrency=1,regenerate=False,stage="full",worker=None):
  if concurrency not in (1,2,3): raise ValueError("concurrency must be 1-3")
  if stage not in ("coarse","review","enrich","compile","full"): raise ValueError("invalid batch stage")
  ids=list(dict.fromkeys(scene_ids))
  if not ids: raise ValueError("at least one scene is required")
  worker=worker or self.worker
  bid="batch-"+uuid.uuid4().hex[:12]
  state={"batch_id":bid,"project_id":project_id,"stage":stage,"status":"queued","created_at":datetime.now().isoformat(timespec="seconds"),"events":[],"scenes":{x:{"status":"queued","stage":"等待","message":"等待生成","error":""} for x in ids}}
  with self._lock: self._batches[bid]=state
  self._event(bid,"","排队","已创建批量任务，等待可用线程")
  threading.Thread(target=self._run,args=(bid,ids,concurrency,stage,worker),daemon=True).start()
  return bid
 def _run(self,bid,ids,concurrency,stage,worker):
  with self._lock: self._batches[bid]["status"]="running"
  self._event(bid,"","运行","批量生成开始")
  def one(sid):
   with self._lock: self._batches[bid]["scenes"][sid]["status"]="running"
   self._event(bid,sid,"读取场次","准备读取场次、人物与项目规则")
   try:
    progress=lambda stage,message: self._event(bid,sid,stage,message)
    project_id=self._batches[bid]["project_id"]
    count=len(inspect.signature(worker).parameters)
    if count>=4:
     result=worker(project_id,sid,progress,stage)
    elif count>=3:
     result=worker(project_id,sid,progress)
    else:
     result=worker(project_id,sid)
    if isinstance(result,dict) and result.get("summary"):
     summary=result["summary"]
    else:
     summary=f"生成链路已保存，共 {result.get('shot_count','?') if isinstance(result,dict) else '?'} 个粗镜头，{result.get('prompt_count',0) if isinstance(result,dict) else 0} 条 Prompt"
    with self._lock:
     already_complete=self._batches[bid]["scenes"][sid].get("stage")=="完成"
    if not already_complete:
     self._event(bid,sid,"完成",summary)
    with self._lock: self._batches[bid]["scenes"][sid].update(status="success",stage="完成",message="生成链路已保存",result=result)
   except Exception as exc:
    self._event(bid,sid,"失败",str(exc))
    with self._lock: self._batches[bid]["scenes"][sid].update(status="failed",error=str(exc))
  with ThreadPoolExecutor(max_workers=concurrency) as pool: list(pool.map(one,ids))
  with self._lock:
   values=[x["status"] for x in self._batches[bid]["scenes"].values()]
   self._batches[bid]["status"]="success" if all(x=="success" for x in values) else ("failed" if all(x=="failed" for x in values) else "partial_failed")
 def status(self,batch_id):
  with self._lock:
   if batch_id not in self._batches: raise KeyError(batch_id)
   import copy; return copy.deepcopy(self._batches[batch_id])
