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
