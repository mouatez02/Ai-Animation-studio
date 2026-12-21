from pathlib import Path
from types import SimpleNamespace

import pytest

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


def test_character_lip_sync_combines_artwork_and_speech(monkeypatch):
    import asyncio

    async def fake_aligned(request):
        assert set(request.viseme_images) == {"rest", "open", "wide", "round", "closed", "teeth"}
        return {
            "audio_url": "/media/audio/aligned-test.mp3",
            "duration_seconds": 1.2,
            "cue_count": 4,
            "cues": [],
            "method": "test alignment",
            "note": "test",
        }

    monkeypatch.setattr(viseme_assets, "generate_viseme_assets", lambda request: {
        "assets": [
            {"viseme": key, "image_name": f"lina-mouth-{key}.png", "file_url": f"/media/assets/lina-mouth-{key}.png", "width": 256, "height": 128}
            for key in ("rest", "open", "wide", "round", "closed", "teeth")
        ]
    })
    monkeypatch.setattr(viseme_assets, "synthesize_aligned_visemes", fake_aligned)
    request = viseme_assets.CharacterLipSyncRequest(
        character_id="lina",
        text="Hello",
        voice_id="voice-1",
    )
    result = asyncio.run(viseme_assets.create_character_lip_sync(request))
    assert result["character_id"] == "lina"
    assert result["cue_count"] == 4
    assert len(result["viseme_assets"]) == 6



def test_viseme_asset_generation_rolls_back_when_group_publish_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(
        viseme_assets,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    import os

    original_link = os.link
    calls = 0

    def fail_second_publish(source, target, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated viseme publication failure")
        return original_link(source, target, *args, **kwargs)

    monkeypatch.setattr(os, "link", fail_second_publish)
    request = VisemeAssetRequest(character_id="rollback", width=256, height=128)

    with pytest.raises(OSError, match="viseme publication failure"):
        viseme_assets.generate_viseme_assets(request)

    assert list((tmp_path / "assets").iterdir()) == []
