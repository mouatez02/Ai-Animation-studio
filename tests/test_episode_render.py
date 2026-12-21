from pathlib import Path
import pytest

from app.models.episode_render import EpisodeRenderRequest
from app.services.episode_render import _srt_time, _write_srt


def test_srt_time_formats_milliseconds():
    assert _srt_time(65.125) == "00:01:05,125"


def test_episode_request_rejects_duplicate_shot_ids():
    with pytest.raises(ValueError, match="unique"):
        EpisodeRenderRequest(title="Test", shots=[
            {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 2},
            {"shot_id": "one", "video_url": "/media/renders/b.mp4", "duration_seconds": 2},
        ])


def test_caption_must_fit_inside_shot():
    with pytest.raises(ValueError, match="fit inside"):
        EpisodeRenderRequest(title="Test", shots=[{
            "shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 2,
            "captions": [{"text": "Too late", "start_hint_seconds": 1, "end_hint_seconds": 3}],
        }])


def test_srt_uses_cumulative_shot_offsets(tmp_path: Path):
    request = EpisodeRenderRequest(title="Test", shots=[
        {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 3,
         "captions": [{"text": "Hello", "start_hint_seconds": 1, "end_hint_seconds": 2}]},
        {"shot_id": "two", "video_url": "/media/renders/b.mp4", "duration_seconds": 4,
         "captions": [{"text": "Goodbye", "start_hint_seconds": 0.5, "end_hint_seconds": 1.5}]},
    ])
    target = tmp_path / "episode.srt"
    _write_srt(request, target)
    content = target.read_text(encoding="utf-8")
    assert "00:00:01,000 --> 00:00:02,000" in content
    assert "00:00:03,500 --> 00:00:04,500" in content
    assert "Hello" in content and "Goodbye" in content


def test_episode_request_accepts_crossfade_between_shots():
    request = EpisodeRenderRequest(title="Transition", shots=[
        {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 4,
         "transition_after_seconds": 0.75},
        {"shot_id": "two", "video_url": "/media/renders/b.mp4", "duration_seconds": 5},
    ])
    assert request.shots[0].transition_after_seconds == 0.75


def test_final_shot_cannot_define_transition():
    with pytest.raises(ValueError, match="final shot"):
        EpisodeRenderRequest(title="Transition", shots=[
            {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 4,
             "transition_after_seconds": 0.5},
        ])


def test_transition_must_fit_both_adjacent_shots():
    with pytest.raises(ValueError, match="following shot"):
        EpisodeRenderRequest(title="Transition", shots=[
            {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 4,
             "transition_after_seconds": 1.5},
            {"shot_id": "two", "video_url": "/media/renders/b.mp4", "duration_seconds": 1},
        ])


def test_srt_offsets_account_for_crossfade_overlap(tmp_path: Path):
    from app.services.episode_render import _shot_offsets

    request = EpisodeRenderRequest(title="Transition", shots=[
        {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 4,
         "transition_after_seconds": 0.75,
         "captions": [{"text": "First", "start_hint_seconds": 3, "end_hint_seconds": 3.5}]},
        {"shot_id": "two", "video_url": "/media/renders/b.mp4", "duration_seconds": 5,
         "captions": [{"text": "Second", "start_hint_seconds": 0.25, "end_hint_seconds": 1}]},
    ])
    assert _shot_offsets(request) == [0, 3.25]
    target = tmp_path / "transition.srt"
    _write_srt(request, target)
    content = target.read_text(encoding="utf-8")
    assert "00:00:03,500 --> 00:00:04,250" in content


def test_render_episode_builds_xfade_graph(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    (render_dir / "a.mp4").write_bytes(b"a")
    (render_dir / "b.mp4").write_bytes(b"b")
    monkeypatch.setattr(episode_render, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(episode_render.subprocess, "run", fake_run)
    request = EpisodeRenderRequest(title="Transition", shots=[
        {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 4,
         "transition_after_seconds": 0.75},
        {"shot_id": "two", "video_url": "/media/renders/b.mp4", "duration_seconds": 5},
    ])

    result = episode_render.render_episode(request)

    graph = captured["command"][captured["command"].index("-filter_complex") + 1]
    assert "xfade=transition=fade:duration=0.750:offset=3.250" in graph
    assert result["duration_seconds"] == 8.25


def _render_request_for_failure_test():
    return EpisodeRenderRequest(title="Failure", shots=[
        {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 2},
    ])


def test_render_episode_cleans_partial_output_when_ffmpeg_times_out(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    (render_dir / "a.mp4").write_bytes(b"shot")
    monkeypatch.setattr(episode_render, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    def fake_run(command, **kwargs):
        output = Path(command[-1])
        output.write_bytes(b"partial")
        assert kwargs["timeout"] == 1200
        raise episode_render.subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(episode_render.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="timed out after 1200 seconds"):
        episode_render.render_episode(_render_request_for_failure_test())
    assert list(render_dir.glob("episode-*.mp4")) == []
    assert list(render_dir.glob(".concat-*.txt")) == []


def test_render_episode_cleans_partial_output_when_ffmpeg_fails(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    (render_dir / "a.mp4").write_bytes(b"shot")
    monkeypatch.setattr(episode_render, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(b"partial")
        assert kwargs["timeout"] == 1200
        return SimpleNamespace(returncode=1, stderr="encoding failed")

    monkeypatch.setattr(episode_render.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="encoding failed"):
        episode_render.render_episode(_render_request_for_failure_test())
    assert list(render_dir.glob("episode-*.mp4")) == []
    assert list(render_dir.glob(".concat-*.txt")) == []


def test_episode_request_defaults_to_vertical_short_form_output():
    request = EpisodeRenderRequest(title="Short", shots=[
        {"shot_id": "one", "video_url": "/media/renders/a.mp4", "duration_seconds": 2},
    ])
    assert (request.width, request.height, request.fps) == (1080, 1920, 30)


def test_episode_request_can_enable_burned_in_captions():
    request = EpisodeRenderRequest(
        title="Short",
        shots=[{
            "shot_id": "one",
            "video_url": "/media/renders/a.mp4",
            "duration_seconds": 2,
            "captions": [{"text": "Keep this readable", "start_hint_seconds": 0, "end_hint_seconds": 1.5}],
        }],
        burn_captions=True,
    )

    assert request.burn_captions is True


def test_caption_filter_uses_portrait_safe_margins():
    from app.services.episode_render import _caption_filter

    result = _caption_filter(1080, 1920, ".burn-test.srt")

    assert "filename=.burn-test.srt" in result
    assert "Alignment=2" in result
    assert "MarginV=413" in result
    assert "MarginL=65" in result
    assert "MarginR=65" in result


def test_render_episode_burns_captions_in_non_transition_path(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    (render_dir / "a.mp4").write_bytes(b"shot")
    monkeypatch.setattr(episode_render, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["cwd"] = kwargs["cwd"]
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(episode_render.subprocess, "run", fake_run)
    request = EpisodeRenderRequest(title="Captioned", burn_captions=True, shots=[{
        "shot_id": "one",
        "video_url": "/media/renders/a.mp4",
        "duration_seconds": 2,
        "captions": [{"text": "Readable caption", "start_hint_seconds": 0, "end_hint_seconds": 1.5}],
    }])

    result = episode_render.render_episode(request)

    video_filter = captured["command"][captured["command"].index("-vf") + 1]
    assert "subtitles=filename=.burn-" in video_filter
    assert "MarginV=413" in video_filter
    assert captured["cwd"] == str(render_dir)
    assert result["captions_burned_in"] is True
    assert list(render_dir.glob(".burn-*.srt")) == []
    assert len(list((tmp_path / "captions").glob("episode-*.srt"))) == 1


def test_render_episode_burns_captions_after_crossfades(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    (render_dir / "a.mp4").write_bytes(b"a")
    (render_dir / "b.mp4").write_bytes(b"b")
    monkeypatch.setattr(episode_render, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(episode_render.subprocess, "run", fake_run)
    request = EpisodeRenderRequest(title="Transition caption", burn_captions=True, shots=[
        {
            "shot_id": "one",
            "video_url": "/media/renders/a.mp4",
            "duration_seconds": 3,
            "transition_after_seconds": 0.5,
            "captions": [{"text": "First", "start_hint_seconds": 0, "end_hint_seconds": 2}],
        },
        {
            "shot_id": "two",
            "video_url": "/media/renders/b.mp4",
            "duration_seconds": 3,
            "captions": [{"text": "Second", "start_hint_seconds": 0, "end_hint_seconds": 2}],
        },
    ])

    episode_render.render_episode(request)

    graph = captured["command"][captured["command"].index("-filter_complex") + 1]
    assert "subtitles=filename=.burn-" in graph
    assert "[captioned]" in graph


def test_burn_in_requires_at_least_one_caption_cue():
    with pytest.raises(ValueError, match="at least one caption cue"):
        EpisodeRenderRequest(
            title="Empty captions",
            burn_captions=True,
            shots=[{
                "shot_id": "one",
                "video_url": "/media/renders/a.mp4",
                "duration_seconds": 2,
            }],
        )

@pytest.mark.parametrize("transition", [False, True])
def test_render_episode_applies_requested_60fps_portrait_profile(
    tmp_path, monkeypatch, transition
):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    (render_dir / "a.mp4").write_bytes(b"a")
    shots = [{
        "shot_id": "one",
        "video_url": "/media/renders/a.mp4",
        "duration_seconds": 4,
        **({"transition_after_seconds": 0.5} if transition else {}),
    }]
    if transition:
        (render_dir / "b.mp4").write_bytes(b"b")
        shots.append({
            "shot_id": "two",
            "video_url": "/media/renders/b.mp4",
            "duration_seconds": 4,
        })
    monkeypatch.setattr(
        episode_render, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(episode_render.subprocess, "run", fake_run)
    request = EpisodeRenderRequest(
        title="Portrait 60 FPS",
        width=1080,
        height=1920,
        fps=60,
        shots=shots,
    )

    result = episode_render.render_episode(request)
    command = captured["command"]
    if transition:
        graph = command[command.index("-filter_complex") + 1]
        assert graph.count("fps=60") == 2
        assert graph.count("scale=1080:1920") == 2
    else:
        video_filter = command[command.index("-vf") + 1]
        assert "fps=60" in video_filter
        assert "scale=1080:1920" in video_filter
    assert result["fps"] == 60
    assert result["resolution"] == "1080x1920"

@pytest.mark.parametrize("transition", [False, True])
def test_render_episode_ffmpeg_output_is_probeable_portrait_60fps(
    tmp_path, monkeypatch, transition
):
    import json
    import shutil
    import subprocess
    from types import SimpleNamespace
    from app.services import episode_render

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg and FFprobe binaries are required for this integration test.")

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    source_paths = [render_dir / "a.mp4"]
    source_specs = [("red", 1.0)]
    if transition:
        source_paths.append(render_dir / "b.mp4")
        source_specs.append(("blue", 1.0))

    for path, (color, duration) in zip(source_paths, source_specs):
        subprocess.run([
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c={color}:s=1080x1920:r=60:d={duration}",
            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(path),
        ], check=True, capture_output=True, text=True)

    monkeypatch.setattr(
        episode_render, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: ffmpeg)
    request_shots = [{
        "shot_id": "one",
        "video_url": "/media/renders/a.mp4",
        "duration_seconds": 1,
        **({"transition_after_seconds": 0.25} if transition else {}),
    }]
    if transition:
        request_shots.append({
            "shot_id": "two",
            "video_url": "/media/renders/b.mp4",
            "duration_seconds": 1,
        })

    result = episode_render.render_episode(EpisodeRenderRequest(
        title="FFmpeg integration",
        width=1080,
        height=1920,
        fps=60,
        shots=request_shots,
    ))
    output_path = render_dir / result["video_url"].rsplit("/", 1)[-1]
    probe = subprocess.run([
        ffprobe, "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(output_path),
    ], check=True, capture_output=True, text=True)
    metadata = json.loads(probe.stdout)
    video = next(s for s in metadata["streams"] if s["codec_type"] == "video")
    numerator, denominator = map(int, video["avg_frame_rate"].split("/"))
    measured_fps = numerator / denominator

    assert (video["width"], video["height"]) == (1080, 1920)
    assert measured_fps == pytest.approx(60, abs=0.1)
    assert result["fps"] == 60
    assert result["resolution"] == "1080x1920"

@pytest.mark.parametrize("transition", [False, True])
def test_render_episode_preserves_audio_track_in_probeable_portrait_output(
    tmp_path, monkeypatch, transition
):
    """Exercise the existing soundtrack mapping through real FFmpeg assembly."""
    import json
    import shutil
    import subprocess
    from types import SimpleNamespace
    from app.services import episode_render

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg and FFprobe binaries are required for this integration test.")

    render_dir = tmp_path / "renders"
    audio_dir = tmp_path / "audio"
    render_dir.mkdir()
    audio_dir.mkdir()
    source_specs = [("red", "a.mp4")]
    if transition:
        source_specs.append(("blue", "b.mp4"))
    for color, filename in source_specs:
        subprocess.run([
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c={color}:s=1080x1920:r=60:d=1",
            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(render_dir / filename),
        ], check=True, capture_output=True, text=True)

    soundtrack = audio_dir / "integration-tone.mp3"
    subprocess.run([
        ffmpeg, "-y", "-v", "error",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=3",
        "-c:a", "libmp3lame", "-b:a", "128k", str(soundtrack),
    ], check=True, capture_output=True, text=True)

    monkeypatch.setattr(
        episode_render, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: ffmpeg)
    shots = [{
        "shot_id": "one",
        "video_url": "/media/renders/a.mp4",
        "duration_seconds": 1,
        **({"transition_after_seconds": 0.25} if transition else {}),
    }]
    if transition:
        shots.append({
            "shot_id": "two",
            "video_url": "/media/renders/b.mp4",
            "duration_seconds": 1,
        })

    result = episode_render.render_episode(EpisodeRenderRequest(
        title="Portrait audio integration",
        width=1080,
        height=1920,
        fps=60,
        audio_url="/media/audio/integration-tone.mp3",
        shots=shots,
    ))
    output_path = render_dir / result["video_url"].rsplit("/", 1)[-1]
    probe = subprocess.run([
        ffprobe, "-v", "error", "-show_streams", "-of", "json",
        str(output_path),
    ], check=True, capture_output=True, text=True)
    streams = json.loads(probe.stdout)["streams"]
    video = next(stream for stream in streams if stream["codec_type"] == "video")
    audio = next(stream for stream in streams if stream["codec_type"] == "audio")

    assert (video["width"], video["height"]) == (1080, 1920)
    assert float(video["avg_frame_rate"].split("/")[0]) / float(
        video["avg_frame_rate"].split("/")[1]
    ) == pytest.approx(60, abs=0.1)
    assert audio["codec_name"] == "aac"
    assert result["audio_included"] is True
