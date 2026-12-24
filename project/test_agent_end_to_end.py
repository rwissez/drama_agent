# -*- coding: utf-8 -*-
"""Offline end-to-end proof for the final script-to-Jimeng handoff path."""
import io
import json
import tempfile
from zipfile import ZipFile

from test_workbench_web import _agent_web_context


def test_greenhouse_project_reaches_an_eight_shot_jimeng_package():
    with tempfile.TemporaryDirectory() as temp:
        repo, client, project_id = _agent_web_context(temp)
        elaboration = {
            "scene_id": "scene-1", "mode": "standard", "target_duration": 30,
            "items": [{
                "id": "el-1", "kind": "silent_hold", "source_node_ids": ["node-1"],
                "character_ids": ["char-a"], "location_ids": ["loc-greenhouse"],
                "prop_ids": ["prop-phone"], "source_basis": "阿青握住旧电话。",
                "expansion_reason": "保留动作后的无对白停顿",
                "visual_action": "阿青握住旧电话后停住，视线留在听筒上。",
                "dialogue": "", "estimated_duration": 3,
            }],
        }
        assert client.put(
            f"/api/projects/{project_id}/scenes/scene-1/elaboration", json=elaboration
        ).status_code == 200
        assert client.post(
            f"/api/projects/{project_id}/scenes/scene-1/elaboration/review"
        ).status_code == 200

        shots = []
        for order in range(1, 9):
            shots.append({
                "id": f"shot-{order}", "display_id": f"S001-SH{order:03d}",
                "beat_id": "beat-1", "order": order, "source_node_ids": ["node-1"],
                "visible_character_ids": ["char-a"], "primary_subject_ids": ["char-a"],
                "subject_focus": "阿青与旧电话", "subject_priority": "人物身份稳定",
                "prop_ids": ["prop-phone"], "location_id": "loc-greenhouse",
                "primary_action": f"阿青完成动作细节 {order}", "narrative_purpose": "细化原动作",
                "shot_size": "近景" if order % 2 else "特写", "camera_angle": "平视",
                "movement_candidate": "固定", "silence_seconds": 1, "estimated_duration": 3,
            })
        plan = {
            "scene_id": "scene-1",
            "beats": [{"id": "beat-1", "order": 1, "event": "阿青接触旧电话", "source_node_ids": ["node-1"]}],
            "shots": shots,
        }
        assert client.put(
            f"/api/projects/{project_id}/scenes/scene-1/coarse-plan", json=plan
        ).status_code == 200
        assert client.post(
            f"/api/projects/{project_id}/scenes/scene-1/review"
        ).status_code == 200

        image = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
        upload = client.post(f"/api/projects/{project_id}/assets", data={
            "file": (io.BytesIO(image), "aqing.png"), "entity_type": "character",
            "entity_id": "char-a", "role": "identity", "view": "front",
        }, content_type="multipart/form-data")
        assert upload.status_code == 201
        asset_id = upload.get_json()["id"]
        for shot in shots:
            response = client.put(
                f"/api/projects/{project_id}/scenes/scene-1/shots/{shot['id']}/assets",
                json={"character_asset_ids": {"char-a": [asset_id]}},
            )
            assert response.status_code == 200

        enriched_shots = []
        compiled = []
        for shot in shots:
            enriched_shots.append({
                **shot, "scene_id": "scene-1", "subjects": {
                    "primary_subject_ids": ["char-a"], "subject_focus": "阿青与听筒",
                    "subject_action": shot["primary_action"], "subject_performance": "呼吸克制，视线迟疑",
                    "subject_priority": "人物身份与服装全程稳定",
                }, "composition": {"description": "人物偏左留白", "background": "冷绿色温室暗部"},
                "camera": {"shot_size": shot["shot_size"], "angle": "平视", "primary_movement": "固定"},
                "lighting": {"description": "冷绿色环境光与电话屏幕微光"},
                "duration": {"total_seconds": 3},
                "start_state": {"description": "承接上一镜姿态"},
                "end_state": {"description": "动作完成后停住"},
            })
            compiled.append({
                "shot_id": shot["id"], "display_id": shot["display_id"],
                "providers": {"jimeng": {
                    "text": f"{shot['display_id']}，阿青，{shot['primary_action']}，冷绿色温室，平视{shot['shot_size']}，固定镜头，克制表情。",
                    "negative_prompt": "字幕，水印，人物身份漂移", "duration_seconds": 3,
                }},
            })
        repo.write_artifact(project_id, "enriched_scenes", "scene-1", {
            "scene_id": "scene-1", "shots": enriched_shots, "issues": [], "source_revision": 2,
        })
        repo.write_artifact(project_id, "compiled_prompts", "scene-1", compiled)

        package = client.post(f"/api/projects/{project_id}/jimeng-packages", json={"scene_ids": ["scene-1"]})
        assert package.status_code == 201
        payload = package.get_json()
        assert payload["manifest"]["shot_count"] == 8
        assert [item["shot_id"] for item in payload["manifest"]["shots"]] == [f"shot-{i}" for i in range(1, 9)]
        download = client.get(payload["download_url"])
        assert download.status_code == 200
        package_bytes = bytes(download.data)
        download.close()
        with ZipFile(io.BytesIO(package_bytes)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["shot_count"] == 8
            assert "references/" in "\n".join(archive.namelist())
            assert "shots/008-shot-8/prompt.txt" in archive.namelist()

        html = client.get(f"/projects/{project_id}").get_data(as_text=True)
        assert html.count("data-shot-asset-binding") == 8
        assert "生成即梦任务包" in html
