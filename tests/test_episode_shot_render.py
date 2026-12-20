from app.models.production import EpisodePlan
from app.services.episode_shot_render import _camera_for, _motion_for, _shot_durations


def _plan():
    return EpisodePlan(
        title="Test episode",
        target_duration_seconds=30,
        visual_style="2D cartoon",
        characters=[{"id": "lina", "name": "Lina", "appearance_prompt": "A cartoon girl with red coat."}],
        shots=[
            {"id": "s1", "visual_prompt": "Lina enters the room.", "action": "Lina walks in.", "character_ids": ["lina"], "location": "Room", "duration_hint_seconds": 5},
            {"id": "s2", "visual_prompt": "Lina speaks.", "action": "Lina talks.", "character_ids": ["lina"], "location": "Room", "duration_hint_seconds": 10},
        ],
    )


def test_shot_durations_scale_to_episode_runtime():
    durations = _shot_durations(_plan())
    assert sum(durations) == 30
    assert durations == [10, 20]


def test_motion_and_camera_keyword_mapping():
    assert _motion_for("The hero walks into the room") == "walk"
    assert _motion_for("The hero waves") == "wave"
    assert _camera_for("slow zoom close-up") == "slow_zoom"
    assert _camera_for("pan right") == "pan_right"


def test_episode_shot_render_request_accepts_shot_relative_face_cues():
    from app.models.episode_assets import EpisodeAssetGenerationResponse
    from app.models.episode_shot_render import EpisodeShotRenderRequest

    assets = EpisodeAssetGenerationResponse(
        episode_title="Test episode",
        generated_assets=[],
        shot_assets=[],
        generated_count=0,
        failures=[],
    )
    request = EpisodeShotRenderRequest(
        plan=_plan(),
        assets=assets,
        face_cues_by_shot={
            "s1": [{
                "image_name": "lina-mouth-open.png",
                "start_time": 0.1,
                "end_time": 0.3,
                "x": -120,
                "y": -90,
            }]
        },
    )
    assert request.face_cues_by_shot["s1"][0].image_name == "lina-mouth-open.png"
    assert request.face_cues_by_shot["s1"][0].end_time == 0.3


def test_episode_shot_render_rejects_face_cue_with_invalid_interval():
    import pytest
    from pydantic import ValidationError
    from app.models.episode_assets import EpisodeAssetGenerationResponse
    from app.models.episode_shot_render import EpisodeShotRenderRequest

    assets = EpisodeAssetGenerationResponse(
        episode_title="Test episode",
        generated_assets=[],
        shot_assets=[],
        generated_count=0,
        failures=[],
    )
    with pytest.raises(ValidationError):
        EpisodeShotRenderRequest(
            plan=_plan(),
            assets=assets,
            face_cues_by_shot={
                "s1": [{
                    "image_name": "lina-mouth-open.png",
                    "start_time": 0.3,
                    "end_time": 0.1,
                }]
            },
        )


def test_absolute_character_cues_are_split_at_shot_boundary():
    from types import SimpleNamespace
    from app.services.face_cue_timeline import map_character_cues_to_shots

    mapped = map_character_cues_to_shots(
        _plan(),
        {
            "lina": [
                SimpleNamespace(
                    image_name="lina-mouth-open.png",
                    start_time=9.5,
                    end_time=10.5,
                    x=-120,
                    y=-90,
                    z_index=60,
                )
            ]
        },
    )
    assert mapped["s1"][0].start_time == 9.5
    assert mapped["s1"][0].end_time == 10
    assert mapped["s2"][0].start_time == 0
    assert mapped["s2"][0].end_time == 0.5


def test_character_cues_are_not_attached_to_shots_where_character_is_absent():
    from types import SimpleNamespace
    from app.services.face_cue_timeline import map_character_cues_to_shots

    plan = _plan()
    plan.shots[1].character_ids = []
    mapped = map_character_cues_to_shots(
        plan,
        {
            "lina": [
                SimpleNamespace(
                    image_name="lina-mouth-open.png",
                    start_time=12,
                    end_time=13,
                    x=0,
                    y=0,
                    z_index=60,
                )
            ]
        },
    )
    assert "s2" not in mapped


def test_generated_viseme_cues_are_offset_to_character_staging_position():
    from app.models.episode_shot_render import EpisodeShotRenderRequest
    from app.models.episode_assets import EpisodeAssetGenerationResponse
    from app.models.lip_sync import LipSyncCue
    from app.services.episode_shot_render import _position_face_cues

    plan = _plan()
    from app.models.production import CharacterActingCue
    plan.shots[0].acting_cues = [CharacterActingCue(
        character_id="lina", x=-0.5, y=0.25, scale=1,
        facing="front", gaze="camera", expression="happy", body_pose="standing",
    )]
    request = EpisodeShotRenderRequest(
        plan=plan,
        assets=EpisodeAssetGenerationResponse(
            episode_title="Test episode",
            generated_assets=[],
            shot_assets=[],
            generated_count=0,
            failures=[],
        ),
        character_lip_sync_cues={
            "lina": [LipSyncCue(
                image_name="lina-mouth-open.png",
                start_time=0.2,
                end_time=0.4,
                x=10,
                y=-5,
                z_index=60,
            )]
        },
    )
    positioned = _position_face_cues(request, plan.shots[0], 640, 360, [
        __import__("app.models.shot_composition", fromlist=["ShotFaceOverlayCue"]).ShotFaceOverlayCue(
            image_name="lina-mouth-open.png",
            start_time=0.2,
            end_time=0.4,
            x=10,
            y=-5,
        )
    ])
    assert positioned[0].x == -124.4
    assert positioned[0].y == 32.8


def test_ai_expression_cue_becomes_timed_face_overlay(monkeypatch):
    from app.models.production import CharacterActingCue
    from app.services import episode_shot_render

    plan = _plan()
    plan.shots[0].acting_cues = [
        CharacterActingCue(character_id="lina", expression="surprised")
    ]
    monkeypatch.setattr(
        episode_shot_render,
        "generate_expression_asset",
        lambda request: {"image_name": f"{request.character_id}-face-{request.expression}.png"},
    )
    cues = episode_shot_render._expression_cues_for_shot(
        plan.shots[0], ["lina"], 10, {"lina": {"x": 12, "y": -90, "z_index": 60}}
    )
    assert len(cues) == 1
    assert cues[0].image_name == "lina-face-surprised.png"
    assert cues[0].start_time == 0
    assert cues[0].end_time == 10
    assert cues[0].x == 12
    assert cues[0].y == -145
    assert cues[0].z_index == 50



def test_face_overlay_inherits_staged_character_scale():
    from app.models.shot_composition import ShotFaceOverlayCue
    from app.services.episode_shot_render import _position_face_cues
    from app.models.production import CharacterActingCue

    plan = _plan()
    plan.shots[0].acting_cues = [
        CharacterActingCue(character_id="lina", scale=1.6)
    ]
    cue = ShotFaceOverlayCue(
        image_name="lina-mouth-open.png",
        start_time=0,
        end_time=1,
        scale=1,
    )
    positioned = _position_face_cues(None, plan.shots[0], 1280, 720, [cue])
    assert positioned[0].scale == 1.6
