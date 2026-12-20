from app.models.production import EpisodePlan
from app.services.plan_integrity_qc import inspect_episode_plan_integrity


def _plan(**overrides):
    shot = {"id": "shot-01", "visual_prompt": "A hero enters a bright room.", "duration_hint_seconds": 5, "character_ids": ["hero"]}
    shot.update(overrides)
    return EpisodePlan(title="Integrity test", target_duration_seconds=30, visual_style="2D cartoon",
        characters=[{"id": "hero", "name": "Hero", "appearance_prompt": "A cheerful explorer in a green jacket."}],
        shots=[shot])


def test_valid_plan_passes():
    report = inspect_episode_plan_integrity(_plan(
        acting_cues=[{"character_id": "hero", "expression": "happy"}],
        dialogue=[{"character_id": "hero", "text": "Hello!", "start_hint_seconds": 1}],
        captions=[{"text": "Hello!", "start_hint_seconds": 1, "end_hint_seconds": 2}],
        audio_cues=[{"kind": "sfx", "description": "A soft door click", "start_hint_seconds": 1, "duration_hint_seconds": 2}]))
    assert report["passed"] is True and report["issues"] == []


def test_unknown_and_duplicate_staged_characters_are_reported():
    report = inspect_episode_plan_integrity(_plan(character_ids=["ghost", "ghost"]))
    codes = [item["code"] for item in report["issues"]]
    assert report["passed"] is False
    assert "unknown_staged_character" in codes and "duplicate_staged_character" in codes


def test_acting_and_dialogue_must_reference_staged_characters():
    report = inspect_episode_plan_integrity(_plan(
        acting_cues=[{"character_id": "guest"}],
        dialogue=[{"character_id": "guest", "text": "I'm here!"}]))
    codes = [item["code"] for item in report["issues"]]
    assert "acting_character_not_staged" in codes
    assert "dialogue_speaker_not_staged" in codes


def test_dialogue_narration_and_captions_cannot_extend_past_shot():
    report = inspect_episode_plan_integrity(_plan(
        narration="The hero walks in.", narration_start_hint_seconds=5,
        dialogue=[{"character_id": "hero", "text": "Wait!", "start_hint_seconds": 5}],
        captions=[{"text": "Wait!", "start_hint_seconds": 4, "end_hint_seconds": 6}]))
    codes = [item["code"] for item in report["issues"]]
    assert {"narration_outside_shot", "dialogue_outside_shot", "caption_outside_shot"} <= set(codes)


def test_duplicate_plan_ids_are_reported_without_mutation():
    plan = _plan()
    plan.shots.append(plan.shots[0].model_copy(deep=True))
    plan.characters.append(plan.characters[0].model_copy(deep=True))
    report = inspect_episode_plan_integrity(plan)
    codes = [item["code"] for item in report["issues"]]
    assert "duplicate_character_id" in codes and "duplicate_shot_id" in codes
    assert len(plan.shots) == 2


def test_sound_effect_overrun_is_advisory():
    report = inspect_episode_plan_integrity(_plan(audio_cues=[{
        "kind": "sfx", "description": "A long rolling cartoon rumble",
        "start_hint_seconds": 4, "duration_hint_seconds": 2}]))
    assert report["passed"] is True
    assert report["warning_count"] == 1
    assert report["issues"][0]["code"] == "audio_cue_outside_shot"
