import os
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
    def fail_link(source, destination, *args, **kwargs):
        raise OSError("simulated atomic publish failure")

    monkeypatch.setattr(os, "link", fail_link)

    with pytest.raises(OSError, match="simulated atomic publish failure"):
        persist_audio_asset(tmp_path, "sfx", b"audio")

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("prefix", ["", ".", "..", "../escape", "nested/name", "bad\\x00name"])
def test_persist_audio_asset_rejects_unsafe_prefix(tmp_path, prefix):
    with pytest.raises(ValueError, match="prefix"):
        persist_audio_asset(tmp_path, prefix, b"audio")

    assert not tmp_path.exists() or list(tmp_path.iterdir()) == []


def test_persist_audio_asset_rejects_non_bytes_content(tmp_path):
    with pytest.raises(TypeError, match="bytes"):
        persist_audio_asset(tmp_path, "voice", "not-bytes")

    assert not tmp_path.exists() or list(tmp_path.iterdir()) == []


def test_persist_audio_asset_does_not_overwrite_existing_destination(monkeypatch, tmp_path):
    token = "a" * 32
    destination = tmp_path / f"voice-{token}.mp3"

    class FixedUUID:
        hex = token

    monkeypatch.setattr("app.services.media_storage.uuid.uuid4", lambda: FixedUUID())
    destination.write_bytes(b"existing-audio")

    with pytest.raises(FileExistsError):
        persist_audio_asset(tmp_path, "voice", b"new-audio")

    assert destination.read_bytes() == b"existing-audio"
    assert {path.name for path in tmp_path.iterdir()} == {destination.name}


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



def test_persist_media_assets_rolls_back_only_its_own_links_when_later_link_fails(monkeypatch, tmp_path):
    original_link = os.link
    calls = 0

    def fail_second_link(source, destination, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated grouped publication failure")
        return original_link(source, destination, *args, **kwargs)

    monkeypatch.setattr(os, "link", fail_second_link)

    with pytest.raises(OSError, match="grouped publication failure"):
        persist_media_assets(tmp_path, {"first.png": b"first", "second.png": b"second"})

    assert list(tmp_path.iterdir()) == []


def test_persist_media_assets_preserves_destination_created_after_preflight(monkeypatch, tmp_path):
    original_link = os.link
    raced_destination = tmp_path / "first.png"

    def create_racing_destination(source, destination, *args, **kwargs):
        if Path(destination) == raced_destination and not raced_destination.exists():
            raced_destination.write_bytes(b"concurrent-writer-asset")
        return original_link(source, destination, *args, **kwargs)

    monkeypatch.setattr(os, "link", create_racing_destination)

    with pytest.raises(FileExistsError):
        persist_media_assets(tmp_path, {"first.png": b"our-first", "second.png": b"our-second"})

    assert raced_destination.read_bytes() == b"concurrent-writer-asset"
    assert not (tmp_path / "second.png").exists()
    assert {path.name for path in tmp_path.iterdir()} == {"first.png"}



def test_persist_media_assets_cleans_current_file_when_fsync_fails(monkeypatch, tmp_path):
    def fail_fsync(_descriptor):
        raise OSError("simulated staged-file fsync failure")

    monkeypatch.setattr(os, "fsync", fail_fsync)

    with pytest.raises(OSError, match="staged-file fsync failure"):
        persist_media_assets(tmp_path, {"first.png": b"first"})

    assert list(tmp_path.iterdir()) == []



def test_persist_media_assets_rollback_preserves_destination_replaced_by_concurrent_writer(
    monkeypatch, tmp_path
):
    original_link = os.link
    calls = 0
    first_destination = tmp_path / "first.png"

    def replace_first_then_fail(source, destination, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            first_destination.unlink()
            first_destination.write_bytes(b"concurrent-replacement")
            raise OSError("simulated later publication failure")
        return original_link(source, destination, *args, **kwargs)

    monkeypatch.setattr(os, "link", replace_first_then_fail)

    with pytest.raises(OSError, match="later publication failure"):
        persist_media_assets(tmp_path, {"first.png": b"our-first", "second.png": b"our-second"})

    assert first_destination.read_bytes() == b"concurrent-replacement"
    assert not (tmp_path / "second.png").exists()
    assert {path.name for path in tmp_path.iterdir()} == {"first.png"}


@pytest.mark.parametrize("filename", [".", "..", "bad\x00name.png"])
def test_persist_media_assets_rejects_dot_and_null_byte_filenames(tmp_path, filename):
    with pytest.raises(ValueError, match="plain filenames"):
        persist_media_assets(tmp_path, {filename: b"payload"})

    assert list(tmp_path.iterdir()) == []


def test_cleanup_generated_images_removes_only_owned_direct_child_pngs(tmp_path):
    from app.services.media_storage import cleanup_generated_images
    owned = tmp_path / "owned.png"
    unrelated = tmp_path / "unrelated.png"
    outside = tmp_path.parent / "outside.png"
    for path in (owned, unrelated, outside):
        path.write_bytes(b"image")
    cleanup_generated_images(
        ["/media/assets/owned.png", "/media/assets/../outside.png",
         "/media/audio/unrelated.png", "https://example.invalid/unrelated.png"],
        tmp_path,
    )
    assert not owned.exists()
    assert unrelated.exists()
    assert outside.exists()


def test_cleanup_generated_images_does_not_follow_symlinks(tmp_path):
    from app.services.media_storage import cleanup_generated_images
    target = tmp_path / "target.png"
    target.write_bytes(b"keep")
    link = tmp_path / "link.png"
    try:
        link.symlink_to(target)
    except (NotImplementedError, OSError):
        pytest.skip("Symlinks are not available on this platform.")
    cleanup_generated_images(["/media/assets/link.png"], tmp_path)
    assert target.read_bytes() == b"keep"
    assert link.is_symlink()
