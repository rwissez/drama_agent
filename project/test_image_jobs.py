# -*- coding: utf-8 -*-
from pathlib import Path

import pytest

from image_jobs import ImageGenerationJobStore


def test_job_lifecycle_is_persistent_and_retry_is_non_destructive(tmp_path):
    store = ImageGenerationJobStore(tmp_path)
    first = store.create({
        "project_id": "p1", "scene_id": "scene-1", "shot_id": "shot-1",
        "profile_id": "seedream", "requirement": {"entity_type": "character", "entity_id": "char-a"},
        "prompt": "portrait", "negative_prompt": "watermark",
    })
    assert first["status"] == "queued" and first["attempt"] == 1
    running = store.transition(first["id"], "running")
    assert running["status"] == "running" and running["started_at"]
    failed = store.transition(first["id"], "failed", error="timeout")
    assert failed["error"] == "timeout" and failed["finished_at"]
    restored = ImageGenerationJobStore(tmp_path).get(first["id"])
    assert restored == failed

    retry = store.retry(first["id"])
    assert retry["id"] != first["id"] and retry["attempt"] == 2
    assert retry["parent_job_id"] == first["id"] and retry["status"] == "queued"
    assert store.get(first["id"])["status"] == "failed"


def test_job_state_machine_rejects_invalid_transitions(tmp_path):
    store = ImageGenerationJobStore(tmp_path)
    job = store.create({"project_id": "p1", "prompt": "x"})
    with pytest.raises(ValueError, match="状态"):
        store.transition(job["id"], "succeeded", asset_ids=["asset-1"])
    store.transition(job["id"], "running")
    done = store.transition(job["id"], "succeeded", asset_ids=["asset-1"])
    assert done["asset_ids"] == ["asset-1"]
    with pytest.raises(ValueError, match="状态"):
        store.transition(job["id"], "running")


def test_job_store_rejects_unsafe_ids(tmp_path):
    store = ImageGenerationJobStore(tmp_path)
    with pytest.raises(ValueError):
        store.get("../outside")
    assert not list(Path(tmp_path).glob("*.json"))


def test_interrupted_jobs_are_recovered_as_retryable_failures(tmp_path):
    store = ImageGenerationJobStore(tmp_path)
    queued = store.create({"project_id": "p1", "prompt": "queued"})
    running = store.create({"project_id": "p1", "prompt": "running"})
    store.transition(running["id"], "running")
    recovered = store.recover_interrupted()
    assert {item["id"] for item in recovered} == {queued["id"], running["id"]}
    assert all(item["status"] == "failed" and "中断" in item["error"] for item in recovered)
    assert store.retry(queued["id"])["attempt"] == 2
