from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.models.speech import AudioMixRequest
from app.services import audio_mixer


def _request(**track_overrides):
    track = {
        "audio_url": "/media/audio/dialogue.mp3",
        "start_seconds": 2,
        "end_seconds": 8,
        "volume": 0.9,
        "track_type": "dialogue",
    }
    track.update(track_overrides)
    return AudioMixRequest(
        title="Fade test",
        duration_seconds=12,
        tracks=[track],
        normalize=False,
    )


def test_audio_track_accepts_fades_and_absolute_end_time():
    request = _request(fade_in_seconds=0.5, fade_out_seconds=1.25)

    assert request.tracks[0].end_seconds == 8
    assert request.tracks[0].fade_in_seconds == 0.5
    assert request.tracks[0].fade_out_seconds == 1.25


def test_audio_track_rejects_end_before_start():
    with pytest.raises(ValidationError, match="end_seconds"):
        _request(end_seconds=1)


def test_audio_track_rejects_fades_longer_than_track_interval():
    with pytest.raises(ValidationError, match="fade durations"):
        _request(fade_in_seconds=3, fade_out_seconds=4)


def test_audio_mix_rejects_track_ending_after_episode():
    with pytest.raises(ValidationError, match="cannot exceed episode duration"):
        AudioMixRequest(
            duration_seconds=10,
            tracks=[{"audio_url": "/media/audio/dialogue.mp3", "start_seconds": 2, "end_seconds": 11}],
        )


def test_mixer_builds_fade_filters_and_trims_track_timeline(tmp_path, monkeypatch):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    (audio_dir / "dialogue.mp3").write_bytes(b"audio")
    monkeypatch.setattr(audio_mixer, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(audio_mixer.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)

    result = audio_mixer.mix_episode_audio(
        _request(fade_in_seconds=0.5, fade_out_seconds=1.25)
    )

    filter_graph = captured["command"][captured["command"].index("-filter_complex") + 1]
    assert "atrim=0:6.000" in filter_graph
    assert "afade=t=in:st=0:d=0.500" in filter_graph
    assert "afade=t=out:st=4.750:d=1.250" in filter_graph
    assert "adelay=2000|2000" in filter_graph
    assert result["duration_seconds"] == 12
    assert result["track_count"] == 1


def test_audio_mix_can_duck_music_under_dialogue(tmp_path, monkeypatch):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    (audio_dir / "dialogue.mp3").write_bytes(b"voice")
    (audio_dir / "music.mp3").write_bytes(b"music")
    monkeypatch.setattr(audio_mixer, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(audio_mixer.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)
    request = AudioMixRequest(
        duration_seconds=10,
        normalize=False,
        duck_music_under_speech=True,
        tracks=[
            {"audio_url": "/media/audio/dialogue.mp3", "track_type": "dialogue"},
            {"audio_url": "/media/audio/music.mp3", "track_type": "music", "volume": 0.8},
        ],
    )

    audio_mixer.mix_episode_audio(request)

    graph = captured["command"][captured["command"].index("-filter_complex") + 1]
    assert "sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350" in graph
    assert "asplit=2[voicekey][voiceout]" in graph
    assert "[duckedmusic]" in graph
    assert "[voiceout]" in graph


def test_audio_mix_keeps_music_at_authored_volume_when_ducking_disabled():
    request = AudioMixRequest(
        duration_seconds=10,
        tracks=[
            {"audio_url": "/media/audio/dialogue.mp3", "track_type": "dialogue"},
            {"audio_url": "/media/audio/music.mp3", "track_type": "music"},
        ],
    )
    assert request.duck_music_under_speech is False


def test_mixer_applies_individual_sound_effect_gain_and_fades(tmp_path, monkeypatch):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    (audio_dir / "dialogue.mp3").write_bytes(b"voice")
    (audio_dir / "impact.mp3").write_bytes(b"sfx")
    monkeypatch.setattr(audio_mixer, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(audio_mixer.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)
    request = AudioMixRequest(
        duration_seconds=10,
        normalize=False,
        tracks=[
            {"audio_url": "/media/audio/dialogue.mp3", "track_type": "dialogue"},
            {
                "audio_url": "/media/audio/impact.mp3",
                "track_type": "sfx",
                "volume": 1.35,
                "fade_in_seconds": 0.2,
                "fade_out_seconds": 0.4,
            },
        ],
    )

    audio_mixer.mix_episode_audio(request)

    graph = captured["command"][captured["command"].index("-filter_complex") + 1]
    assert "volume=1.35" in graph
    assert "afade=t=in:st=0:d=0.200" in graph
    assert "afade=t=out:st=9.600:d=0.400" in graph
