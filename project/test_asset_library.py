# -*- coding: utf-8 -*-
"""项目素材库的行为测试。"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tempfile

import pytest

from asset_library import (
    AssetRecord,
    MissingAssetRequirement,
    ShotAssetBinding,
    compile_missing_asset_prompts,
    delete_asset,
    load_asset_index,
    save_asset,
    set_asset_status,
)
from domain.models import (
    AppearanceProfile,
    ArtDirectionOption,
    CharacterProfile,
    LocationProfile,
    PropProfile,
    StoryBible,
)
from domain.storyboard import CoarseShot


PNG = b"\x89PNG\r\n\x1a\n" + b"minimal-png"
JPEG = b"\xff\xd8\xff\xe0" + b"minimal-jpeg"
WEBP = b"RIFF\x08\x00\x00\x00WEBP" + b"minimal-webp"


@pytest.mark.parametrize(
    ("content", "name", "extension", "media_type"),
    [
        (PNG, "portrait.png", ".png", "image/png"),
        (JPEG, "portrait.jpg", ".jpg", "image/jpeg"),
        (WEBP, "portrait.webp", ".webp", "image/webp"),
    ],
)
def test_save_asset_recognizes_image_magic_and_uses_internal_name(content, name, extension, media_type):
    """Changing the magic signature or public filename must reject unsafe uploads."""
    with tempfile.TemporaryDirectory() as temp:
        record = save_asset(temp, BytesIO(content), name, "character", "char-qing", "reference", "front")

        assert record.content_type == media_type
        assert record.stored_filename.startswith("asset-")
        assert record.stored_filename.endswith(extension)
        assert "/" not in record.stored_filename and "\\" not in record.stored_filename
        assert record.sha256 == sha256(content).hexdigest()
        assert (Path(temp) / "assets" / "files" / record.stored_filename).read_bytes() == content
        assert load_asset_index(temp) == [record]


def test_asset_records_and_bindings_round_trip_without_losing_multiple_references():
    """A serialization regression must not drop a second reference image or endpoint image."""
    record = AssetRecord(
        id="asset-1", entity_type="character", entity_id="char-qing", role="reference", view="left",
        original_filename="qing.png", stored_filename="asset-1.png", content_type="image/png",
        size_bytes=12, sha256="a" * 64, created_at="2026-09-18T10:00:00+08:00",
    )
    binding = ShotAssetBinding(
        shot_id="shot-1",
        character_asset_ids={"char-qing": ["asset-1", "asset-2"]},
        location_asset_ids=["asset-3"], prop_asset_ids={"prop-phone": ["asset-4"]},
        first_frame_asset_ids=["asset-5"], last_frame_asset_ids=["asset-6"],
    )
    requirement = MissingAssetRequirement(
        entity_type="frame", entity_id="shot-1", role="first_frame", view="start",
        prompt="first frame", negative_prompt="text, watermark",
    )

    assert AssetRecord.from_dict(record.to_dict()) == record
    assert ShotAssetBinding.from_dict(binding.to_dict()) == binding
    assert MissingAssetRequirement.from_dict(requirement.to_dict()) == requirement


def test_save_asset_rejects_non_images_and_files_over_ten_mebibytes():
    """Removing size or magic validation must make binary uploads reach the library."""
    with tempfile.TemporaryDirectory() as temp:
        with pytest.raises(ValueError, match="image"):
            save_asset(temp, BytesIO(b"plain text"), "pretends.png", "prop", "prop-phone", "reference", "detail")
        with pytest.raises(ValueError, match="10 MB"):
            save_asset(
                temp,
                BytesIO(PNG + b"x" * (10 * 1024 * 1024)),
                "large.png", "prop", "prop-phone", "reference", "detail",
            )


def test_delete_asset_removes_file_index_entry_and_every_binding_reference():
    """Removing only the file would leave stale shot bindings for downstream packaging."""
    with tempfile.TemporaryDirectory() as temp:
        record = save_asset(temp, BytesIO(PNG), "qing.png", "character", "char-qing", "reference", "front")
        bindings = [
            ShotAssetBinding(shot_id="shot-1", character_asset_ids={"char-qing": [record.id, "asset-other"]}),
            ShotAssetBinding(shot_id="shot-2", first_frame_asset_ids=[record.id], last_frame_asset_ids=[record.id]),
        ]

        deleted = delete_asset(temp, record.id, bindings)

        assert deleted == record
        assert load_asset_index(temp) == []
        assert not (Path(temp) / "assets" / "files" / record.stored_filename).exists()
        assert bindings[0].character_asset_ids == {"char-qing": ["asset-other"]}
        assert bindings[1].first_frame_asset_ids == []
        assert bindings[1].last_frame_asset_ids == []


def _bible_and_shot():
    bible = StoryBible(
        characters=[CharacterProfile(
            id="char-qing", name="阿青", appearance=AppearanceProfile(summary="短黑发，深色风衣，左眉浅疤"),
            base_costume="深色风衣",
        )],
        locations=[LocationProfile(id="loc-greenhouse", name="温室", stable_visual_description="潮湿玻璃温室，冷蓝晨光")],
        props=[PropProfile(id="prop-phone", name="旧电话", stable_visual_description="磨损的黑色转盘电话")],
        art_direction_options=[ArtDirectionOption(
            id="art-1", name="冷峻写实", positive_prompt="cinematic realism, cool dawn light",
            negative_prompt="text, watermark, deformed hands",
        )],
        selected_art_direction_id="art-1",
    )
    shot = CoarseShot(
        id="shot-1", beat_id="beat-1", order=1, visible_character_ids=["char-qing"],
        prop_ids=["prop-phone"], location_id="loc-greenhouse", primary_action="阿青握住旧电话",
        shot_size="近景", camera_angle="过肩",
    )
    return bible, shot


def test_compile_missing_prompts_covers_entities_and_both_end_frames_deterministically():
    """Dropping an entity or changing prompt order must make a manual generation package incomplete."""
    bible, shot = _bible_and_shot()
    binding = ShotAssetBinding(shot_id=shot.id)

    first = compile_missing_asset_prompts(bible, shot, binding)
    second = compile_missing_asset_prompts(bible, shot, binding)

    assert first == second
    assert [(item.entity_type, item.entity_id, item.role) for item in first] == [
        ("character", "char-qing", "reference"),
        ("location", "loc-greenhouse", "reference"),
        ("prop", "prop-phone", "reference"),
        ("frame", "shot-1", "first_frame"),
        ("frame", "shot-1", "last_frame"),
    ]
    assert all(isinstance(item, MissingAssetRequirement) for item in first)
    character_prompt = first[0].prompt
    assert "阿青" in character_prompt and "短黑发，深色风衣，左眉浅疤" in character_prompt
    assert "front view" in character_prompt and "cinematic realism, cool dawn light" in character_prompt
    assert "text, watermark, deformed hands" in first[0].negative_prompt
    assert "extra limbs" in first[0].negative_prompt
    assert "first frame" in first[-2].prompt and "last frame" in first[-1].prompt


def test_compile_missing_prompts_omits_only_bound_requirements():
    """A reference bound to one requirement must not suppress prompts for other required images."""
    bible, shot = _bible_and_shot()
    binding = ShotAssetBinding(
        shot_id=shot.id,
        character_asset_ids={"char-qing": ["asset-char"]},
        location_asset_ids=["asset-location"],
        prop_asset_ids={"prop-phone": ["asset-prop"]},
        first_frame_asset_ids=["asset-first"],
    )

    missing = compile_missing_asset_prompts(bible, shot, binding)

    assert [(item.entity_type, item.role) for item in missing] == [("frame", "last_frame")]


def test_candidate_status_can_be_adopted_without_deleting_other_versions(tmp_path):
    first = save_asset(tmp_path, BytesIO(PNG), "one.png", "character", "char-qing", "reference", "front", generation_job_id="job-1")
    second = save_asset(tmp_path, BytesIO(JPEG), "two.jpg", "character", "char-qing", "reference", "front", generation_job_id="job-2", parent_asset_id=first.id)
    adopted = set_asset_status(tmp_path, second.id, "adopted")
    records = load_asset_index(tmp_path)
    assert adopted.status == "adopted" and adopted.parent_asset_id == first.id
    assert next(item for item in records if item.id == first.id).status == "candidate"
    assert len(records) == 2
