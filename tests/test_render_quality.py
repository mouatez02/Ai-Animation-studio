"""Tests for final episode media quality inspection."""
import json

import pytest

from app.models.render_quality import RenderQualityRequest
from app.services import render_quality


def _configure(monkeypatch, tmp_path, probe_stdout, frame_bytes):
    video_dir = tmp_path / "renders"
    video_dir.mkdir(exist_ok=True)
    (video_dir / "episode.mp4").write_bytes(b"video")
    monkeypatch.setattr(render_quality, "get_settings", lambda: type("Settings", (), {"media_dir": tmp_path})())
    monkeypatch.setattr(render_quality.shutil, "which", lambda name: name)

    def fake_run(command, **kwargs):
        if "-show_entries" in command:
            return type("ProbeResult", (), {
                "returncode": 0, "stderr": "", "stdout": probe_stdout
            })()
        if "-af" in command:
            return type("AudioResult", (), {
                "returncode": 0,
                "stderr": b"mean_volume: -18.0 dB\nmax_volume: -0.5 dB\n",
                "stdout": b"",
            })()
        if "-f" in command and "null" in command:
            return type("DecodeResult", (), {
                "returncode": 0, "stderr": b"", "stdout": b""
            })()
        return type("FrameResult", (), {
            "returncode": 0, "stderr": b"", "stdout": frame_bytes
        })()

    monkeypatch.setattr(render_quality.subprocess, "run", fake_run)


def test_inspect_render_reports_streams_and_expected_metadata(monkeypatch, tmp_path):
    subtitle_dir = tmp_path / "captions"
    subtitle_dir.mkdir()
    (subtitle_dir / "episode.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHello", encoding="utf-8")
    probe = json.dumps({
        "format": {"duration": "10.0"},
        "streams": [
            {"codec_type": "video", "width": 1280, "height": 720, "avg_frame_rate": "24/1", "duration": "10.0"},
            {"codec_type": "audio", "duration": "10.0"},
        ],
    })
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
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
    assert report["decode_valid"] is True
    assert report["video_duration_seconds"] == 10.0
    assert report["audio_duration_seconds"] == 10.0
    assert report["audio_video_duration_delta_seconds"] == 0.0
    assert next(item for item in report["checks"] if item["name"] == "audio_video_duration")["passed"] is True
    assert all(item["passed"] for item in report["checks"])


def test_inspect_render_fails_when_audio_missing(monkeypatch, tmp_path):
    probe = json.dumps({"format": {"duration": "3"}, "streams": [
        {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"}
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(video_url="/media/renders/episode.mp4"))
    assert report["passed"] is False
    assert report["has_audio"] is False
    assert any(item["name"] == "black_frames" for item in report["checks"])


def test_missing_video_is_rejected(monkeypatch, tmp_path):
    (tmp_path / "renders").mkdir()
    monkeypatch.setattr(render_quality, "get_settings", lambda: type("Settings", (), {"media_dir": tmp_path})())
    with pytest.raises(ValueError, match="does not exist"):
        render_quality.inspect_render(RenderQualityRequest(video_url="/media/renders/missing.mp4"))


def test_black_frame_ratio_is_reported_as_quality_failure(monkeypatch, tmp_path):
    probe = json.dumps({"format": {"duration": "2"}, "streams": [
        {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"},
        {"codec_type": "audio"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes(64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        max_black_frame_ratio=0,
    ))
    assert report["black_frames"] == 1
    assert report["black_frame_ratio"] == 1
    assert report["passed"] is False

def test_decode_error_is_reported_as_quality_failure(monkeypatch, tmp_path):
    probe = json.dumps({"format": {"duration": "2"}, "streams": [
        {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"},
        {"codec_type": "audio"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    original_run = render_quality.subprocess.run

    def fake_run(command, **kwargs):
        if "-f" in command and "null" in command:
            return type("DecodeResult", (), {"returncode": 1, "stderr": b"corrupt packet"})()
        return original_run(command, **kwargs)

    monkeypatch.setattr(render_quality.subprocess, "run", fake_run)
    report = render_quality.inspect_render(RenderQualityRequest(video_url="/media/renders/episode.mp4"))
    assert report["decode_valid"] is False
    assert report["passed"] is False
    assert any(item["name"] == "full_decode" and not item["passed"] for item in report["checks"])


def test_audio_peak_clipping_and_silence_are_reported(monkeypatch, tmp_path):
    probe = json.dumps({"format": {"duration": "10"}, "streams": [{"codec_type": "video", "width": 1280, "height": 720, "avg_frame_rate": "24/1"}, {"codec_type": "audio"}]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    original_run = render_quality.subprocess.run
    def fake_run(command, **kwargs):
        if "-af" in command:
            return type("AudioResult", (), {"returncode": 0, "stderr": b"mean_volume: -12.5 dB\nmax_volume: 0.2 dB\nsilence_start: 4.0\nsilence_end: 6.5 | silence_duration: 2.5\n"})()
        return original_run(command, **kwargs)
    monkeypatch.setattr(render_quality.subprocess, "run", fake_run)
    report = render_quality.inspect_render(RenderQualityRequest(video_url="/media/renders/episode.mp4"))
    assert report["audio_peak_dbfs"] == 0.2
    assert report["audio_mean_dbfs"] == -12.5
    assert report["silence_segments"][0]["duration_seconds"] == 2.5
    assert report["passed"] is False
    assert next(item for item in report["checks"] if item["name"] == "audio_peak")["passed"] is False


def test_audio_trailing_silence_is_closed_at_end_of_render(monkeypatch):
    audio_output = b"mean_volume: -24.0 dB\nmax_volume: -1.0 dB\nsilence_start: 8.0\n"

    def fake_run(command, **kwargs):
        return type("AudioResult", (), {
            "returncode": 0, "stderr": audio_output, "stdout": b""
        })()

    monkeypatch.setattr(render_quality.subprocess, "run", fake_run)
    _, _, segments, _ = render_quality._inspect_audio_levels("ffmpeg", "episode.mp4", 10.0)
    assert segments == [{
        "start_seconds": 8.0,
        "end_seconds": 10.0,
        "duration_seconds": 2.0,
    }]


def test_audio_video_duration_mismatch_fails_quality_gate(monkeypatch, tmp_path):
    probe = json.dumps({"format": {"duration": "10.0"}, "streams": [
        {"codec_type": "video", "width": 1280, "height": 720, "avg_frame_rate": "24/1", "duration": "10.0"},
        {"codec_type": "audio", "duration": "8.5"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4", duration_tolerance_seconds=1.0
    ))
    assert report["audio_video_duration_delta_seconds"] == 1.5
    check = next(item for item in report["checks"] if item["name"] == "audio_video_duration")
    assert check["passed"] is False
    assert report["passed"] is False


def test_audio_video_duration_check_is_skipped_when_stream_duration_is_unavailable(monkeypatch, tmp_path):
    probe = json.dumps({"format": {"duration": "10.0"}, "streams": [
        {"codec_type": "video", "width": 1280, "height": 720, "avg_frame_rate": "24/1"},
        {"codec_type": "audio"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(video_url="/media/renders/episode.mp4"))
    assert report["audio_video_duration_delta_seconds"] is None
    assert not any(item["name"] == "audio_video_duration" for item in report["checks"])

def test_subtitle_timing_detects_cues_beyond_video_end(monkeypatch, tmp_path):
    subtitle_dir = tmp_path / "captions"
    subtitle_dir.mkdir()
    (subtitle_dir / "episode.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nHello\n\n"
        "2\n00:00:09,500 --> 00:00:11,000\nBye",
        encoding="utf-8",
    )
    probe = json.dumps({"format": {"duration": "10.0"}, "streams": [
        {"codec_type": "video", "width": 1280, "height": 720, "avg_frame_rate": "24/1"},
        {"codec_type": "audio"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        subtitle_url="/media/captions/episode.srt",
        duration_tolerance_seconds=0.2,
    ))
    assert report["subtitle_cue_count"] == 2
    assert report["subtitle_malformed_cues"] == 0
    assert report["subtitle_out_of_bounds_cues"] == 1
    assert report["subtitle_overlapping_cues"] == 0
    assert report["subtitle_out_of_order_cues"] == 0
    assert not next(item for item in report["checks"] if item["name"] == "subtitle_timing")["passed"]


def test_subtitle_timing_rejects_malformed_blocks(monkeypatch, tmp_path):
    subtitle_dir = tmp_path / "captions"
    subtitle_dir.mkdir()
    (subtitle_dir / "episode.srt").write_text("1\nnot-a-timecode\nMissing timestamp", encoding="utf-8")
    probe = json.dumps({"format": {"duration": "5.0"}, "streams": [
        {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"},
        {"codec_type": "audio"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        subtitle_url="/media/captions/episode.srt",
    ))
    assert report["subtitle_malformed_cues"] == 1
    assert report["subtitle_cue_count"] == 0
    assert not next(item for item in report["checks"] if item["name"] == "subtitle_timing")["passed"]


def test_subtitle_timing_reports_overlaps_and_fails_out_of_order_cues(monkeypatch, tmp_path):
    subtitle_dir = tmp_path / "captions"
    subtitle_dir.mkdir()
    (subtitle_dir / "episode.srt").write_text(
        "1\n00:00:01,000 --> 00:00:03,000\nFirst\n\n"
        "2\n00:00:02,500 --> 00:00:04,000\nOverlap\n\n"
        "3\n00:00:00,500 --> 00:00:01,000\nOut of order",
        encoding="utf-8",
    )
    probe = json.dumps({"format": {"duration": "10.0"}, "streams": [
        {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"},
        {"codec_type": "audio"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        subtitle_url="/media/captions/episode.srt",
    ))
    assert report["subtitle_overlapping_cues"] == 2
    assert report["subtitle_out_of_order_cues"] == 1
    check = next(item for item in report["checks"] if item["name"] == "subtitle_timing")
    assert check["passed"] is False
    assert "2 overlapping cue(s)" in check["details"]

def test_expected_frame_rate_passes_when_render_matches_target(monkeypatch, tmp_path):
    probe = json.dumps({"format": {"duration": "2"}, "streams": [
        {"codec_type": "video", "width": 1080, "height": 1920, "avg_frame_rate": "60/1"},
        {"codec_type": "audio", "duration": "2"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        expected_width=1080,
        expected_height=1920,
        expected_fps=60,
    ))
    assert report["fps"] == 60
    assert next(item for item in report["checks"] if item["name"] == "frame_rate")["passed"] is True
    assert report["passed"] is True


def test_expected_frame_rate_fails_when_render_is_below_target(monkeypatch, tmp_path):
    probe = json.dumps({"format": {"duration": "2"}, "streams": [
        {"codec_type": "video", "width": 1080, "height": 1920, "avg_frame_rate": "30/1"},
        {"codec_type": "audio", "duration": "2"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        expected_fps=60,
    ))
    check = next(item for item in report["checks"] if item["name"] == "frame_rate")
    assert check["passed"] is False
    assert "Actual 30.000 fps" in check["details"]
    assert report["passed"] is False

def test_subtitle_timing_fails_when_cues_overlap_without_other_timing_errors(monkeypatch, tmp_path):
    subtitle_dir = tmp_path / "captions"
    subtitle_dir.mkdir()
    (subtitle_dir / "episode.srt").write_text(
        "1\n00:00:01,000 --> 00:00:03,000\nFirst\n\n"
        "2\n00:00:02,500 --> 00:00:04,000\nOverlap",
        encoding="utf-8",
    )
    probe = json.dumps({"format": {"duration": "10.0"}, "streams": [
        {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"},
        {"codec_type": "audio"},
    ]})
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    report = render_quality.inspect_render(RenderQualityRequest(
        video_url="/media/renders/episode.mp4",
        subtitle_url="/media/captions/episode.srt",
    ))

    assert report["subtitle_overlapping_cues"] == 1
    assert report["subtitle_out_of_bounds_cues"] == 0
    assert report["subtitle_out_of_order_cues"] == 0
    check = next(item for item in report["checks"] if item["name"] == "subtitle_timing")
    assert check["passed"] is False


def test_inspect_render_rejects_non_finite_media_duration(monkeypatch, tmp_path):
    probe = json.dumps({
        "format": {"duration": "NaN"},
        "streams": [
            {"codec_type": "video", "width": 640, "height": 360, "avg_frame_rate": "24/1"},
            {"codec_type": "audio", "duration": "2"},
        ],
    })
    _configure(monkeypatch, tmp_path, probe, bytes([255]) * (64 * 36 * 3))
    with pytest.raises(RuntimeError, match="invalid media metadata"):
        render_quality.inspect_render(RenderQualityRequest(video_url="/media/renders/episode.mp4"))


def test_stream_duration_rejects_non_finite_values():
    assert render_quality._stream_duration({"duration": "NaN"}) is None
    assert render_quality._stream_duration({"duration": "inf"}) is None
    assert render_quality._stream_duration({"duration": "2.5"}) == 2.5
