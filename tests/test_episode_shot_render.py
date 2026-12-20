from types import SimpleNamespace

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
