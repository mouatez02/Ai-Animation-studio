"""Tests for final episode media quality inspection."""
import json

import pytest

from app.models.render_quality import RenderQualityRequest
from app.services import render_quality


def test_inspect_render_reports_streams_and_expected_metadata(monkeypatch, tmp_path):
    video_dir = tmp_path / "renders"
    subtitle_dir = tmp_path / "captions"
    video_dir.mkdir()
    subtitle_dir.mkdir()
    (video_dir / "episode.mp4").write_bytes(b"video")
    (subtitle_dir / "episode.srt").write_text("1\\n00:00:00,000 --> 00:00:01,000\\nHello", encoding="utf-8")
    monkeypatch.setattr(render_quality, "get_settings", lambda: type("Settings", (), {"media_dir": tmp_path})())
    monkeypatch.setattr(render_quality.shutil, "which", lambda name: name)

    class Result:
        returncode = 0
        stderr = ""
        stdout = json.dumps({
            "format": {"duration": "10.0"},
            "streams": [
                {"codec_type": "video", "width": 1280, "height": 720, "avg_frame_rate": "24/1"},
                {"codec_type": "audio"},
            ],
        })

    def fake_run(command, **kwargs):
        if "-show_entries" in command:
            return Result()
        return type("FrameResult", (), {"returncode": 0, "stderr": b"", "stdout": bytes([255]) * (64 * 36 * 3)})()

    monkeypatch.setattr(render_quality.subprocess, "run", fake_run)
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        subtitle_url="/media/captions/episode.srt",
        expected_duration_seconds=10,
        expected_width=1280,
        expected_height=720,
    ))
    assert report["passed"] is True
    assert report["has_audio"] is True
    assert report["fps"] == 24
    assert report["sampled_frames"] == 1
    assert report["black_frames"] == 0
    assert all(item["passed"] for item in report["checks"])


def test_inspect_render_fails_when_audio_missing(monkeypatch, tmp_path):
    video_dir = tmp_path / "renders"
    video_dir.mkdir()
    (video_dir / "episode.mp4").write_bytes(b"video")
    monkeypatch.setattr(render_quality, "get_settings", lambda: type("Settings", (), {"media_dir": tmp_path})())
    monkeypatch.setattr(render_quality.shutil, "which", lambda _: "ffprobe")

    class Result:
        returncode = 0
        stderr = ""
        stdout = json.dumps({"format": {"duration": "3"}, "streams": [
            {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"}
        ]})

    monkeypatch.setattr(render_quality.subprocess, "run", lambda *args, **kwargs: Result())
    report = render_quality.inspect_render(RenderQualityRequest(video_url="/media/renders/episode.mp4"))
    assert report["passed"] is False
    assert report["has_audio"] is False
    assert any(item["name"] == "black_frames" for item in report["checks"])


def test_missing_video_is_rejected(monkeypatch, tmp_path):
    (tmp_path / "renders").mkdir()
    monkeypatch.setattr(render_quality, "get_settings", lambda: type("Settings", (), {"media_dir": tmp_path})())
    monkeypatch.setattr(render_quality.shutil, "which", lambda _: "ffprobe")
    with pytest.raises(ValueError, match="does not exist"):
        render_quality.inspect_render(RenderQualityRequest(video_url="/media/renders/missing.mp4"))

    
def test_black_frame_ratio_is_reported_as_quality_failure(monkeypatch, tmp_path):
    video_dir = tmp_path / "renders"
    video_dir.mkdir()
    (video_dir / "episode.mp4").write_bytes(b"video")
    monkeypatch.setattr(render_quality, "get_settings", lambda: type("Settings", (), {"media_dir": tmp_path})())
    monkeypatch.setattr(render_quality.shutil, "which", lambda name: name)

    class ProbeResult:
        returncode = 0
        stderr = ""
        stdout = json.dumps({"format": {"duration": "2"}, "streams": [
            {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"},
            {"codec_type": "audio"},
        ]})

    def fake_run(command, **kwargs):
        if "-show_entries" in command:
            return ProbeResult()
        return type("FrameResult", (), {"returncode": 0, "stderr": b"", "stdout": bytes(64 * 36 * 3)})()

    monkeypatch.setattr(render_quality.subprocess, "run", fake_run)
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        max_black_frame_ratio=0,
    ))
    assert report["black_frames"] == 1
    assert report["black_frame_ratio"] == 1
    assert report["passed"] is False
