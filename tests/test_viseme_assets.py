from types import SimpleNamespace

from PIL import Image

from app.models.viseme_assets import VisemeAssetRequest
from app.services import viseme_assets


def test_generates_six_transparent_mouth_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(
        viseme_assets,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    request = VisemeAssetRequest(character_id="lina", width=256, height=128)
    result = viseme_assets.generate_viseme_assets(request)

    assert result["count"] == 6
    assert {item["viseme"] for item in result["assets"]} == {
        "rest", "open", "wide", "round", "closed", "teeth"
    }
    for item in result["assets"]:
        path = tmp_path / "assets" / item["image_name"]
        assert path.is_file()
        with Image.open(path) as image:
            assert image.size == (256, 128)
            assert image.mode == "RGBA"
            assert image.getchannel("A").getextrema()[0] == 0


def test_viseme_assets_support_custom_dimensions(tmp_path, monkeypatch):
    monkeypatch.setattr(
        viseme_assets,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    result = viseme_assets.generate_viseme_assets(
        VisemeAssetRequest(character_id="pip", width=384, height=192, style="simple_cartoon")
    )
    assert all(item["width"] == 384 and item["height"] == 192 for item in result["assets"])
