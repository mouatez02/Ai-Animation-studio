import hashlib

import pytest
from pydantic import BaseModel

from app.services.production_stage_contracts import (
    EPISODE_PRODUCTION_STAGES,
    build_artifact_manifest,
    make_stage_checkpoint,
    read_stage_checkpoint,
)


class SampleStageOutput(BaseModel):
    title: str
    media_url: str


def test_stage_registry_is_stable_and_unique():
    assert EPISODE_PRODUCTION_STAGES[0] == "episode_planning"
    assert EPISODE_PRODUCTION_STAGES[-1] == "final_quality_control"
    assert len(EPISODE_PRODUCTION_STAGES) == len(set(EPISODE_PRODUCTION_STAGES))


def test_checkpoint_serializes_pydantic_payload_and_hashes_local_media(tmp_path):
    media = tmp_path / "renders" / "shot-1.mp4"
    media.parent.mkdir()
    media.write_bytes(b"rendered-shot")
    checkpoint = make_stage_checkpoint(
        "shot_rendering",
        SampleStageOutput(title="Pilot", media_url="/media/renders/shot-1.mp4"),
        tmp_path,
    )

    assert checkpoint["schema_version"] == 1
    assert checkpoint["stage"] == "shot_rendering"
    assert checkpoint["payload"] == {
        "title": "Pilot",
        "media_url": "/media/renders/shot-1.mp4",
    }
    assert checkpoint["artifacts"] == [{
        "path": "renders/shot-1.mp4",
        "size_bytes": len(b"rendered-shot"),
        "sha256": hashlib.sha256(b"rendered-shot").hexdigest(),
    }]
    assert read_stage_checkpoint("shot_rendering", checkpoint, tmp_path) == checkpoint["payload"]


def test_checkpoint_supports_json_only_stages(tmp_path):
    checkpoint = make_stage_checkpoint(
        "episode_planning",
        {"title": "Pilot", "shot_count": 4},
        tmp_path,
    )
    assert checkpoint["artifacts"] == []
    assert read_stage_checkpoint("episode_planning", checkpoint, tmp_path)["shot_count"] == 4


@pytest.mark.parametrize("url", [
    "/media/../outside.mp4",
    "/media//empty.mp4",
    "/media/renders\\outside.mp4",
    "/media/renders/shot.mp4?download=1",
    "/media/renders/shot.mp4#fragment",
])
def test_manifest_rejects_unsafe_media_urls(tmp_path, url):
    with pytest.raises(ValueError, match="Unsafe media URL"):
        build_artifact_manifest({"video_url": url}, tmp_path)


def test_manifest_rejects_missing_or_symlinked_artifact(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_artifact_manifest({"video_url": "/media/renders/missing.mp4"}, tmp_path)

    outside = tmp_path.parent / "external.mp4"
    outside.write_bytes(b"external")
    renders = tmp_path / "renders"
    renders.mkdir()
    (renders / "link.mp4").symlink_to(outside)
    with pytest.raises(ValueError, match="symlink"):
        build_artifact_manifest({"video_url": "/media/renders/link.mp4"}, tmp_path)


def test_checkpoint_reader_rejects_wrong_stage_or_schema(tmp_path):
    checkpoint = make_stage_checkpoint("episode_planning", {"title": "Pilot"}, tmp_path)
    with pytest.raises(ValueError, match="identity"):
        read_stage_checkpoint("plan_preflight", checkpoint, tmp_path)

    checkpoint["schema_version"] = 999
    with pytest.raises(ValueError, match="schema version"):
        read_stage_checkpoint("episode_planning", checkpoint, tmp_path)


def test_checkpoint_reader_rejects_artifact_tampering(tmp_path):
    artifact = tmp_path / "audio" / "episode.mp3"
    artifact.parent.mkdir()
    artifact.write_bytes(b"original")
    checkpoint = make_stage_checkpoint(
        "audio_generation",
        {"audio_url": "/media/audio/episode.mp3"},
        tmp_path,
    )
    artifact.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="artifacts are invalid"):
        read_stage_checkpoint("audio_generation", checkpoint, tmp_path)


def test_checkpoint_rejects_non_json_payload(tmp_path):
    with pytest.raises(TypeError, match="Unsupported checkpoint value"):
        make_stage_checkpoint("episode_planning", {"bad": object()}, tmp_path)
