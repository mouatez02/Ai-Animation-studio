from app.services import post_synthesis_speech_qc as qc


def test_post_synthesis_qc_uses_actual_durations_and_reports_overlap_gaps(monkeypatch):
    durations = {"/media/audio/a.mp3": 3.0, "/media/audio/b.mp3": 2.0}
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: durations[url])
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/a.mp3", "track_type": "dialogue",
         "character_id": "lina", "start_seconds": 1.0, "shot_id": "s1",
         "shot_end_seconds": 4.0},
        {"audio_url": "/media/audio/b.mp3", "track_type": "dialogue",
         "character_id": "lina", "start_seconds": 3.5, "shot_id": "s2",
         "shot_end_seconds": 8.0},
    ], episode_duration=12.0)
    assert report["speech_tracks"][0]["duration_seconds"] == 3.0
    assert any(item["code"] == "same_speaker_overlap" for item in report["issues"])
    assert any(item["code"] == "long_speech_gap" for item in report["issues"])
    assert report["long_gaps"][-1]["duration_seconds"] == 6.5


def test_post_synthesis_qc_warns_when_clip_crosses_shot_boundary(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 2.0)
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/a.mp3", "track_type": "narration",
         "start_seconds": 3.0, "shot_id": "s1", "shot_end_seconds": 4.0},
    ], episode_duration=5.0)
    assert any(item["code"] == "speech_crosses_shot_boundary" for item in report["issues"])


def test_post_synthesis_qc_separates_explicitly_intentional_same_speaker_overlap(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 3.0)
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/a.mp3", "track_type": "dialogue",
         "character_id": "lina", "start_seconds": 1.0, "shot_id": "s1",
         "shot_end_seconds": 8.0},
        {"audio_url": "/media/audio/b.mp3", "track_type": "dialogue",
         "character_id": "lina", "start_seconds": 3.0, "shot_id": "s2",
         "shot_end_seconds": 8.0, "allow_same_speaker_overlap": True},
    ], episode_duration=10.0)
    assert report["intentional_overlap_count"] == 1
    assert report["intentional_overlaps"][0]["overlap_seconds"] == 1.0
    assert not any(item["code"] == "same_speaker_overlap" for item in report["issues"])



def test_post_synthesis_qc_detects_non_adjacent_overlaps_from_long_clip(monkeypatch):
    durations = {
        "/media/audio/long.mp3": 10.0,
        "/media/audio/short-a.mp3": 2.0,
        "/media/audio/short-b.mp3": 2.0,
    }
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: durations[url])
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/long.mp3", "track_type": "dialogue",
         "character_id": "lina", "start_seconds": 0.0, "shot_id": "s1",
         "shot_end_seconds": 12.0},
        {"audio_url": "/media/audio/short-a.mp3", "track_type": "dialogue",
         "character_id": "lina", "start_seconds": 1.0, "shot_id": "s2",
         "shot_end_seconds": 12.0},
        {"audio_url": "/media/audio/short-b.mp3", "track_type": "dialogue",
         "character_id": "lina", "start_seconds": 3.0, "shot_id": "s3",
         "shot_end_seconds": 12.0},
    ], episode_duration=12.0)
    overlaps = [item for item in report["issues"] if item["code"] == "same_speaker_overlap"]
    assert len(overlaps) == 2
    assert [item["overlap_seconds"] for item in overlaps] == [2.0, 2.0]


def test_post_synthesis_qc_reports_speech_outside_episode_boundaries(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 2.0)
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/a.mp3", "track_type": "narration",
         "start_seconds": -0.3, "shot_id": "s1", "shot_end_seconds": 2.0},
    ], episode_duration=1.0)
    codes = {item["code"] for item in report["issues"]}
    assert "speech_starts_outside_episode" in codes
    assert "speech_exceeds_episode_boundary" in codes



def test_post_synthesis_qc_rejects_invalid_episode_and_threshold_values():
    import pytest

    with pytest.raises(ValueError, match="Episode duration"):
        qc.inspect_post_synthesis_speech([], episode_duration=float("inf"))
    with pytest.raises(ValueError, match="Gap warning threshold"):
        qc.inspect_post_synthesis_speech([], episode_duration=10.0, gap_warning_seconds=float("nan"))
    with pytest.raises(ValueError, match="Boundary tolerance"):
        qc.inspect_post_synthesis_speech([], episode_duration=10.0, boundary_tolerance_seconds=-0.1)


def test_post_synthesis_qc_rejects_non_finite_track_timing(monkeypatch):
    import pytest

    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 1.0)
    with pytest.raises(ValueError, match="start time must be finite"):
        qc.inspect_post_synthesis_speech([
            {"audio_url": "/media/audio/a.mp3", "track_type": "narration",
             "start_seconds": float("nan"), "shot_id": "s1"},
        ], episode_duration=10.0)


def test_post_synthesis_qc_reports_materially_missing_trailing_aligned_text(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 2.0)
    report = qc.inspect_post_synthesis_speech([
        {
            "audio_url": "/media/audio/a.mp3",
            "track_type": "dialogue",
            "character_id": "lina",
            "shot_id": "shot-1",
            "start_seconds": 0.0,
            "expected_text": "The character opens the ancient wooden door.",
            "aligned_text": "The character opens the ancient",
        },
    ], episode_duration=5.0)

    check = report["alignment_checks"][0]
    assert check["status"] == "suspected_truncation"
    assert check["suspected_missing_trailing_characters"] > 4
    assert report["alignment_check_count"] == 1
    assert any(item["code"] == "speech_alignment_trailing_text_missing" for item in report["issues"])
    assert report["passed"] is True


def test_post_synthesis_qc_accepts_complete_alignment_and_ignores_unavailable_alignment(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 2.0)
    report = qc.inspect_post_synthesis_speech([
        {
            "audio_url": "/media/audio/a.mp3",
            "track_type": "dialogue",
            "character_id": "lina",
            "shot_id": "shot-1",
            "start_seconds": 0.0,
            "expected_text": "Hello, Lina!",
            "aligned_text": "Hello Lina",
        },
        {
            "audio_url": "/media/audio/b.mp3",
            "track_type": "narration",
            "shot_id": "shot-2",
            "start_seconds": 2.0,
            "expected_text": "Alignment was not returned.",
        },
    ], episode_duration=5.0)

    assert report["alignment_check_count"] == 1
    assert report["alignment_checks"][0]["status"] == "alignment_consistent"
    assert not any(item["code"] == "speech_alignment_trailing_text_missing" for item in report["issues"])
