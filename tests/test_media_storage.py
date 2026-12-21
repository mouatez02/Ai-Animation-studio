from pathlib import Path

import pytest

from app.services.media_storage import persist_audio_asset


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
