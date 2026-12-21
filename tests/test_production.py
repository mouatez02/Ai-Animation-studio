import pytest
from pydantic import ValidationError

from app.models.production import AudioCue, EpisodePlan, EpisodeRequest, ShotPlan
from app.services.asset_planner import build_asset_pack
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
    assert plan.shots[0].narration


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
    assert {cue.kind for cue in plan.shots[0].audio_cues} == {"sfx"}


def test_normalize_plan_supplies_safe_values_for_sparse_output():
    request = EpisodeRequest(brief="A robot learns how to make a friend.", target_duration_seconds=30)
    plan = EpisodePlan.model_validate(normalize_plan({"title": "A New Friend", "shots": [{}]}, request))
    assert plan.title == "A New Friend"
    assert len(plan.characters) == 1
    assert len(plan.shots) == 1
    assert plan.shots[0].visual_prompt


def test_capability_report_is_explicit_about_unconfigured_services(monkeypatch):
    # Keep this capability test independent of host-installed FFmpeg binaries.
    from app.services import provider_registry

    monkeypatch.setattr(provider_registry.shutil, "which", lambda _name: None)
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



def test_asset_pack_reuses_character_and_location_assets_across_shots():
    plan = EpisodePlan(
        title="The Hidden Door",
        logline="A girl finds a magical door.",
        target_duration_seconds=30,
        visual_style="expressive 2D cartoon",
        characters=[{
            "id": "lina",
            "name": "Lina",
            "role": "Hero",
            "appearance_prompt": "A girl with a red coat and dark braid.",
            "voice_profile": "Curious bright voice",
            "personality": "Brave and curious",
        }],
        shots=[
            {
                "id": "shot-01",
                "location": "Moonlit forest",
                "visual_prompt": "Lina sees a glowing door.",
                "character_ids": ["lina"],
                "duration_hint_seconds": 10,
            },
            {
                "id": "shot-02",
                "location": "Moonlit forest",
                "visual_prompt": "Lina opens the glowing door.",
                "character_ids": ["lina"],
                "duration_hint_seconds": 20,
            },
        ],
    )
    pack = build_asset_pack(plan)
    assert len(pack.characters) == 1
    assert len(pack.locations) == 1
    assert pack.shot_briefs[0].asset_ids == pack.shot_briefs[1].asset_ids
    assert "canonical design reference" in pack.characters[0].continuity_notes[0]
    assert len(pack.shot_briefs) == 2



def test_normalize_plan_keeps_per_shot_narration():
    request = EpisodeRequest(
        brief="A child finds a lost puppy and helps it return home.",
        target_duration_seconds=30,
    )
    raw = {
        "title": "A Lost Puppy",
        "characters": [{"id": "child", "name": "Mina", "appearance_prompt": "A child in a yellow coat."}],
        "shots": [{
            "id": "shot-01",
            "visual_prompt": "Mina discovers a puppy beside a tree.",
            "voiceover": "One afternoon, Mina heard a tiny bark.",
        }],
    }
    plan = EpisodePlan.model_validate(normalize_plan(raw, request))
    assert plan.shots[0].narration == "One afternoon, Mina heard a tiny bark."


def test_normalize_plan_preserves_structured_character_acting_and_camera():
    request = EpisodeRequest(
        brief="A fox waves to a girl across a forest path.",
        target_duration_seconds=20,
    )
    raw = {
        "title": "A Friendly Wave",
        "characters": [
            {"id": "fox", "name": "Pip", "appearance_prompt": "A small orange fox wearing a blue scarf."},
            {"id": "girl", "name": "Mina", "appearance_prompt": "A girl wearing a yellow raincoat."},
        ],
        "shots": [{
            "id": "shot-01",
            "visual_prompt": "Pip waves to Mina across the path.",
            "character_ids": ["fox", "girl"],
            "shot_type": "wide",
            "camera_motion": "slow_zoom",
            "acting_cues": [
                {
                    "character_id": "fox", "screen_position": "left", "x": -0.6,
                    "facing": "right", "gaze": "other_character", "expression": "happy",
                    "body_pose": "waving", "gesture": "Raises one paw in greeting.", "intensity": 1.1,
                },
                {
                    "character_id": "girl", "screen_position": "right", "x": 0.6,
                    "facing": "left", "gaze": "other_character", "expression": "surprised",
                    "body_pose": "reacting",
                },
            ],
        }],
    }
    plan = EpisodePlan.model_validate(normalize_plan(raw, request))
    shot = plan.shots[0]
    assert shot.camera_motion == "slow_zoom"
    assert shot.shot_type == "wide"
    assert shot.acting_cues[0].character_id == "fox"
    assert shot.acting_cues[0].facing == "right"
    assert shot.acting_cues[0].body_pose == "waving"
    assert shot.acting_cues[1].expression == "surprised"


def test_normalized_shot_durations_sum_to_episode_runtime():
    from app.models.production import normalized_shot_durations

    plan = EpisodePlan(
        title="Timeline",
        target_duration_seconds=60,
        visual_style="2D cartoon",
        characters=[{
            "id": "hero",
            "name": "Hero",
            "appearance_prompt": "A cheerful cartoon explorer wearing a green jacket.",
        }],
        shots=[
            {"id": "one", "visual_prompt": "The hero enters the room.", "duration_hint_seconds": 4},
            {"id": "two", "visual_prompt": "The hero finds a key.", "duration_hint_seconds": 8},
            {"id": "three", "visual_prompt": "The hero opens the door.", "duration_hint_seconds": 8},
        ],
    )
    durations = normalized_shot_durations(plan)
    assert len(durations) == 3
    assert round(sum(durations), 6) == 60
    assert durations[1] == 2 * durations[0]


def test_audio_cue_accepts_per_effect_mix_controls():
    cue = AudioCue(
        kind="sfx",
        description="A sharp cartoon impact.",
        duration_hint_seconds=2,
        volume=1.4,
        fade_in_seconds=0.2,
        fade_out_seconds=0.5,
    )
    assert cue.volume == 1.4
    assert cue.fade_in_seconds == 0.2
    assert cue.fade_out_seconds == 0.5


def test_audio_cue_rejects_fades_longer_than_effect():
    with pytest.raises(ValidationError, match="fade durations"):
        AudioCue(
            kind="sfx",
            description="A short cartoon pop.",
            duration_hint_seconds=1,
            fade_in_seconds=0.7,
            fade_out_seconds=0.5,
        )


def test_audio_cue_rejects_out_of_range_volume():
    with pytest.raises(ValidationError, match="volume"):
        AudioCue(
            kind="sfx",
            description="A loud cartoon crash.",
            volume=2.5,
        )
