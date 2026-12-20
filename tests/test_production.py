from app.models.production import EpisodePlan, EpisodeRequest, ShotPlan
from app.services.production_agent import EpisodeProductionAgent, normalize_plan
from app.services.provider_registry import get_capability_report


def test_fallback_plan_is_valid_and_uses_requested_duration():
    request = EpisodeRequest(
        brief="Two friends find a mysterious box in their apartment.",
        target_duration_seconds=45,
        language="en",
        visual_style="stylized cartoon",
    )
    plan = EpisodeProductionAgent.fallback(request)
    assert isinstance(plan, EpisodePlan)
    assert plan.target_duration_seconds == 45
    assert plan.characters[0].id in plan.shots[0].character_ids


def test_shot_plan_has_safe_defaults():
    shot = ShotPlan(id="shot-01", visual_prompt="A bright apartment interior.")
    assert shot.dialogue == []
    assert shot.audio_cues == []
    assert shot.duration_hint_seconds == 5


def test_normalize_plan_accepts_common_llm_field_variants():
    request = EpisodeRequest(
        brief="A girl discovers a secret door in a forest and meets a tiny fox.",
        target_duration_seconds=60,
        language="en",
        visual_style="expressive 2D cartoon",
    )
    raw = {
        "episode_title": "The Hidden Door",
        "summary": "A girl discovers a magical world.",
        "characters": [
            {
                "character_id": "lina",
                "character_name": "Lina",
                "appearance": "A young girl with a red coat, dark braid and green eyes.",
                "voice": "Bright curious young voice",
            },
            {
                "id": "fox",
                "name": "Pip",
                "visual_description": "A tiny orange fox with a blue scarf and oversized ears.",
            },
        ],
        "shots": [
            {
                "shot_number": 1,
                "setting": "Moonlit forest",
                "visual_description": "Lina notices a glowing door between two ancient trees.",
                "action": "She steps closer and reaches toward the handle.",
                "camera_direction": "Wide shot, then close-up on her hand.",
                "characters": ["lina"],
                "dialogue": [{"speaker": "lina", "line": "Who is there?"}],
                "subtitles": ["Who is there?"],
                "sound_design": ["Forest night ambience", "A magical chime sound effect"],
                "duration_seconds": 6,
            }
        ],
    }

    plan = EpisodePlan.model_validate(normalize_plan(raw, request))
    assert plan.title == "The Hidden Door"
    assert len(plan.characters) == 2
    assert plan.shots[0].id == "shot-01"
    assert plan.shots[0].dialogue[0].character_id == "lina"
    assert plan.shots[0].captions[0].text == "Who is there?"
    assert {cue.kind for cue in plan.shots[0].audio_cues} == {"ambience", "sfx"}


def test_normalize_plan_supplies_safe_values_for_sparse_output():
    request = EpisodeRequest(brief="A robot learns how to make a friend.", target_duration_seconds=30)
    plan = EpisodePlan.model_validate(normalize_plan({"title": "A New Friend", "shots": [{}]}, request))
    assert plan.title == "A New Friend"
    assert len(plan.characters) == 1
    assert len(plan.shots) == 1
    assert plan.shots[0].visual_prompt


def test_capability_report_is_explicit_about_unconfigured_services():
    report = get_capability_report()
    assert report.image_generation.available is False
    assert report.audio_generation.available is False
    assert report.animation_rendering.available is False
    assert report.image_generation.state == "not_configured"



def test_normalize_plan_scales_shot_timing_to_episode_runtime():
    request = EpisodeRequest(
        brief="A child follows a glowing butterfly through a quiet garden.",
        target_duration_seconds=60,
    )
    raw = {
        "title": "The Butterfly",
        "characters": [{"id": "child", "name": "Mina", "appearance_prompt": "A child in a yellow raincoat."}],
        "shots": [
            {"id": "a", "visual_prompt": "Mina sees a glowing butterfly.", "duration_hint_seconds": 4},
            {"id": "b", "visual_prompt": "Mina follows the butterfly through flowers.", "duration_hint_seconds": 8},
            {"id": "c", "visual_prompt": "The butterfly lands on Mina's hand.", "duration_hint_seconds": 8},
        ],
    }
    plan = EpisodePlan.model_validate(normalize_plan(raw, request))
    assert round(sum(shot.duration_hint_seconds for shot in plan.shots), 2) == 60
    assert any("normalized to the requested episode runtime" in note for note in plan.production_notes)
