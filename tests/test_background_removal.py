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


def test_remove_background_cleans_both_outputs_when_preview_publish_fails(tmp_path, monkeypatch):
    assets = tmp_path / "assets"
    assets.mkdir()
    Image.new("RGB", (20, 30), "white").save(assets / "character.png")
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
    import os

    original_link = os.link
    calls = 0

    def fail_second_publish(source, target, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated preview publish failure")
        return original_link(source, target, *args, **kwargs)

    monkeypatch.setattr(os, "link", fail_second_publish)
    with pytest.raises(OSError, match="preview publish failure"):
        background_removal.remove_image_background("character.png")
    assert sorted(path.name for path in assets.iterdir()) == ["character.png"]
