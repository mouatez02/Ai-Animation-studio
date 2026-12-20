from PIL import Image
import pytest

from app.models.shot_composition import ShotCompositionRequest
from app.services import shot_compositor


def test_load_asset_requires_transparency_for_character(tmp_path):
    Image.new("RGB", (20, 20), "red").save(tmp_path / "opaque.png")
    with pytest.raises(ValueError, match="transparent background"):
        shot_compositor._load_asset(tmp_path, "opaque.png", require_alpha=True)


def test_cover_fills_frame():
    image = Image.new("RGB", (100, 50), "blue")
    result = shot_compositor._cover(image, 80, 80)
    assert result.size == (80, 80)


def test_composition_request_rejects_unsafe_asset_names():
    with pytest.raises(ValueError, match="filenames"):
        ShotCompositionRequest(background_image="../outside.png")


def test_character_motion_is_deterministic():
    request = ShotCompositionRequest(
        background_image="background.png",
        characters=[{"image_name": "person.png", "motion": "walk"}],
    )
    item = request.characters[0]
    assert shot_compositor._character_motion(item, 0.5) == shot_compositor._character_motion(item, 0.5)


def test_face_overlay_cue_requires_valid_interval_and_shot_bounds():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ShotCompositionRequest(
            background_image="background.png",
            duration_seconds=3,
            face_cues=[{
                "image_name": "mouth-open.png",
                "start_time": 2,
                "end_time": 4,
            }],
        )


def test_face_overlay_is_composited_only_during_its_time_window():
    from app.models.shot_composition import ShotFaceOverlayCue

    background = Image.new("RGBA", (640, 360), "white")
    overlay = Image.new("RGBA", (10, 10), (255, 0, 0, 255))
    cue = ShotFaceOverlayCue(
        image_name="mouth-open.png",
        start_time=0.5,
        end_time=1.0,
        x=0,
        y=0,
    )
    request = ShotCompositionRequest(
        background_image="background.png",
        duration_seconds=2,
        width=640,
        height=360,
        face_cues=[cue],
    )
    before = shot_compositor._compose_frame(background, [], [(cue, overlay)], request, 0.25)
    active = shot_compositor._compose_frame(background, [], [(cue, overlay)], request, 0.75)
    assert before.getpixel((320, 180)) == (255, 255, 255)
    assert active.getpixel((320, 180)) == (255, 0, 0)



def test_face_overlay_scale_changes_composited_size():
    from app.models.shot_composition import ShotFaceOverlayCue

    background = Image.new("RGBA", (640, 360), "white")
    overlay = Image.new("RGBA", (10, 10), (255, 0, 0, 255))
    cue = ShotFaceOverlayCue(
        image_name="mouth-open.png",
        start_time=0,
        end_time=1,
        x=0,
        y=0,
        scale=2,
    )
    request = ShotCompositionRequest(
        background_image="background.png",
        duration_seconds=1,
        width=640,
        height=360,
        face_cues=[cue],
    )
    frame = shot_compositor._compose_frame(background, [], [(cue, overlay)], request, 0.5)
    assert frame.getpixel((329, 180)) == (255, 0, 0)
    assert frame.getpixel((331, 180)) == (255, 255, 255)
