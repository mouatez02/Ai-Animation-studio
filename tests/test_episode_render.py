import asyncio
from pathlib import Path
import pytest

from app.models.episode_render import EpisodeRenderRequest
from app.services.episode_render import _srt_time, _write_srt


def _mock_async_ffmpeg(monkeypatch, handler):
    from app.services import episode_render

    class FakeProcess:
        def __init__(self, command, kwargs):
            self.command = command
            self.kwargs = kwargs
            self.returncode = None

        async def communicate(self):
            result = handler(self.command, **self.kwargs)
            self.returncode = result.returncode
            stderr = result.stderr
            return b"", stderr.encode("utf-8") if isinstance(stderr, str) else stderr

        def kill(self):
            self.returncode = -9

    async def create_process(*command, **kwargs):
        return FakeProcess(command, kwargs)

    monkeypatch.setattr(
        episode_render.asyncio, "create_subprocess_exec", create_process
    )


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

    _mock_async_ffmpeg(monkeypatch, fake_run)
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
        raise asyncio.TimeoutError()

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


def test_render_episode_cleans_video_and_partial_subtitle_when_srt_write_fails(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    (render_dir / "a.mp4").write_bytes(b"shot")
    monkeypatch.setattr(episode_render, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(b"completed-video")
        return SimpleNamespace(returncode=0, stderr="")

    def fail_srt_write(request, path):
        path.write_text("partial subtitle", encoding="utf-8")
        raise OSError("subtitle storage failed")

    monkeypatch.setattr(episode_render.subprocess, "run", fake_run)
    monkeypatch.setattr(episode_render, "_write_srt", fail_srt_write)

    with pytest.raises(OSError, match="subtitle storage failed"):
        episode_render.render_episode(_render_request_for_failure_test())

    assert list(render_dir.glob("episode-*.mp4")) == []
    assert list((tmp_path / "captions").glob("episode-*.srt")) == []


def test_generated_text_write_removes_partial_file_when_write_fails(tmp_path, monkeypatch):
    from app.services import episode_render

    target = tmp_path / ".concat-owned.txt"
    original_write_text = Path.write_text

    def partial_then_fail(path, content, *args, **kwargs):
        if path == target:
            original_write_text(path, "partial", *args, **kwargs)
            raise OSError("disk full during write")
        return original_write_text(path, content, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", partial_then_fail)

    with pytest.raises(OSError, match="disk full during write"):
        episode_render._write_text_file(target, "complete content")

    assert not target.exists()


def test_render_episode_cleans_burn_in_srt_when_concat_write_fails(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    (render_dir / "a.mp4").write_bytes(b"shot")
    monkeypatch.setattr(episode_render, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    original_write_text = Path.write_text

    def partial_concat_then_fail(path, content, *args, **kwargs):
        if path.name.startswith(".concat-"):
            original_write_text(path, "partial manifest", *args, **kwargs)
            raise OSError("concat manifest storage failed")
        return original_write_text(path, content, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", partial_concat_then_fail)
    request = EpisodeRenderRequest(
        title="Captioned",
        burn_captions=True,
        shots=[{
            "shot_id": "one",
            "video_url": "/media/renders/a.mp4",
            "duration_seconds": 2,
            "captions": [{
                "text": "Hello",
                "start_hint_seconds": 0,
                "end_hint_seconds": 1,
            }],
        }],
    )

    with pytest.raises(OSError, match="concat manifest storage failed"):
        episode_render.render_episode(request)

    assert list(render_dir.glob(".burn-*.srt")) == []
    assert list(render_dir.glob(".concat-*.txt")) == []
    assert (render_dir / "a.mp4").read_bytes() == b"shot"


def test_render_episode_cleans_partial_output_when_ffmpeg_cannot_launch(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    source = render_dir / "a.mp4"
    source.write_bytes(b"source-shot")
    monkeypatch.setattr(episode_render, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    def fail_to_launch(command, **kwargs):
        Path(command[-1]).write_bytes(b"partial-output")
        raise OSError("FFmpeg executable could not be started")

    monkeypatch.setattr(episode_render.subprocess, "run", fail_to_launch)

    with pytest.raises(OSError, match="could not be started"):
        episode_render.render_episode(_render_request_for_failure_test())

    assert list(render_dir.glob("episode-*.mp4")) == []
    assert list(render_dir.glob(".concat-*.txt")) == []
    assert source.read_bytes() == b"source-shot"


def test_render_episode_async_keeps_event_loop_responsive_and_reaps_on_cancel(
    tmp_path, monkeypatch
):
    import asyncio
    from types import SimpleNamespace
    from app.services import episode_render

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    source = render_dir / "a.mp4"
    source.write_bytes(b"source-shot")
    monkeypatch.setattr(
        episode_render, "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(episode_render.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    class FakeProcess:
        def __init__(self, output_path):
            self.returncode = None
            self.killed = False
            self.started = asyncio.Event()
            self.finished = asyncio.Event()
            self.output_path = Path(output_path)
            self.output_path.write_bytes(b"partial-final-video")

        async def communicate(self):
            self.started.set()
            await self.finished.wait()
            return b"", b""

        def kill(self):
            self.killed = True
            self.returncode = -9
            self.finished.set()

    processes = []

    async def fake_create_subprocess_exec(*command, **kwargs):
        process = FakeProcess(command[-1])
        processes.append(process)
        return process

    monkeypatch.setattr(
        episode_render.asyncio,
        "create_subprocess_exec",
        fake_create_subprocess_exec,
    )

    async def scenario():
        task = asyncio.create_task(
            episode_render.render_episode_async(_render_request_for_failure_test())
        )
        await asyncio.wait_for(processes_started(), timeout=1)
        # A separate coroutine must run while FFmpeg is awaiting its output.
        heartbeat = asyncio.Event()
        asyncio.get_running_loop().call_soon(heartbeat.set)
        await asyncio.wait_for(heartbeat.wait(), timeout=0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    async def processes_started():
        while not processes:
            await asyncio.sleep(0)
        await processes[0].started.wait()

    asyncio.run(scenario())

    assert len(processes) == 1
    assert processes[0].killed is True
    assert processes[0].returncode == -9
    assert source.read_bytes() == b"source-shot"
    assert list(render_dir.glob("episode-*.mp4")) == []
    assert list(render_dir.glob(".concat-*.txt")) == []
