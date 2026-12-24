# -*- coding: utf-8 -*-
import base64
import json
import os
import time

import pytest

from image_generation import ImageGenerationConfigStore, ImageProfile, generate_images


PNG = b"\x89PNG\r\n\x1a\n" + b"generated"


def test_image_profile_store_never_persists_secret(tmp_path, monkeypatch):
    store = ImageGenerationConfigStore(tmp_path)
    profile = ImageProfile(
        id="seedream", name="Seedream", base_url="https://ark.example/api/v3",
        model="seedream-model", api_key_env="ARK_API_KEY", size="2K", count=2,
        extra_parameters={"watermark": False},
    )
    store.save_profiles([profile])
    text = (tmp_path / "image_profiles.json").read_text(encoding="utf-8")
    assert "ARK_API_KEY" in text and "secret-value" not in text
    monkeypatch.setenv("ARK_API_KEY", "secret-value")
    assert store.profile_status("seedream")["key_configured"] is True
    assert store.get_profile("seedream") == profile


def test_generate_images_uses_b64_response_and_adjustable_parameters(monkeypatch):
    monkeypatch.setenv("ARK_API_KEY", "secret")
    profile = ImageProfile(
        id="seedream", name="Seedream", base_url="https://ark.example/api/v3/",
        model="seedream-model", api_key_env="ARK_API_KEY", size="2K", count=2,
        extra_parameters={"watermark": False, "sequential_image_generation": "disabled"},
    )
    calls = []

    def transport(url, headers, payload, timeout):
        calls.append((url, headers, payload, timeout))
        return {"data": [{"b64_json": base64.b64encode(PNG).decode()}] * 2}

    images = generate_images(profile, "人物正面设定图", "水印，文字", transport=transport)
    assert images == [PNG, PNG]
    url, headers, payload, timeout = calls[0]
    assert url == "https://ark.example/api/v3/images/generations"
    assert headers["Authorization"] == "Bearer secret"
    assert payload["model"] == "seedream-model"
    assert payload["size"] == "2K" and payload["response_format"] == "b64_json"
    assert payload["watermark"] is False
    assert "人物正面设定图" in payload["prompt"] and "水印，文字" in payload["prompt"]
    assert timeout == profile.timeout_seconds


def test_generation_rejects_unsafe_or_invalid_responses(monkeypatch):
    monkeypatch.setenv("ARK_API_KEY", "secret")
    profile = ImageProfile("p", "P", "http://unsafe.example/v1", "m", "ARK_API_KEY")
    with pytest.raises(ValueError, match="HTTPS"):
        generate_images(profile, "prompt", transport=lambda *args: {})

    profile.base_url = "https://safe.example/v1"
    with pytest.raises(RuntimeError, match="图片"):
        generate_images(profile, "prompt", transport=lambda *args: {"data": [{"b64_json": base64.b64encode(b"text").decode()}]})


def test_missing_key_stops_before_transport(tmp_path):
    os.environ.pop("MISSING_IMAGE_KEY", None)
    profile = ImageProfile("p", "P", "https://safe.example/v1", "m", "MISSING_IMAGE_KEY")
    called = False

    def transport(*args):
        nonlocal called
        called = True
        return {}

    with pytest.raises(RuntimeError, match="密钥"):
        generate_images(profile, "prompt", transport=transport)
    assert called is False


def test_web_generation_saves_candidates_without_auto_binding(tmp_path, monkeypatch):
    import app as webapp
    from model_routing import ModelConfigStore
    from test_workbench_web import _agent_web_context

    repo, client, project_id = _agent_web_context(str(tmp_path))
    webapp.image_config_store = ImageGenerationConfigStore(tmp_path / "image-config")
    webapp.image_config_store.save_profiles([
        ImageProfile("seedream", "Seedream", "https://ark.example/api/v3", "seedream", "ARK_API_KEY")
    ])
    monkeypatch.setenv("ARK_API_KEY", "secret")
    monkeypatch.setattr(webapp, "generate_images", lambda profile, prompt, negative: [PNG, PNG])
    plan = {"scene_id": "scene-1", "beats": [{"id": "beat-1", "order": 1, "source_node_ids": ["node-1"]}], "shots": [{
        "id": "shot-1", "beat_id": "beat-1", "order": 1, "source_node_ids": ["node-1"],
        "visible_character_ids": ["char-a"], "primary_subject_ids": ["char-a"],
        "subject_focus": "阿青", "subject_priority": "身份稳定", "prop_ids": ["prop-phone"],
        "location_id": "loc-greenhouse", "primary_action": "握住电话", "shot_size": "近景",
        "camera_angle": "平视", "movement_candidate": "固定", "estimated_duration": 3,
    }]}
    assert client.put(f"/api/projects/{project_id}/scenes/scene-1/coarse-plan", json=plan).status_code == 200
    response = client.post(
        f"/api/projects/{project_id}/scenes/scene-1/shots/shot-1/generate-asset",
        json={"profile_id": "seedream", "entity_type": "character", "entity_id": "char-a", "role": "reference", "view": "front"},
    )
    assert response.status_code == 201
    assets = response.get_json()["assets"]
    assert len(assets) == 2 and all(item["entity_id"] == "char-a" for item in assets)
    assert len(client.get(f"/api/projects/{project_id}/assets").get_json()["assets"]) == 2
    binding = repo.read_artifact(project_id, "shot_asset_bindings", "scene-1")
    assert binding is None
    forged = client.post(
        f"/api/projects/{project_id}/scenes/scene-1/shots/shot-1/generate-asset",
        json={"profile_id": "seedream", "entity_type": "character", "entity_id": "char-other", "role": "reference", "view": "front"},
    )
    assert forged.status_code == 422


def test_image_profile_can_be_adjusted_from_model_settings(tmp_path):
    import app as webapp
    from test_workbench_web import _agent_web_context

    _, client, _ = _agent_web_context(str(tmp_path))
    webapp.image_config_store = ImageGenerationConfigStore(tmp_path / "image-config")
    response = client.post("/settings/models", data={
        "action": "image_profile", "id": "seedream-local", "name": "我的 Seedream",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3", "model": "my-endpoint-id",
        "api_key_env": "ARK_API_KEY", "size": "2K", "count": "3", "timeout_seconds": "240",
        "extra_parameters": json.dumps({"watermark": False, "sequential_image_generation": "disabled"}),
    })
    assert response.status_code == 302
    page = client.get("/settings/models").get_data(as_text=True)
    assert "我的 Seedream" in page and "my-endpoint-id" in page and "ARK_API_KEY" in page
    assert "图片模型" in page and "Seedance 是视频模型" in page
    saved = webapp.image_config_store.get_profile("seedream-local")
    assert saved.count == 3 and saved.timeout_seconds == 240 and saved.extra_parameters["watermark"] is False


def test_async_job_persists_candidates_then_manual_adoption_binds_one(tmp_path, monkeypatch):
    import app as webapp
    from test_workbench_web import _agent_web_context

    repo, client, project_id = _agent_web_context(str(tmp_path))
    webapp.image_config_store = ImageGenerationConfigStore(tmp_path / "image-config")
    webapp.image_config_store.save_profiles([
        ImageProfile("seedream", "Seedream", "https://ark.example/api/v3", "seedream", "ARK_API_KEY")
    ])
    monkeypatch.setenv("ARK_API_KEY", "secret")
    monkeypatch.setattr(webapp, "generate_images", lambda profile, prompt, negative: [PNG, PNG])
    plan = {"scene_id": "scene-1", "beats": [{"id": "beat-1", "order": 1, "source_node_ids": ["node-1"]}], "shots": [{
        "id": "shot-1", "beat_id": "beat-1", "order": 1, "source_node_ids": ["node-1"],
        "visible_character_ids": ["char-a"], "primary_subject_ids": ["char-a"], "subject_focus": "阿青",
        "subject_priority": "身份稳定", "prop_ids": [], "location_id": "", "primary_action": "停住",
        "shot_size": "近景", "camera_angle": "平视", "movement_candidate": "固定", "estimated_duration": 3,
    }]}
    assert client.put(f"/api/projects/{project_id}/scenes/scene-1/coarse-plan", json=plan).status_code == 200
    submitted = client.post(
        f"/api/projects/{project_id}/scenes/scene-1/shots/shot-1/image-jobs",
        json={"profile_id": "seedream", "entity_type": "character", "entity_id": "char-a", "role": "reference", "view": "front"},
    )
    assert submitted.status_code == 202
    job_id = submitted.get_json()["id"]
    for _ in range(100):
        state = client.get(f"/api/projects/{project_id}/image-jobs/{job_id}").get_json()
        if state["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.01)
    assert state["status"] == "succeeded" and len(state["assets"]) == 2
    assert all(item["status"] == "candidate" and item["generation_job_id"] == job_id for item in state["assets"])
    chosen = state["assets"][0]
    adopted = client.post(f"/api/projects/{project_id}/scenes/scene-1/shots/shot-1/assets/{chosen['id']}/adopt")
    assert adopted.status_code == 200
    assert adopted.get_json()["asset"]["status"] == "adopted"
    binding = repo.read_artifact(project_id, "shot_asset_bindings", "scene-1")["bindings"]["shot-1"]
    assert binding["character_asset_ids"] == {"char-a": [chosen["id"]]}
    assert state["assets"][1]["id"] not in binding["character_asset_ids"]["char-a"]
    page = client.get(f"/projects/{project_id}").get_data(as_text=True)
    assert "最近生图任务（刷新后仍保留）" in page and job_id in page
