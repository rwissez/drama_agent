# -*- coding: utf-8 -*-
"""保守的中文话剧/连续剧文本解析器。"""
from __future__ import annotations

import hashlib
import re
from typing import List, Tuple

from domain.script_structure import PreprocessResult, SceneUnitCandidate, SourceNode


HEADING_RE = re.compile(
    r"^\s*(?P<number>\d+(?:[-－—.]\d+)?)\s+"
    r"(?P<location>[^\[【（(]+?)\s*"
    r"(?:[\[【（(](?P<time>[^\]】）)]+)[\]】）)])?\s*"
    r"(?:[\[【（(](?P<io>内|外|内景|外景)[\]】）)])?\s*$"
)
ACT_HEADING_RE = re.compile(
    r"^(?:【|\[)?(?P<label>第?[一二三四五六七八九十百零〇0-9]+(?:幕|场)(?:\s*[:：]\s*[^】\]]+)?)(?:】|\])?$"
)
SCENE_META_RE = re.compile(r"^(?P<kind>时间|地点)\s*[:：]\s*(?P<value>.+?)[。.]?$")
CHARACTER_LIST_RE = re.compile(r"^\s*人物\s*[：:]\s*(?P<names>.+?)\s*$")
DIALOGUE_RE = re.compile(
    r"^\s*(?P<speaker>[\u4e00-\u9fffA-Za-z0-9·_]{1,20})"
    r"(?:[（(](?P<emotion>[^）)]+)[）)])?\s*[：:]\s*(?P<text>.+?)\s*$"
)
NOTE_RE = re.compile(r"^\s*[（(](?P<text>.+)[）)]\s*$")
SILENCE_RE = re.compile(r"(?:沉默|静默|无言|没有回答|停顿)(?:\s*[一二三四五六七八九十\d.]+\s*秒)?")
ACTION_MARKERS = ("△", "▲", "※", "【动作】", "动作：", "动作:")


def _plain_line(raw: str) -> str:
    """去除常见 Markdown 外壳，但保留原文与偏移。"""
    text = raw.strip()
    text = re.sub(r"^#{1,6}\s*", "", text)
    text = re.sub(r"^[-*+]\s+", "", text)
    while len(text) >= 4 and text.startswith("**") and text.endswith("**"):
        text = text[2:-2].strip()
    return text.replace("**", "").replace("__", "").strip()


def _stable_id(prefix: str, text: str, order: int) -> str:
    digest = hashlib.sha1(f"{prefix}|{order}|{text}".encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{digest}"


def _iter_lines_with_offsets(text: str):
    offset = 0
    for raw_with_end in text.splitlines(keepends=True):
        raw = raw_with_end.rstrip("\r\n")
        yield raw, offset, offset + len(raw)
        offset += len(raw_with_end)
    if text and not text.endswith(("\n", "\r")):
        return
    if not text:
        return


def _classify(raw: str) -> Tuple[str, str, float, dict]:
    stripped = _plain_line(raw)
    act_heading = ACT_HEADING_RE.match(stripped)
    if act_heading:
        label = act_heading.group("label").strip()
        return "heading", label, 0.99, {"heading_kind": "act", "heading_label": label}
    heading = HEADING_RE.match(stripped)
    if heading:
        return "heading", stripped, 0.99, heading.groupdict()
    people = CHARACTER_LIST_RE.match(stripped)
    if people:
        names = [item.strip() for item in re.split(r"[，,、]", people.group("names")) if item.strip()]
        return "character_list", stripped, 0.99, {"character_names": names}
    scene_meta = SCENE_META_RE.match(stripped)
    if scene_meta:
        return "scene_meta", scene_meta.group("value").strip(), 0.98, scene_meta.groupdict()
    note = NOTE_RE.match(stripped)
    if note:
        note_text = note.group("text").strip()
        if re.match(r"^(?:沉默|静默|无言|停顿)", note_text):
            return "silence", note_text.strip("。"), 0.95, {}
        return "note", note_text, 0.9, {}
    if SILENCE_RE.search(stripped) and len(stripped) <= 20:
        return "silence", stripped.strip("（）()。"), 0.95, {}
    dialogue = DIALOGUE_RE.match(stripped)
    if dialogue:
        return "dialogue", dialogue.group("text").strip(), 0.97, {
            "speaker": dialogue.group("speaker").strip(),
            "emotion": (dialogue.group("emotion") or "").strip() or None,
        }
    if stripped.startswith(ACTION_MARKERS):
        text = stripped
        for marker in ACTION_MARKERS:
            if text.startswith(marker):
                text = text[len(marker):].strip()
                break
        return "action", text, 0.96, {}
    return "action", stripped, 0.55, {}


def parse_source_nodes(text: str) -> List[SourceNode]:
    nodes: List[SourceNode] = []
    for raw, start, end in _iter_lines_with_offsets(text):
        if not raw.strip():
            continue
        node_type, clean_text, confidence, extra = _classify(raw)
        order = len(nodes) + 1
        nodes.append(
            SourceNode(
                id=_stable_id("node", raw, order),
                order=order,
                node_type=node_type,
                raw_text=raw,
                text=clean_text,
                source_start=start,
                source_end=end,
                parser_confidence=confidence,
                speaker=extra.get("speaker"),
                emotion=extra.get("emotion"),
                character_names=list(extra.get("character_names") or []),
            )
        )
    return nodes


def _heading_fields(text: str):
    plain = _plain_line(text)
    if ACT_HEADING_RE.match(plain):
        return "", "", ""
    match = HEADING_RE.match(plain)
    if not match:
        return "", "", ""
    data = match.groupdict()
    return (data.get("location") or "").strip(), (data.get("time") or "").strip(), (data.get("io") or "").replace("景", "")


def _group_scenes(nodes: List[SourceNode], text: str) -> List[SceneUnitCandidate]:
    scenes: List[SceneUnitCandidate] = []
    current: SceneUnitCandidate = None
    has_explicit_heading = any(node.node_type == "heading" for node in nodes)
    for node in nodes:
        if node.node_type == "heading" or (current is None and not has_explicit_heading):
            if current is not None:
                current.source_end = node.source_start
            location, time_label, interior_exterior = _heading_fields(node.raw_text) if node.node_type == "heading" else ("", "", "")
            order = len(scenes) + 1
            current = SceneUnitCandidate(
                id=_stable_id("scene", node.raw_text if node.node_type == "heading" else text, order),
                order=order,
                heading=node.text if node.node_type == "heading" else "未标注场次",
                location=location,
                time_label=time_label,
                interior_exterior=interior_exterior,
                source_start=node.source_start,
                source_end=len(text),
            )
            scenes.append(current)
        if current is None:
            continue
        if node.node_type == "scene_meta":
            meta = SCENE_META_RE.match(_plain_line(node.raw_text))
            value = (meta.group("value") if meta else node.text).strip().rstrip("。.")
            if meta and meta.group("kind") == "地点":
                current.location = value
            elif meta and meta.group("kind") == "时间":
                current.time_label = value
        current.node_ids.append(node.id)
        current.source_end = max(current.source_end, node.source_end)
    return scenes


def _coverage(text: str, nodes: List[SourceNode]) -> float:
    relevant = {index for index, char in enumerate(text) if not char.isspace()}
    if not relevant:
        return 1.0
    covered = set()
    for node in nodes:
        covered.update(index for index in range(node.source_start, node.source_end) if index in relevant)
    return round(len(covered) / len(relevant), 6)


def preprocess_script(text: str) -> PreprocessResult:
    text = text or ""
    nodes = parse_source_nodes(text)
    warnings = []
    if nodes and not any(node.node_type == "heading" for node in nodes):
        warnings.append("未识别显式场景标题，已按单场处理。")
    return PreprocessResult(
        source_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        normalized_text=text,
        nodes=nodes,
        scenes=_group_scenes(nodes, text),
        coverage_ratio=_coverage(text, nodes),
        warnings=warnings,
    )
