undefined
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
    assert report["subtitle_overlapping_cues"] == 1
    assert report["subtitle_out_of_order_cues"] == 1
    check = next(item for item in report["checks"] if item["name"] == "subtitle_timing")
    assert check["passed"] is False
    assert "1 overlapping cue(s)" in check["details"]
