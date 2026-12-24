# -*- coding: utf-8 -*-
import sys,tempfile
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")

from knowledge_store import KnowledgePackRepository

def check(value,label):
 if not value: raise AssertionError(label)
 print(f"[✓] {label}")

def main():
 with tempfile.TemporaryDirectory() as temp:
  repo=KnowledgePackRepository(Path(temp)/"packs.json")
  packs=repo.list()
  check(any(x["id"]=="builtin-film" and x["source"]=="builtin" for x in packs),"自动建立影视内置规则")
  check(any(x["id"]=="builtin-stage" and x["source"]=="builtin" for x in packs),"自动建立舞台内置规则")
  film=next(x for x in packs if x["id"]=="builtin-film")
  check("coarse_storyboard" in film["applies_to"] and film["priority"]==100,"内置规则包含阶段与优先级")
  check(len(film["examples"])>=2 and len(film["negative_examples"])>=2,"内置影视规则包含正反例")
  created=repo.save_user({"name":"我的悬疑规则","description":"测试","content":"第一条\r\n第二条"})
  check(created["id"].startswith("user-") and created["source"]=="user","用户规则使用安全 ID")
  check(repo.get(created["id"])["content"]=="第一条\n第二条","UTF-8 内容与换行被规范化")
  check(created["applies_to"]==["macro_analysis","scene_beats","coarse_storyboard","shot_enrichment","prompt_compile"],"旧式用户规则默认适用于全部阶段")
  structured=repo.save_user({"name":"视频编译规则","content":"主体优先","applies_to":["prompt_compile"],"priority":80,"negative_constraints":["字幕","水印"]})
  check(structured["applies_to"]==["prompt_compile"] and structured["priority"]==80,"用户规则保存结构化阶段字段")
  check(structured["negative_constraints"]==["字幕","水印"],"用户规则保存负面约束")
  updated=repo.update(created["id"],{"enabled":False,"name":"悬疑规则 2"})
  check(not updated["enabled"] and updated["name"]=="悬疑规则 2","用户规则可以更新")
  try: repo.get("../outside"); raise AssertionError("路径越界 ID 未被拒绝")
  except ValueError: check(True,"拒绝路径越界 ID")
  try: repo.save_user({"name":"太长","content":"字"*200001}); raise AssertionError("超长规则未被拒绝")
  except ValueError: check(True,"拒绝超过 200000 字的规则")
  try: repo.delete("builtin-film"); raise AssertionError("内置规则被删除")
  except ValueError: check(True,"内置规则不可删除")
  repo.delete(created["id"])
  try: repo.get(created["id"]); raise AssertionError("用户规则仍存在")
  except KeyError: check(True,"用户规则可以删除")
 print("\n结论：规则库仓库测试全部通过 ✅")

if __name__=="__main__": main()
