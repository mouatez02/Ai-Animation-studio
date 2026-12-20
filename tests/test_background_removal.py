from io import BytesIO
from types import SimpleNamespace

from PIL import Image
import pytest

from app.services import background_removal


def test_remove_background_creates_transparent_cutout(tmp_path, monkeypatch):
    assets = tmp_path / "assets"
    assets.mkdir()
    source = assets / "character.png"
    Image.new("RGB", (20, 30), "white").save(source)

    output = BytesIO()
    result_image = Image.new("RGBA", (20, 30), (255, 0, 0, 255))
    result_image.putpixel((0, 0), (255, 0, 0, 0))
    result_image.save(output, format="PNG")

    monkeypatch.setattr(
        background_removal,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setitem(
        __import__("sys").modules,
        "rembg",
        SimpleNamespace(remove=lambda data: output.getvalue()),
    )

    result = background_removal.remove_image_background("character.png")
    assert result["background_removed"] is True
    assert result["has_transparency"] is True
    assert (assets / result["file_url"].split("/")[-1]).is_file()


def test_remove_background_rejects_path_traversal():
    with pytest.raises(ValueError, match="filename"):
        background_removal.remove_image_background("../secret.png")
