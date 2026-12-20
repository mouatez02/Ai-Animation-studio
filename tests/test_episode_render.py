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
