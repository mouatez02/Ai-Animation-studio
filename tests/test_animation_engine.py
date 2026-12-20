import pytest

from app.services.animation_engine import render_image_motion


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"image_name": "../outside.png"}, "filename inside"),
        ({"image_name": "scene.png", "duration_seconds": 0}, "between 1 and 30"),
        ({"image_name": "scene.png", "duration_seconds": 31}, "between 1 and 30"),
        ({"image_name": "scene.png", "fps": 11}, "between 12 and 30"),
        ({"image_name": "scene.png", "fps": 31}, "between 12 and 30"),
        ({"image_name": "scene.png", "motion": "rotate"}, "Unsupported motion"),
    ],
)
def test_render_image_motion_rejects_invalid_input(kwargs, message):
    with pytest.raises(ValueError, match=message):
        render_image_motion(**kwargs)
