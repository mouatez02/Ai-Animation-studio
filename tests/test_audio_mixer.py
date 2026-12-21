from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.models.speech import AudioMixRequest, AudioMixResponse, VideoAudioMuxRequest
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


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("start_seconds", float("nan")),
        ("start_seconds", float("inf")),
        ("end_seconds", float("nan")),
        ("end_seconds", float("inf")),
        ("volume", float("nan")),
        ("volume", float("inf")),
        ("fade_in_seconds", float("nan")),
        ("fade_in_seconds", float("inf")),
        ("fade_out_seconds", float("nan")),
        ("fade_out_seconds", float("inf")),
    ],
)
def test_audio_track_rejects_non_finite_numeric_values(field, value):
    with pytest.raises(ValidationError):
        _request(**{field: value})


@pytest.mark.parametrize("duration", [float("nan"), float("inf"), float("-inf")])
def test_audio_mix_rejects_non_finite_episode_duration(duration):
    with pytest.raises(ValidationError):
        AudioMixRequest(
            duration_seconds=duration,
            tracks=[{"audio_url": "/media/audio/dialogue.mp3"}],
        )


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
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )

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
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )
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
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )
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


def test_mixer_reports_measured_encoded_duration_without_changing_requested_duration(
    tmp_path, monkeypatch
):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    (audio_dir / "dialogue.mp3").write_bytes(b"audio")
    monkeypatch.setattr(audio_mixer, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else "/usr/bin/ffprobe",
    )

    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[0] == "/usr/bin/ffmpeg":
            return SimpleNamespace(returncode=0, stderr="", stdout="")
        return SimpleNamespace(returncode=0, stderr="", stdout="12.034\n")

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)

    result = audio_mixer.mix_episode_audio(_request())

    assert result["duration_seconds"] == 12
    assert result["measured_duration_seconds"] == 12.034
    assert calls[1][1:7] == [
        "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
    ]


@pytest.mark.parametrize("probe_result", [
    SimpleNamespace(returncode=1, stderr="probe failed", stdout=""),
    SimpleNamespace(returncode=0, stderr="", stdout="N/A"),
    SimpleNamespace(returncode=0, stderr="", stdout="inf"),
    SimpleNamespace(returncode=0, stderr="", stdout="-1"),
])
def test_duration_probe_omits_unavailable_or_invalid_measurements(monkeypatch, tmp_path, probe_result):
    monkeypatch.setattr(audio_mixer.shutil, "which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr(audio_mixer.subprocess, "run", lambda *args, **kwargs: probe_result)

    assert audio_mixer._probe_audio_duration(tmp_path / "mix.mp3") is None


def test_duration_probe_is_optional_when_ffprobe_is_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(audio_mixer.shutil, "which", lambda _: None)

    assert audio_mixer._probe_audio_duration(tmp_path / "mix.mp3") is None



def test_audio_mix_response_keeps_legacy_payload_compatible():
    response = AudioMixResponse(
        audio_url="/media/audio/episode.mp3",
        duration_seconds=12,
        track_count=3,
    )

    assert response.measured_duration_seconds is None


def test_audio_mix_response_accepts_valid_measured_duration():
    response = AudioMixResponse(
        audio_url="/media/audio/episode.mp3",
        duration_seconds=12,
        measured_duration_seconds=12.034,
        track_count=3,
    )

    assert response.measured_duration_seconds == 12.034


@pytest.mark.parametrize("measured_duration", [0, -0.1, float("inf"), float("-inf"), float("nan")])
def test_audio_mix_response_rejects_invalid_measured_duration(measured_duration):
    with pytest.raises(ValidationError, match="measured_duration_seconds"):
        AudioMixResponse(
            audio_url="/media/audio/episode.mp3",
            duration_seconds=12,
            measured_duration_seconds=measured_duration,
            track_count=3,
        )



def test_video_audio_mux_preserves_video_and_maps_audio_to_aac(tmp_path, monkeypatch):
    renders_dir = tmp_path / "renders"
    audio_dir = tmp_path / "audio"
    renders_dir.mkdir()
    audio_dir.mkdir()
    (renders_dir / "silent.mp4").write_bytes(b"video")
    (audio_dir / "episode.mp3").write_bytes(b"audio")
    monkeypatch.setattr(
        audio_mixer, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)

    response = audio_mixer.mux_video_with_audio(
        "/media/renders/silent.mp4",
        "/media/audio/episode.mp3",
        "Final episode",
    )

    command = captured["command"]
    assert command[command.index("-i") + 1] == str(renders_dir / "silent.mp4")
    second_input = command.index("-i", command.index("-i") + 1)
    assert command[second_input + 1] == str(audio_dir / "episode.mp3")
    assert command[command.index("-map") + 1] == "0:v:0"
    second_map = command.index("-map", command.index("-map") + 1)
    assert command[second_map + 1] == "1:a:0"
    assert command[command.index("-c:v") + 1] == "copy"
    assert command[command.index("-c:a") + 1] == "aac"
    assert command[command.index("-b:a") + 1] == "192k"
    assert "-shortest" in command
    assert "-movflags" in command
    assert "+faststart" in command
    assert command[-1].startswith(str(renders_dir))
    assert command[-1].endswith(".mp4")
    assert captured["kwargs"]["check"] is False
    assert response["format"] == "mp4"
    assert response["audio_included"] is True
    assert response["video_url"].startswith("/media/renders/")


def test_video_audio_mux_raises_when_ffmpeg_fails(tmp_path, monkeypatch):
    renders_dir = tmp_path / "renders"
    audio_dir = tmp_path / "audio"
    renders_dir.mkdir()
    audio_dir.mkdir()
    (renders_dir / "silent.mp4").write_bytes(b"video")
    (audio_dir / "episode.mp3").write_bytes(b"audio")
    monkeypatch.setattr(
        audio_mixer, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )
    monkeypatch.setattr(
        audio_mixer.subprocess, "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1, stderr="mux failed"
        ),
    )

    with pytest.raises(RuntimeError, match="FFmpeg audio/video mux failed"):
        audio_mixer.mux_video_with_audio(
            "/media/renders/silent.mp4",
            "/media/audio/episode.mp3",
            "Failed episode",
        )


def test_audio_mix_cleans_partial_output_when_ffmpeg_times_out(tmp_path, monkeypatch):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    (audio_dir / "dialogue.mp3").write_bytes(b"audio")
    monkeypatch.setattr(audio_mixer, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(audio_mixer.shutil, "which", lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None)

    def fake_run(command, **kwargs):
        from pathlib import Path
        assert kwargs["timeout"] == 600
        Path(command[-1]).write_bytes(b"partial")
        raise audio_mixer.subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="audio mix timed out"):
        audio_mixer.mix_episode_audio(_request())
    assert list(audio_dir.glob("mix-*.mp3")) == []


def test_audio_mix_removes_partial_output_when_ffmpeg_fails(tmp_path, monkeypatch):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    (audio_dir / "dialogue.mp3").write_bytes(b"audio")
    monkeypatch.setattr(audio_mixer, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )

    def fake_run(command, **kwargs):
        from pathlib import Path

        Path(command[-1]).write_bytes(b"partial")
        return SimpleNamespace(returncode=1, stderr="encode failed")

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="FFmpeg audio mix failed"):
        audio_mixer.mix_episode_audio(_request())

    assert list(audio_dir.glob("mix-*.mp3")) == []


def test_video_audio_mux_requires_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(
        audio_mixer, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(audio_mixer.shutil, "which", lambda _: None)

    with pytest.raises(RuntimeError, match="FFmpeg was not found"):
        audio_mixer.mux_video_with_audio(
            "/media/renders/silent.mp4",
            "/media/audio/episode.mp3",
            "Unavailable episode",
        )



def test_video_audio_mux_cleans_partial_output_when_ffmpeg_times_out(tmp_path, monkeypatch):
    renders_dir = tmp_path / "renders"
    audio_dir = tmp_path / "audio"
    renders_dir.mkdir()
    audio_dir.mkdir()
    (renders_dir / "silent.mp4").write_bytes(b"video")
    (audio_dir / "episode.mp3").write_bytes(b"audio")
    monkeypatch.setattr(audio_mixer, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(audio_mixer.shutil, "which", lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None)

    def fake_run(command, **kwargs):
        from pathlib import Path
        assert kwargs["timeout"] == 900
        Path(command[-1]).write_bytes(b"partial")
        raise audio_mixer.subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="audio/video mux timed out"):
        audio_mixer.mux_video_with_audio("/media/renders/silent.mp4", "/media/audio/episode.mp3", "Timed out episode")
    assert list(renders_dir.glob("Timed-out-episode-*.mp4")) == []


def test_video_audio_mux_removes_partial_output_when_ffmpeg_fails(tmp_path, monkeypatch):
    renders_dir = tmp_path / "renders"
    audio_dir = tmp_path / "audio"
    renders_dir.mkdir()
    audio_dir.mkdir()
    (renders_dir / "silent.mp4").write_bytes(b"video")
    (audio_dir / "episode.mp3").write_bytes(b"audio")
    monkeypatch.setattr(
        audio_mixer, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )

    def fake_run(command, **kwargs):
        from pathlib import Path

        Path(command[-1]).write_bytes(b"partial")
        return SimpleNamespace(returncode=1, stderr="mux failed")

    monkeypatch.setattr(audio_mixer.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="FFmpeg audio/video mux failed"):
        audio_mixer.mux_video_with_audio(
            "/media/renders/silent.mp4",
            "/media/audio/episode.mp3",
            "Failed episode",
        )

    assert list(renders_dir.glob("Failed-episode-*.mp4")) == []


@pytest.mark.parametrize(
    ("video_url", "audio_url"),
    [
        ("/media/renders/../secret.mp4", "/media/audio/episode.mp3"),
        ("/media/renders/episode.mp4", "/media/audio/../secret.mp3"),
        ("/media/audio/episode.mp3", "/media/audio/episode.mp3"),
        ("/media/renders/episode.mov", "/media/audio/episode.mp3"),
        ("/media/renders/episode.mp4", "/media/audio/episode.wav"),
    ],
)
def test_video_audio_mux_request_rejects_invalid_media_paths(video_url, audio_url):
    with pytest.raises(ValidationError):
        VideoAudioMuxRequest(video_url=video_url, audio_url=audio_url)


def test_video_audio_mux_request_accepts_expected_media_paths():
    request = VideoAudioMuxRequest(
        video_url="/media/renders/episode-final.mp4",
        audio_url="/media/audio/episode-mix.mp3",
        title="Final episode",
    )

    assert request.video_url == "/media/renders/episode-final.mp4"
    assert request.audio_url == "/media/audio/episode-mix.mp3"


@pytest.mark.parametrize(
    ("video_url", "audio_url", "expected_error"),
    [
        ("/media/renders/missing.mp4", "/media/audio/episode.mp3", "rendered video"),
        ("/media/renders/silent.mp4", "/media/audio/missing.mp3", "soundtrack"),
    ],
)
def test_video_audio_mux_rejects_missing_media_inputs(
    tmp_path, monkeypatch, video_url, audio_url, expected_error
):
    renders_dir = tmp_path / "renders"
    audio_dir = tmp_path / "audio"
    renders_dir.mkdir()
    audio_dir.mkdir()
    if video_url.endswith("silent.mp4"):
        (renders_dir / "silent.mp4").write_bytes(b"video")
    monkeypatch.setattr(
        audio_mixer, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(
        audio_mixer.shutil, "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )

    with pytest.raises(ValueError, match=expected_error):
        audio_mixer.mux_video_with_audio(video_url, audio_url, "Missing input")
