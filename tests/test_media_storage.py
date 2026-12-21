from pathlib import Path

import pytest

from app.services.media_storage import persist_audio_asset, persist_media_assets


def test_persist_audio_asset_publishes_complete_bytes_without_temp_file(tmp_path):
    content = b"complete-audio-payload"

    output = persist_audio_asset(tmp_path, "voice", content)

    assert output.parent == tmp_path
    assert output.name.startswith("voice-")
    assert output.suffix == ".mp3"
    assert output.read_bytes() == content
    assert list(tmp_path.iterdir()) == [output]


def test_persist_audio_asset_removes_temporary_file_when_publish_fails(monkeypatch, tmp_path):
    def fail_replace(self, target):
        raise OSError("simulated atomic publish failure")

    monkeypatch.setattr(Path, "replace", fail_replace)

    with pytest.raises(OSError, match="simulated atomic publish failure"):
        persist_audio_asset(tmp_path, "sfx", b"audio")

    assert list(tmp_path.iterdir()) == []


def test_persist_media_assets_publishes_complete_set(tmp_path):
    result = persist_media_assets(
        tmp_path,
        {"character.png": b"image-payload", "character-preview.png": b"preview-payload"},
    )

    assert set(result) == {"character.png", "character-preview.png"}
    assert result["character.png"].read_bytes() == b"image-payload"
    assert result["character-preview.png"].read_bytes() == b"preview-payload"
    assert {path.name for path in tmp_path.iterdir()} == set(result)


@pytest.mark.parametrize(
    "assets",
    [
        {},
        {"../escape.png": b"payload"},
        {"nested/file.png": b"payload"},
        {"": b"payload"},
        {"image.png": "not-bytes"},
    ],
)
def test_persist_media_assets_rejects_invalid_input(tmp_path, assets):
    with pytest.raises((ValueError, TypeError)):
        persist_media_assets(tmp_path, assets)

    assert not tmp_path.exists() or list(tmp_path.iterdir()) == []


def test_persist_media_assets_cleans_staged_files_when_later_staging_fails(monkeypatch, tmp_path):
    original_open = Path.open
    calls = 0

    def fail_second_stage(self, mode="r", *args, **kwargs):
        nonlocal calls
        if mode == "xb":
            calls += 1
            if calls == 2:
                raise OSError("simulated staging failure")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_second_stage)

    with pytest.raises(OSError, match="staging failure"):
        persist_media_assets(tmp_path, {"first.png": b"first", "second.png": b"second"})

    assert list(tmp_path.iterdir()) == []



def test_persist_media_assets_does_not_overwrite_existing_destination(tmp_path):
    existing = tmp_path / "first.png"
    existing.write_bytes(b"previous-good-asset")

    with pytest.raises(FileExistsError, match="destination already exists"):
        persist_media_assets(
            tmp_path,
            {"first.png": b"replacement", "second.png": b"new-asset"},
        )

    assert existing.read_bytes() == b"previous-good-asset"
    assert not (tmp_path / "second.png").exists()
    assert {path.name for path in tmp_path.iterdir()} == {"first.png"}
