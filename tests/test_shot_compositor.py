from types import SimpleNamespace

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
