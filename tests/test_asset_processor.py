from io import BytesIO
from types import SimpleNamespace

from PIL import Image
import pytest

from app.services import asset_processor


def _png_bytes():
    image = Image.new("RGBA", (100, 80), (255, 0, 0, 255))
    for x in range(100):
        image.putpixel((x, 0), (255, 0, 0, 0))
        image.putpixel((x, 79), (255, 0, 0, 0))
    for y in range(80):
        image.putpixel((0, y), (255, 0, 0, 0))
        image.putpixel((99, y), (255, 0, 0, 0))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_prepare_image_asset_normalizes_and_creates_preview(tmp_path, monkeypatch):
    monkeypatch.setattr(
        asset_processor,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    result = asset_processor.prepare_image_asset(_png_bytes(), "Lina / Character")
    assert result["asset_id"] == "lina-character"
    assert result["file_url"].endswith(".png")
    assert result["preview_url"].endswith("-preview.png")
    assert result["width"] == 98
    assert result["height"] == 78
    assert result["background_removed"] is False
    assert (tmp_path / "assets" / result["file_url"].split("/")[-1]).is_file()


def test_prepare_image_asset_rejects_empty_and_invalid_files():
    with pytest.raises(ValueError, match="empty"):
        asset_processor.prepare_image_asset(b"", "empty")
    with pytest.raises(ValueError, match="valid supported image"):
        asset_processor.prepare_image_asset(b"not an image", "bad")


def test_prepare_image_asset_rejects_unsupported_format(tmp_path, monkeypatch):
    monkeypatch.setattr(
        asset_processor,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    buffer = BytesIO()
    Image.new("RGB", (10, 10)).save(buffer, format="BMP")
    with pytest.raises(ValueError, match="Only PNG"):
        asset_processor.prepare_image_asset(buffer.getvalue(), "bmp")


def test_prepare_image_asset_rejects_upload_over_size_limit():
    with pytest.raises(ValueError, match="20 MB"):
        asset_processor.prepare_image_asset(
            b"x" * (asset_processor.MAX_IMAGE_BYTES + 1),
            "oversized",
        )
