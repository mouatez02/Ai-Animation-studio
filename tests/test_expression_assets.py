from types import SimpleNamespace

from PIL import Image

from app.models.expression_assets import ExpressionAssetRequest
from app.services import expression_assets


def test_expression_overlay_is_transparent_and_varies_by_emotion():
    happy = expression_assets.draw_expression_overlay(
        ExpressionAssetRequest(character_id="lina", expression="happy")
    )
    angry = expression_assets.draw_expression_overlay(
        ExpressionAssetRequest(character_id="lina", expression="angry")
    )
    assert happy.mode == "RGBA"
    assert happy.size == (256, 128)
    assert happy.getchannel("A").getextrema()[0] == 0
    assert happy.tobytes() != angry.tobytes()


def test_expression_asset_is_saved_under_character_name(tmp_path, monkeypatch):
    monkeypatch.setattr(
        expression_assets,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    result = expression_assets.generate_expression_asset(
        ExpressionAssetRequest(character_id="pip", expression="surprised")
    )
    assert result["image_name"] == "pip-face-surprised.png"
    assert result["file_url"] == "/media/assets/pip-face-surprised.png"
    with Image.open(tmp_path / "assets" / result["image_name"]) as image:
        assert image.mode == "RGBA"
        assert image.size == (256, 128)


def test_expression_asset_rejects_unsafe_character_id():
    import pytest

    with pytest.raises(ValueError):
        ExpressionAssetRequest(character_id="../lina", expression="happy")
