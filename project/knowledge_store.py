# -*- coding: utf-8 -*-
"""本地规则包仓库。规则正文只作为文本存储，不解释为路径或代码。"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
MAX_CONTENT_CHARS = 200_000
ALL_STAGES = ["macro_analysis", "scene_beats", "coarse_storyboard", "shot_enrichment", "prompt_compile"]


@dataclass
class KnowledgePack:
    id: str
    name: str
    description: str
    source: str
    enabled: bool
    content: str
    created_at: str
    applies_to: List[str] = field(default_factory=lambda: list(ALL_STAGES))
    priority: int = 0
    hard_rules: List[str] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)
    negative_examples: List[str] = field(default_factory=list)
    output_constraints: List[str] = field(default_factory=list)
    negative_constraints: List[str] = field(default_factory=list)
    conflict_keys: Dict[str, str] = field(default_factory=dict)


def _builtin_packs() -> List[Dict]:
    created = "2026-08-31T00:00:00+08:00"
    fixed_negative = [
        "人物身份漂移", "服装变化", "左右手交换", "道具消失", "空间轴线跳变", "字幕", "水印",
        "畸形五官", "变形脸", "五官错位", "脸型改变", "发色改变", "发型改变",
        "夸张妆容", "网红脸", "过度磨皮", "塑料皮肤", "扭曲手指", "多余肢体",
        "模糊", "卡通", "动漫", "插画", "油画", "重滤镜",
    ]
    return [
        asdict(KnowledgePack(
            "builtin-film", "电影化分镜默认规则", "影视、连续剧和 AI 短剧的默认拆镜、主体、固定主体与连续性规则。", "builtin", True,
            "场次边界由地点、时间和内外景决定；同场内的目标、冲突与信息变化属于戏剧节拍。"
            "镜头时长：静态建立 3-4 秒、标准动作 5-6 秒、复杂动作或情绪镜头 7-10 秒。",
            created,
            applies_to=list(ALL_STAGES), priority=100,
            hard_rules=[
                "每个镜头只承载一个主要可见动作和一个戏剧目的；一句原文含连续动作时拆成多镜，同一原文节点可被多个镜头引用。",
                "对白、听者反应、关键道具插入和有意义的沉默分别拆镜；多人对白拆成正反打或反应镜头。",
                "每镜至多一个说话人，说话人必须在可见人物中；台词原文全文保留，只补充情绪、语速、音量、重音与停顿。",
                "沉默必须写明原因、表演、环境声与结束触发，并保留秒数。",
                "主视觉主体必须来自可见人物（primary_subject_ids）；无人镜头必须明确道具或场景事件主体（subject_focus），主体始终为视觉中心（subject_priority）。",
                "景别限用：大特写/特写/近景/中景/全景/远景/大远景；机位限用：平视/俯视/仰视/鸟瞰/过肩/荷兰角/主观视角。",
                "人物外貌、穿搭、道具外观与负面词属于固定主体，逐镜原样复制不得改动；只有姿态、动作、交互与光影随镜头变化。",
                "每个可见道具必须在动作描述里写出人物与它的交互方式（拿、握、递、放、照、指等），并写清前景/中景/背景与地点视觉。",
                "时间轴从 0 秒开始、连续不重叠，最后一段结束时间等于镜头总时长，只写可见动作。",
                "相邻镜头保持人物身份、服装、道具持有、空间轴线、动作和视线连续；上一镜的结束事实必须满足下一镜的入口要求。",
                "高潮帧必须从实际存在的起始/发展/高潮/结束状态中选择可静态表达的一帧，禁止半完成动作。",
                "表演只描述可见的肢体、表情与口部活动；台词后期另行配音，不要求画面模型准确发声。",
                "画面不得出现字幕、水印；负面词固定清单对所有镜头生效。",
            ],
            examples=[
                "正例：角色举起证物后停顿，拆为举起证物的动作镜头与听者反应镜头。",
                "正例：同一段对白以说话人近景、听者反应和关键道具特写形成三个视觉节拍。",
                "正例（固定主体·逐镜原样复制）：写实人像摄影，8k超高清，单反RAW原图，年轻东亚女性20岁，鹅蛋脸型，柔和面部骨骼，自然冷白细腻皮肤；宽松浅灰色纯棉圆领短袖T恤，黑色直筒休闲长裤，白色简约帆布鞋。负面词固定：畸形五官、变形脸、夸张妆容、过度磨皮、扭曲手指、多余肢体、卡通、油画。",
                "正例（只改姿态）：图1 人物站立，身体微微侧转，双手自然垂在身体两侧，看向镜头；图2 人物坐在椅子上，身体微微前倾，单手撑住脸颊，看向侧方；图3 人物侧身站立，低头看向地面，双手放在身前。",
                "正例（道具交互）：林岚右手握紧旧照片，指节泛白，随质问微微抬起照片，照片始终在画面中可见。",
                "正例（背景环境）：近景林岚位于画面左侧，前景虚化门框，中景木桌与旧家具，背景泛黄木质墙面与挂钟。",
            ],
            negative_examples=[
                "反例：一个镜头同时包含进门、争吵、翻找证物和离开房间。",
                "反例：把角色内心很害怕当作画面动作，却没有表情、姿态或可见行为。",
                "反例：同一角色每镜换了发型、服装或脸型。",
                "反例：道具只出现在清单里，动作时间轴中没有任何拿、握、使用它的交互。",
                "反例：人物悬空站立、背景空白，没有前景/中景/背景与地点视觉。",
            ],
            output_constraints=[
                "人物、地点、道具和原文节点只能使用输入中存在的 ID，禁止输出名称代替 ID。",
                "景别、机位只能从限用枚举中选择；字段名必须与输出模板完全一致，禁止发明新字段。",
                "development/timeline 每段描述不超过 25 字；reasoning 不超过 60 字。",
                "无台词时 dialogue 写 null；无人镜头 primary_subject_ids 写空数组。",
            ],
            negative_constraints=list(fixed_negative),
        )),
        asdict(KnowledgePack(
            "builtin-stage", "舞台与话剧默认规则", "话剧、戏曲和舞台调度的默认分析、固定主体与视频转译规则。", "builtin", True,
            "按地点、时间和舞台状态划分场次；保留上下场、停顿、调度、灯光和声音提示。"
            "镜头时长：舞台静态建立 3-4 秒、常规调度 5-6 秒、复杂调度或情绪段落 7-10 秒。",
            created,
            applies_to=list(ALL_STAGES), priority=100,
            hard_rules=[
                "人物行动必须关联目标、冲突和情绪变化。",
                "保留上下场、停顿、舞台方位、灯光区和声音提示。",
                "输出视频画面时把舞台调度转译为可见位置与动作，不套用影视正反打。",
                "演员外貌、服装、道具外观与负面词属于固定主体，逐镜原样复制不得改动；只有调度、姿态、交互与光影随镜头变化。",
                "道具必须在调度中写出使用交互（拿、握、递、放、指等），并写清舞台背景（幕布、布景、灯光区）。",
                "时间轴从 0 秒开始、连续不重叠、覆盖总时长，只写可见调度。",
                "对白保留原文，只补充语气、音量与停顿；后期另行配音，不要求画面模型准确发声。",
                "画面不得出现字幕、水印；负面词固定清单对所有镜头生效。",
            ],
            examples=[
                "正例：演员由下场门进入冷色灯区，停顿两秒后面向观众。",
                "正例：水袖动作、锣鼓点和追光变化写成同一可见时间轴。",
                "正例（固定主体·逐镜原样复制）：写实人像摄影，8k超高清，单反RAW原图，年轻东亚女性20岁，鹅蛋脸型，柔和面部骨骼，自然冷白细腻皮肤；深灰长衫，黑色布鞋。负面词固定：畸形五官、变形脸、夸张妆容、过度磨皮、扭曲手指、多余肢体、卡通、油画。",
                "正例（只改姿态）：图1 人物站立，身体微微侧转，双手自然垂在身体两侧，看向镜头；图2 人物坐在椅子上，身体微微前倾，单手撑住脸颊，看向侧方；图3 人物侧身站立，低头看向地面，双手放在身前。",
                "正例（调度与背景）：演员从下场门走入冷色灯区，身后深红幕布，前景桌案与茶具。",
            ],
            negative_examples=[
                "反例：删除原文明确写出的停顿和上下场。",
                "反例：用正反打替代舞台上同时可见的演员调度。",
                "反例：同一角色每镜换了发型、服装或脸型，或道具只出现在清单里而没有调度中的交互。",
            ],
            output_constraints=[
                "人物、地点、道具和原文节点只能使用输入中存在的 ID，禁止输出名称代替 ID。",
                "字段名必须与输出模板完全一致，禁止发明新字段；development/timeline 每段不超过 25 字。",
            ],
            negative_constraints=list(fixed_negative),
        )),
    ]


class KnowledgePackRepository:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write({"schema_version": "1.0", "packs": _builtin_packs()})

    @staticmethod
    def _validate_id(pack_id: str) -> str:
        value = str(pack_id or "")
        if not SAFE_ID.fullmatch(value):
            raise ValueError("invalid knowledge pack id")
        return value

    @staticmethod
    def _normalize_content(value) -> str:
        content = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
        if len(content) > MAX_CONTENT_CHARS:
            raise ValueError("knowledge pack content exceeds 200000 characters")
        if not content.strip():
            raise ValueError("knowledge pack content cannot be empty")
        return content

    def _read(self) -> Dict:
        document = json.loads(self.path.read_text(encoding="utf-8"))
        document["packs"] = [self._with_defaults(item) for item in document.get("packs") or []]
        return document

    @staticmethod
    def _with_defaults(item: Dict) -> Dict:
        normalized = dict(item)
        normalized.setdefault("applies_to", list(ALL_STAGES))
        normalized.setdefault("priority", 0)
        for key in ("hard_rules", "examples", "negative_examples", "output_constraints", "negative_constraints"):
            normalized.setdefault(key, [])
        normalized.setdefault("conflict_keys", {})
        return normalized

    @staticmethod
    def _normalize_stages(value) -> List[str]:
        stages = list(value or ALL_STAGES)
        unknown = [stage for stage in stages if stage not in ALL_STAGES]
        if unknown:
            raise ValueError("unknown knowledge rule stage: " + ", ".join(unknown))
        return list(dict.fromkeys(stages))

    @staticmethod
    def _normalize_list(value) -> List[str]:
        if isinstance(value, str):
            value = [value]
        return [str(item).strip() for item in (value or []) if str(item).strip()]

    def _write(self, data: Dict) -> None:
        handle, temp_name = tempfile.mkstemp(prefix=".knowledge-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.flush(); os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def list(self) -> List[Dict]:
        return [dict(item) for item in self._read().get("packs") or []]

    def get(self, pack_id: str) -> Dict:
        safe_id = self._validate_id(pack_id)
        item = next((item for item in self.list() if item.get("id") == safe_id), None)
        if item is None:
            raise KeyError(safe_id)
        return item

    def save_user(self, data: Dict) -> Dict:
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("knowledge pack name cannot be empty")
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        item = asdict(KnowledgePack(
            "user-" + uuid.uuid4().hex[:16], name, str(data.get("description") or "").strip(), "user",
            bool(data.get("enabled", True)), self._normalize_content(data.get("content")), now,
            applies_to=self._normalize_stages(data.get("applies_to")),
            priority=int(data.get("priority", 0)),
            hard_rules=self._normalize_list(data.get("hard_rules")),
            examples=self._normalize_list(data.get("examples")),
            negative_examples=self._normalize_list(data.get("negative_examples")),
            output_constraints=self._normalize_list(data.get("output_constraints")),
            negative_constraints=self._normalize_list(data.get("negative_constraints")),
            conflict_keys={str(key): str(value) for key, value in dict(data.get("conflict_keys") or {}).items()},
        ))
        document = self._read(); document.setdefault("packs", []).append(item); self._write(document)
        return dict(item)

    def update(self, pack_id: str, changes: Dict) -> Dict:
        safe_id = self._validate_id(pack_id); document = self._read(); packs = document.get("packs") or []
        for index, current in enumerate(packs):
            if current.get("id") != safe_id:
                continue
            allowed = {"enabled"} if current.get("source") == "builtin" else {
                "name", "description", "enabled", "content", "applies_to", "priority", "hard_rules",
                "examples", "negative_examples", "output_constraints", "negative_constraints", "conflict_keys",
            }
            updated = dict(current)
            for key in allowed:
                if key in changes:
                    updated[key] = changes[key]
            if "name" in updated and not str(updated["name"]).strip():
                raise ValueError("knowledge pack name cannot be empty")
            updated["name"] = str(updated["name"]).strip()
            updated["description"] = str(updated.get("description") or "").strip()
            updated["enabled"] = bool(updated.get("enabled"))
            updated["content"] = self._normalize_content(updated.get("content"))
            updated["applies_to"] = self._normalize_stages(updated.get("applies_to"))
            updated["priority"] = int(updated.get("priority", 0))
            for key in ("hard_rules", "examples", "negative_examples", "output_constraints", "negative_constraints"):
                updated[key] = self._normalize_list(updated.get(key))
            updated["conflict_keys"] = {str(key): str(value) for key, value in dict(updated.get("conflict_keys") or {}).items()}
            packs[index] = updated; document["packs"] = packs; self._write(document)
            return dict(updated)
        raise KeyError(safe_id)

    def delete(self, pack_id: str) -> None:
        current = self.get(pack_id)
        if current.get("source") == "builtin":
            raise ValueError("builtin knowledge packs cannot be deleted")
        document = self._read(); document["packs"] = [item for item in document.get("packs") or [] if item.get("id") != current["id"]]
        self._write(document)
