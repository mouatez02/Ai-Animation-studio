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


def test_post_synthesis_qc_reports_speech_extending_beyond_episode(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 2.0)
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/a.mp3", "track_type": "narration",
         "start_seconds": 9.0, "shot_id": "last", "shot_end_seconds": 10.0},
    ], episode_duration=10.0)
    issue = next(item for item in report["issues"]
                 if item["code"] == "speech_exceeds_episode_boundary")
    assert issue["overrun_seconds"] == 1.0
    assert report["warning_count"] == len(report["issues"])


def test_post_synthesis_qc_reports_speech_starting_outside_episode(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 1.0)
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/a.mp3", "track_type": "narration",
         "start_seconds": 11.0, "shot_id": "late", "shot_end_seconds": 12.0},
    ], episode_duration=10.0)
    assert any(item["code"] == "speech_starts_outside_episode"
               for item in report["issues"])


def test_post_synthesis_qc_flags_material_missing_trailing_alignment(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 1.5)
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/a.mp3", "track_type": "dialogue",
         "character_id": "lina", "shot_id": "s1", "start_seconds": 0,
         "expected_text": "The final sentence is not complete",
         "aligned_text": "The final sentence"},
    ], episode_duration=5.0)
    issue = next(item for item in report["issues"]
                 if item["code"] == "speech_alignment_trailing_text_missing")
    assert issue["suspected_missing_trailing_characters"] > 4
    assert report["alignment_checks"][0]["status"] == "suspected_truncation"


def test_post_synthesis_qc_does_not_flag_complete_alignment(monkeypatch):
    monkeypatch.setattr(qc.shutil, "which", lambda name: name)
    monkeypatch.setattr(qc, "_probe_duration", lambda url, ffprobe: 1.5)
    report = qc.inspect_post_synthesis_speech([
        {"audio_url": "/media/audio/a.mp3", "track_type": "dialogue",
         "character_id": "lina", "shot_id": "s1", "start_seconds": 0,
         "expected_text": "Hello there!", "aligned_text": "Hello there!"},
    ], episode_duration=5.0)
    assert report["alignment_checks"][0]["status"] == "alignment_consistent"
    assert not any(item["code"] == "speech_alignment_trailing_text_missing"
                   for item in report["issues"])
