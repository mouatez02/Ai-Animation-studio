from types import SimpleNamespace

from PIL import Image

from app.models.production import EpisodePlan
from app.services import visual_asset_qc


def _plan():
    return EpisodePlan(
        title="QC episode",
        target_duration_seconds=15,
        visual_style="2D cartoon",
        characters=[{"id": "lina", "name": "Lina", "appearance_prompt": "Cartoon girl"}],
        shots=[{
            "id": "shot-1",
            "visual_prompt": "Lina in a room",
            "action": "Lina waves",
            "character_ids": ["lina"],
            "location": "Room",
            "duration_hint_seconds": 15,
        }],
    )


def _assets():
    return SimpleNamespace(generated_assets=[
        SimpleNamespace(asset_id="character-lina", kind="character", file_url="/media/assets/lina.png"),
        SimpleNamespace(asset_id="location-room", kind="location", file_url="/media/assets/room.png"),
    ])


def test_visual_asset_qc_accepts_valid_background_and_transparent_cutout(tmp_path, monkeypatch):
    monkeypatch.setattr(
        visual_asset_qc,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    background = Image.new("RGBA", (320, 180), (180, 190, 200, 255))
    background.save(asset_dir / "room.png")
    Image.new("RGB", (256, 256), (220, 180, 160)).save(asset_dir / "lina.png")
    cutout = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for x in range(40, 216):
        for y in range(20, 240):
            cutout.putpixel((x, y), (220, 80, 90, 255))
    cutout.save(asset_dir / "lina-cutout.png")

    result = visual_asset_qc.inspect_episode_visual_assets(
        _plan(), _assets(), {"character-lina": "lina-cutout.png"}
    )

    assert result["passed"] is True
    assert result["checked_count"] == 3
    assert all(item["passed"] for item in result["checks"])


def test_visual_asset_qc_rejects_missing_character_cutout(tmp_path, monkeypatch):
    monkeypatch.setattr(
        visual_asset_qc,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    Image.new("RGBA", (320, 180), (180, 190, 200, 255)).save(asset_dir / "room.png")
    Image.new("RGB", (256, 256), (220, 180, 160)).save(asset_dir / "lina.png")

    result = visual_asset_qc.inspect_episode_visual_assets(_plan(), _assets(), {})

    assert result["passed"] is False
    assert any("transparent character cutout is missing" in item for item in result["failures"])
