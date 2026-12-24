# -*- coding: utf-8 -*-
"""Configurable HTTPS image-generation adapter for project reference assets."""
from __future__ import annotations

import base64
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Callable, Dict, List, Mapping
from urllib.parse import urlparse
from urllib.request import Request, urlopen


MAX_IMAGE_BYTES = 10 * 1024 * 1024
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
RESERVED_PARAMETERS = {"model", "prompt", "response_format", "n"}


@dataclass
class ImageProfile:
    id: str
    name: str
    base_url: str
    model: str
    api_key_env: str
    size: str = "2K"
    count: int = 1
    timeout_seconds: int = 180
    extra_parameters: Dict[str, Any] = field(default_factory=dict)
    enabled: bool = True

    def __post_init__(self) -> None:
        if not SAFE_ID.fullmatch(str(self.id or "")):
            raise ValueError("图片模型配置 ID 只能包含字母、数字、下划线和连字符")
        if not all(str(value or "").strip() for value in (self.name, self.base_url, self.model, self.api_key_env)):
            raise ValueError("图片模型名称、服务地址、模型名和密钥环境变量均为必填")
        self.count = int(self.count)
        self.timeout_seconds = int(self.timeout_seconds)
        if not 1 <= self.count <= 4:
            raise ValueError("单次候选图数量必须为 1–4")
        if not 10 <= self.timeout_seconds <= 600:
            raise ValueError("图片生成超时必须为 10–600 秒")
        if not isinstance(self.extra_parameters, dict):
            raise ValueError("附加参数必须是 JSON 对象")
        overlap = RESERVED_PARAMETERS.intersection(self.extra_parameters)
        if overlap:
            raise ValueError("附加参数不能覆盖保留字段：" + "、".join(sorted(overlap)))


class ImageGenerationConfigStore:
    def __init__(self, root: str | Path = "config"):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.profiles_path = self.root / "image_profiles.json"

    def save_profiles(self, profiles: List[ImageProfile]) -> None:
        payload = json.dumps([asdict(item) for item in profiles], ensure_ascii=False, indent=2)
        handle, temporary_name = tempfile.mkstemp(prefix=".image-profiles-", suffix=".tmp", dir=self.root)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, self.profiles_path)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)

    def load_profiles(self) -> List[ImageProfile]:
        if not self.profiles_path.is_file():
            return []
        data = json.loads(self.profiles_path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("image_profiles.json 必须是数组")
        return [ImageProfile(**item) for item in data if isinstance(item, Mapping)]

    def get_profile(self, profile_id: str) -> ImageProfile:
        profile = next((item for item in self.load_profiles() if item.id == profile_id and item.enabled), None)
        if profile is None:
            raise ValueError(f"未知或已停用的图片模型配置：{profile_id}")
        return profile

    def profile_status(self, profile_id: str) -> Dict[str, Any]:
        profile = self.get_profile(profile_id)
        return {
            "id": profile.id,
            "name": profile.name,
            "base_url": profile.base_url,
            "model": profile.model,
            "api_key_env": profile.api_key_env,
            "size": profile.size,
            "count": profile.count,
            "timeout_seconds": profile.timeout_seconds,
            "extra_parameters": dict(profile.extra_parameters),
            "key_configured": bool(os.getenv(profile.api_key_env)),
        }


def _default_transport(url: str, headers: Mapping[str, str], payload: Mapping[str, Any], timeout: int) -> Dict[str, Any]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=dict(headers),
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(2 * 1024 * 1024)
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError("生图服务返回的不是 JSON 对象")
    return data


def _is_image(content: bytes) -> bool:
    return (
        content.startswith(b"\x89PNG\r\n\x1a\n")
        or content.startswith(b"\xff\xd8\xff")
        or (len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP")
    )


def generate_images(
    profile: ImageProfile,
    prompt: str,
    negative_prompt: str = "",
    *,
    transport: Callable[[str, Mapping[str, str], Mapping[str, Any], int], Mapping[str, Any]] | None = None,
) -> List[bytes]:
    parsed = urlparse(profile.base_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("图片模型服务地址必须是有效 HTTPS 地址")
    key = os.getenv(profile.api_key_env, "").strip()
    if not key:
        raise RuntimeError(f"图片模型密钥未配置：请设置环境变量 {profile.api_key_env}")
    clean_prompt = str(prompt or "").strip()
    if not clean_prompt:
        raise ValueError("生图 Prompt 不能为空")
    if negative_prompt.strip():
        clean_prompt += "\n避免出现：" + negative_prompt.strip()
    payload: Dict[str, Any] = {
        "model": profile.model,
        "prompt": clean_prompt,
        "size": profile.size,
        "n": profile.count,
        "response_format": "b64_json",
        **profile.extra_parameters,
    }
    endpoint = profile.base_url.rstrip("/") + "/images/generations"
    caller = transport or _default_transport
    response = caller(
        endpoint,
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        payload,
        profile.timeout_seconds,
    )
    rows = response.get("data") if isinstance(response, Mapping) else None
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("生图服务没有返回图片数据")
    images: List[bytes] = []
    for row in rows[: profile.count]:
        encoded = row.get("b64_json") if isinstance(row, Mapping) else None
        if not isinstance(encoded, str) or not encoded:
            raise RuntimeError("生图服务未按 b64_json 格式返回图片")
        try:
            content = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc:
            raise RuntimeError("生图服务返回了无效图片编码") from exc
        if len(content) > MAX_IMAGE_BYTES:
            raise RuntimeError("生成图片超过 10 MB 限制")
        if not _is_image(content):
            raise RuntimeError("生图服务返回的内容不是受支持图片")
        images.append(content)
    return images
