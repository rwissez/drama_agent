# -*- coding: utf-8 -*-
import sys,time
sys.stdout.reconfigure(encoding="utf-8")
from batch_jobs import BatchManager
def check(x,l):
 if not x: raise AssertionError(l)
 print(f"[✓] {l}")
def main():
 calls=[]
 def worker(pid,sid,progress=None,stage=""):
  calls.append((sid,stage))
  if progress:
   progress("场次节拍", "识别对白、动作与沉默")
  if sid=="scene-bad": raise RuntimeError("bad scene")
  return {"scene_id":sid}
 manager=BatchManager(worker)
 for value in (0,4):
  try: manager.start("p1",["s1"],value)
  except ValueError: pass
  else: raise AssertionError("并发越界应拒绝")
 check(True,"并发限制为 1–3")
 bid=manager.start("p1",["scene-1","scene-bad","scene-2"],2)
 for _ in range(100):
  state=manager.status(bid)
  if state["status"] not in ("queued","running"): break
  time.sleep(.01)
 check(state["status"]=="partial_failed","单场失败使批次部分失败")
 check(state["scenes"]["scene-1"]["status"]=="success" and state["scenes"]["scene-bad"]["error"]=="bad scene","成功与失败状态独立保存")
 check({x[0] for x in calls}=={"scene-1","scene-bad","scene-2"},"只处理勾选场次")
 check(all(x[1]=="full" for x in calls),"一次生成使用内部完整链路")
 check(any("识别对白" in item["message"] for item in state["events"]),"批量任务记录可见推理日志")
 check(state["scenes"]["scene-1"]["stage"]=="完成","单场状态包含当前阶段")
 jid=manager.start("p1",["scene-1"],1,False,"enrich",worker=lambda pid,sid,progress=None:{"scene_id":sid,"shot_count":2,"prompt_count":1})
 for _ in range(100):
  jstate=manager.status(jid)
  if jstate["status"] not in ("queued","running"): break
  time.sleep(.01)
 check(jstate["status"]=="success" and jstate["stage"]=="enrich","单场任务可使用自定义 worker 与阶段")
 print("\n结论：批量任务测试全部通过 ✅")
if __name__=="__main__": main()
