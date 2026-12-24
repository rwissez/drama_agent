# -*- coding: utf-8 -*-
# 筹备清单生成（纯代码，零 API 成本）：
# 数据全部来自分析层（记忆层）的 JSON，不需要再调用大模型。
# - build_props_list：道具清单（哪个道具出现在哪些段落）
# - build_shooting_plan：场景统筹清单（按地点汇总，拍摄/排练排期用）
from collections import OrderedDict


def build_props_list(analysis):
    """汇总全剧道具。返回 [{"prop": 道具, "scenes": "第1段、第3段"}]。"""
    if not analysis:
        return []
    table = OrderedDict()
    for s in analysis.get("scenes") or []:
        no = s.get("scene_no", "?")
        for p in s.get("props") or []:
            p = str(p).strip()
            if not p:
                continue
            table.setdefault(p, []).append(f"第{no}段")
    return [{"prop": k, "scenes": "、".join(v)} for k, v in table.items()]


def build_shooting_plan(analysis):
    """按地点汇总场景，生成统筹清单。
    返回 [{"location","time","scenes","characters","notes"}]。"""
    if not analysis:
        return []
    groups = OrderedDict()
    for s in analysis.get("scenes") or []:
        loc = (s.get("location") or "未标注").strip()
        g = groups.setdefault(loc, {
            "location": loc, "times": [], "nos": [], "chars": [], "notes": [],
        })
        if s.get("time"):
            g["times"].append(str(s.get("time")))
        g["nos"].append(f"第{s.get('scene_no', '?')}段")
        for c in s.get("characters") or []:
            if c not in g["chars"]:
                g["chars"].append(c)
        if s.get("summary"):
            g["notes"].append(str(s.get("summary")))

    plan = []
    for g in groups.values():
        times = []
        for t in g["times"]:
            if t not in times:
                times.append(t)
        plan.append({
            "location": g["location"],
            "time": "、".join(times),
            "scenes": "、".join(g["nos"]),
            "characters": "、".join(g["chars"]),
            "notes": "；".join(g["notes"]),
        })
    return plan
