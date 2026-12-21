from app.models.production import EpisodePlan
from app.services.audio_preflight_qc import inspect_episode_audio_preflight


def _plan():
    return EpisodePlan(
        title="Voice preflight",
        target_duration_seconds=15,
        visual_style="2D cartoon",
        characters=[
            {"id": "lina", "name": "Lina", "appearance_prompt": "A cheerful cartoon girl in a yellow coat."},
            {"id": "robot", "name": "Robot", "appearance_prompt": "A small friendly blue cartoon robot."},
        ],
        shots=[{
            "id": "shot-1",
            "visual_prompt": "Lina speaks to the robot in a bright room.",
            "character_ids": ["lina", "robot"],
            "duration_hint_seconds": 15,
            "narration": "A new day begins.",
            "dialogue": [
                {"character_id": "lina", "text": "Hello, robot!"},
                {"character_id": "robot", "text": "Hello, Lina!"},
            ],
        }],
    )


def test_audio_preflight_accepts_complete_voice_configuration():
    report = inspect_episode_audio_preflight(
        _plan(),
        {"lina": "voice-lina", "robot": "voice-robot"},
        "voice-narrator",
    )
    assert report["passed"] is True
    assert report["checked_speaking_character_count"] == 2
    assert report["has_narration"] is True
    assert report["error_count"] == 0


def test_audio_preflight_reports_each_missing_speaker_and_narrator():
    report = inspect_episode_audio_preflight(_plan(), {"lina": "voice-lina"}, None)
    assert report["passed"] is False
    assert {item["code"] for item in report["issues"]} == {
        "missing_character_voice", "missing_narrator_voice"
    }
    assert next(item for item in report["issues"] if item["code"] == "missing_character_voice")["character_id"] == "robot"


def test_audio_preflight_rejects_unknown_character_voice_assignment():
    report = inspect_episode_audio_preflight(
        _plan(),
        {"lina": "voice-lina", "robot": "voice-robot", "ghost": "voice-ghost"},
        "voice-narrator",
    )
    assert report["passed"] is False
    assert report["issues"][0]["code"] == "unknown_voice_assignment"
    assert report["issues"][0]["character_id"] == "ghost"


def test_audio_preflight_does_not_require_narrator_when_plan_has_no_narration():
    plan = _plan()
    plan.shots[0].narration = ""
    report = inspect_episode_audio_preflight(
        plan, {"lina": "voice-lina", "robot": "voice-robot"}, None
    )
    assert report["passed"] is True
    assert report["has_narration"] is False
