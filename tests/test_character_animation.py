import pytest
from PIL import Image

from app.models.character_animation import LayeredCharacterRequest
from app.services.character_animation import (
    _compose_character_frame,
    _sample_keyframes,
)


def test_keyframes_are_interpolated_linearly():
    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [{
            "name": "arm",
            "image_name": "arm.png",
            "keyframes": [
                {"time": 0, "x": 0, "rotation": 0, "scale": 1},
                {"time": 2, "x": 100, "rotation": 40, "scale": 2},
            ],
        }],
    })
    values = _sample_keyframes(request.layers[0].keyframes, 1)
    assert values == (50, 0, 20, 1.5)


def test_keyframes_must_be_ascending_and_unique():
    with pytest.raises(ValueError, match="unique and ascending"):
        LayeredCharacterRequest.model_validate({
            "duration_seconds": 2,
            "layers": [{
                "name": "body",
                "image_name": "body.png",
                "keyframes": [{"time": 1}, {"time": 1}],
            }],
        })


def test_keyframe_cannot_exceed_episode_duration():
    with pytest.raises(ValueError, match="cannot exceed"):
        LayeredCharacterRequest.model_validate({
            "duration_seconds": 2,
            "layers": [{
                "name": "body",
                "image_name": "body.png",
                "keyframes": [{"time": 3}],
            }],
        })


def test_layer_filename_cannot_escape_assets_directory():
    with pytest.raises(ValueError, match="filename inside"):
        LayeredCharacterRequest.model_validate({
            "layers": [{
                "name": "body",
                "image_name": "../body.png",
                "keyframes": [{"time": 0}],
            }],
        })


def test_frame_composition_returns_hd_rgb_frame():
    request = LayeredCharacterRequest.model_validate({
        "layers": [{
            "name": "body",
            "image_name": "body.png",
            "keyframes": [{"time": 0}],
        }],
    })
    layer = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
    frame = _compose_character_frame([(request.layers[0], layer)], request, 0)
    assert frame.size == (1280, 720)
    assert frame.mode == "RGB"


def test_layer_pivot_controls_attachment_position():
    request = LayeredCharacterRequest.model_validate({
        "layers": [{
            "name": "arm",
            "image_name": "arm.png",
            "pivot_x": 0,
            "pivot_y": 0,
            "keyframes": [{"time": 0}],
        }],
    })
    layer = Image.new("RGBA", (20, 20), (255, 0, 0, 255))
    frame = _compose_character_frame([(request.layers[0], layer)], request, 0)
    assert frame.getpixel((640, 360)) == (255, 0, 0)
    assert frame.getpixel((630, 350)) == (0, 0, 0)


def test_rotation_keeps_configured_pivot_fixed():
    request = LayeredCharacterRequest.model_validate({
        "layers": [{
            "name": "arm",
            "image_name": "arm.png",
            "pivot_x": 0,
            "pivot_y": 0,
            "keyframes": [{"time": 0, "rotation": 90}],
        }],
    })
    layer = Image.new("RGBA", (10, 30), (255, 0, 0, 255))
    frame = _compose_character_frame([(request.layers[0], layer)], request, 0)
    assert frame.getpixel((640, 365)) == (255, 0, 0)


def test_wave_motion_changes_layer_rotation():
    from app.services.character_animation import _apply_motion_preset

    request = LayeredCharacterRequest.model_validate({
        "layers": [{
            "name": "right_arm",
            "image_name": "arm.png",
            "motion_preset": "wave",
            "keyframes": [{"time": 0}],
        }],
    })
    values = _apply_motion_preset(request.layers[0], (0, 0, 0, 1), 1 / 6)
    assert values[2] == pytest.approx(28)


def test_idle_motion_is_bounded_and_deterministic():
    from app.services.character_animation import _apply_motion_preset

    request = LayeredCharacterRequest.model_validate({
        "layers": [{
            "name": "body",
            "image_name": "body.png",
            "motion_preset": "idle",
            "keyframes": [{"time": 0}],
        }],
    })
    first = _apply_motion_preset(request.layers[0], (0, 0, 0, 1), 0.5)
    second = _apply_motion_preset(request.layers[0], (0, 0, 0, 1), 0.5)
    assert first == second
    assert abs(first[1]) <= 3
    assert abs(first[2]) <= 2
