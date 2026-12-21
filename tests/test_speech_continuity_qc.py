from app.models.production import DialogueLine, EpisodePlan
from app.services.speech_continuity_qc import inspect_episode_speech_continuity


def _plan():
    return EpisodePlan(
        title="Speech continuity",
        target_duration_seconds=30,
        visual_style="2D cartoon",
        characters=[
            {"id": "a", "name": "A", "appearance_prompt": "A blue cartoon character with a round face."},
            {"id": "b", "name": "B", "appearance_prompt": "An orange cartoon character with a tall hat."},
        ],
        shots=[
            {
                "id": "shot-1",
                "visual_prompt": "Two characters meet in a bright room.",
                "duration_hint_seconds": 10,
                "character_ids": ["a", "b"],
                "narration": "They meet.",
                "narration_start_hint_seconds": 0.5,
                "dialogue": [
                    {"character_id": "a", "text": "Hello!", "start_hint_seconds": 1},
                    {"character_id": "b", "text": "Hi!", "start_hint_seconds": 2},
                ],
            },
            {
                "id": "shot-2",
                "visual_prompt": "The characters walk out together.",
                "duration_hint_seconds": 10,
                "character_ids": ["a", "b"],
                "dialogue": [
                    {"character_id": "a", "text": "Let's go.", "start_hint_seconds": 1},
                ],
            },
        ],
    )


def test_valid_multi_shot_speech_plan_passes_with_stable_speaker_voices():
    report = inspect_episode_speech_continuity(
        _plan(), {"a": "voice-a", "b": "voice-b"}, "narrator"
    )
    assert report["passed"] is True
    assert report["checked_dialogue_line_count"] == 3
    assert report["checked_narration_count"] == 1
    assert report["issues"] == []


def test_duplicate_same_speaker_start_is_an_error():
    plan = _plan()
    plan.shots[0].dialogue.append(
        DialogueLine(character_id="a", text="Again!", start_hint_seconds=1)
    )
    report = inspect_episode_speech_continuity(
        plan, {"a": "voice-a", "b": "voice-b"}, "narrator"
    )
    assert report["passed"] is False
    assert report["issues"][0]["code"] == "duplicate_same_speaker_start"


def test_simultaneous_different_speakers_are_advisory_not_blocking():
    plan = _plan()
    plan.shots[0].dialogue[1].start_hint_seconds = 1
    report = inspect_episode_speech_continuity(
        plan, {"a": "voice-a", "b": "voice-b"}, "narrator"
    )
    assert report["passed"] is True
    assert any(item["code"] == "simultaneous_speaker_handoff" for item in report["issues"])
    assert report["warning_count"] == 1


def test_missing_voice_or_out_of_shot_dialogue_fails():
    plan = _plan()
    plan.shots[0].dialogue[0].start_hint_seconds = 10
    report = inspect_episode_speech_continuity(
        plan, {"b": "voice-b"}, "narrator"
    )
    codes = {item["code"] for item in report["issues"]}
    assert report["passed"] is False
    assert "dialogue_outside_normalized_shot" in codes
    assert "missing_speaker_voice" in codes


def test_narration_and_dialogue_same_start_is_advisory():
    plan = _plan()
    plan.shots[0].dialogue[0].start_hint_seconds = 0.5
    report = inspect_episode_speech_continuity(
        plan, {"a": "voice-a", "b": "voice-b"}, "narrator"
    )
    assert report["passed"] is True
    assert any(item["code"] == "narration_dialogue_overlap" for item in report["issues"])
