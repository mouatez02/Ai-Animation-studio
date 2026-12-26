import hashlib

import pytest

from app.services.production_recovery import (
    plan_production_recovery,
    validate_checkpoint_outputs,
)


def _artifact(path, payload):
    return {
        "path": path,
        "size_bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def test_valid_checkpoint_artifact_requires_matching_size_and_digest(tmp_path):
    payload = b"completed-stage-output"
    artifact_path = tmp_path / "assets" / "character.png"
    artifact_path.parent.mkdir()
    artifact_path.write_bytes(payload)

    valid, failures = validate_checkpoint_outputs(
        {"artifacts": [_artifact("assets/character.png", payload)]},
        tmp_path,
    )

    assert valid is True
    assert failures == []


@pytest.mark.parametrize(
    "artifact",
    [
        {"path": "../outside.png", "size_bytes": 1, "sha256": "0" * 64},
        {"path": "/absolute.png", "size_bytes": 1, "sha256": "0" * 64},
        {"path": "assets\\outside.png", "size_bytes": 1, "sha256": "0" * 64},
        {"path": "missing.png", "size_bytes": 1, "sha256": "0" * 64},
        {"path": "bad.png", "size_bytes": -1, "sha256": "0" * 64},
        {"path": "bad.png", "size_bytes": 1, "sha256": "not-a-digest"},
    ],
)
def test_invalid_checkpoint_artifact_is_rejected(tmp_path, artifact):
    valid, failures = validate_checkpoint_outputs({"artifacts": [artifact]}, tmp_path)

    assert valid is False
    assert failures


def test_checkpoint_rejects_tampered_file(tmp_path):
    artifact_path = tmp_path / "render.mp4"
    artifact_path.write_bytes(b"original")
    manifest = _artifact("render.mp4", b"original")
    artifact_path.write_bytes(b"tampered")

    valid, failures = validate_checkpoint_outputs({"artifacts": [manifest]}, tmp_path)

    assert valid is False
    assert any("byte size" in item or "SHA-256" in item for item in failures)


def test_checkpoint_rejects_symlinked_artifact_and_parent(tmp_path):
    outside = tmp_path.parent / "outside-artifact"
    outside.write_bytes(b"external")
    (tmp_path / "link.bin").symlink_to(outside)
    valid_file = _artifact("link.bin", b"external")

    valid, failures = validate_checkpoint_outputs({"artifacts": [valid_file]}, tmp_path)

    assert valid is False
    assert any("symlink" in item for item in failures)


def test_checkpoint_without_file_artifacts_is_valid(tmp_path):
    assert validate_checkpoint_outputs({"plan": {"title": "Pilot"}}, tmp_path) == (True, [])


def test_recovery_reuses_only_valid_completed_prefix_and_invalidates_downstream(tmp_path):
    payload = b"character"
    asset = tmp_path / "assets" / "character.png"
    asset.parent.mkdir()
    asset.write_bytes(payload)
    attempts = [
        {"stage_name": "planning", "attempt": 1, "status": "completed", "outputs": {"plan": {"id": "p1"}}},
        {"stage_name": "assets", "attempt": 1, "status": "completed", "outputs": {"artifacts": [_artifact("assets/character.png", payload)]}},
        {"stage_name": "audio", "attempt": 1, "status": "completed", "outputs": {"audio_url": "/media/audio/a.mp3"}},
    ]

    result = plan_production_recovery(["planning", "assets", "audio", "render"], attempts, tmp_path)

    assert result["next_stage"] == "render"
    assert list(result["reusable_checkpoints"]) == ["planning", "assets", "audio"]
    assert result["invalidated_stages"] == ["render"]
    assert result["complete"] is False


def test_recovery_stops_at_first_missing_or_corrupt_checkpoint(tmp_path):
    payload = b"character"
    asset = tmp_path / "assets" / "character.png"
    asset.parent.mkdir()
    asset.write_bytes(b"modified")
    attempts = [
        {"stage_name": "planning", "attempt": 1, "status": "completed", "outputs": {"plan": {"id": "p1"}}},
        {"stage_name": "assets", "attempt": 1, "status": "completed", "outputs": {"artifacts": [_artifact("assets/character.png", payload)]}},
        {"stage_name": "audio", "attempt": 1, "status": "completed", "outputs": {}},
        {"stage_name": "render", "attempt": 1, "status": "completed", "outputs": {}},
    ]

    result = plan_production_recovery(["planning", "assets", "audio", "render"], attempts, tmp_path)

    assert result["next_stage"] == "assets"
    assert list(result["reusable_checkpoints"]) == ["planning"]
    assert result["invalidated_stages"] == ["assets", "audio", "render"]


def test_recovery_retries_latest_failed_stage_not_its_valid_predecessor(tmp_path):
    attempts = [
        {"stage_name": "planning", "attempt": 1, "status": "completed", "outputs": {}},
        {"stage_name": "assets", "attempt": 1, "status": "failed", "outputs": None},
    ]

    result = plan_production_recovery(["planning", "assets", "audio"], attempts, tmp_path)

    assert result["next_stage"] == "assets"
    assert list(result["reusable_checkpoints"]) == ["planning"]
    assert result["invalidated_stages"] == ["assets", "audio"]


def test_recovery_uses_latest_attempt_and_reports_complete_when_all_valid(tmp_path):
    attempts = [
        {"stage_name": "planning", "attempt": 1, "status": "failed", "outputs": None},
        {"stage_name": "planning", "attempt": 2, "status": "completed", "outputs": {"plan": {"id": "p2"}}},
    ]

    result = plan_production_recovery(["planning"], attempts, tmp_path)

    assert result["complete"] is True
    assert result["next_stage"] is None
    assert result["invalidated_stages"] == []
    assert result["reusable_checkpoints"]["planning"] == {"plan": {"id": "p2"}}


@pytest.mark.parametrize("stage_order", [[], ["planning", ""], ["planning", "planning"]])
def test_recovery_rejects_invalid_stage_order(tmp_path, stage_order):
    with pytest.raises(ValueError):
        plan_production_recovery(stage_order, [], tmp_path)
