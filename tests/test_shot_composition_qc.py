from types import SimpleNamespace

from PIL import Image

from app.models.production import EpisodePlan
from app.models.character_animation import CharacterActingCue
from app.services import shot_composition_qc


def _plan(x=0.0, scale=0.8):
    return EpisodePlan(
        title="Composition QC",
        target_duration_seconds=15,
        visual_style="2D cartoon",
        characters=[{"id": "lina", "name": "Lina", "appearance_prompt": "Cartoon girl"}],
        shots=[{
            "id": "shot-1",
            "visual_prompt": "Lina in a room",
            "character_ids": ["lina"],
            "location": "Room",
            "duration_hint_seconds": 15,
            "acting_cues": [{
                "character_id": "lina",
                "x": x,
                "y": 0,
                "scale": scale,
            }],
        }],
    )


def _cutout(tmp_path):
    folder = tmp_path / "assets"
    folder.mkdir()
    image = Image.new("RGBA", (400, 500), (0, 0, 0, 0))
    for x in range(20, 380):
        for y in range(10, 490):
            image.putpixel((x, y), (220, 80, 90, 255))
    image.save(folder / "lina-cutout.png")
    return folder


def test_composition_qc_accepts_character_inside_frame(tmp_path, monkeypatch):
    _cutout(tmp_path)
    monkeypatch.setattr(
        shot_composition_qc,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    result = shot_composition_qc.inspect_shot_composition(
        _plan(), {"character-lina": "lina-cutout.png"}
    )
    assert result["passed"] is True
    assert result["checked_placements"] == 1


def test_composition_qc_rejects_severe_frame_clipping(tmp_path, monkeypatch):
    _cutout(tmp_path)
    monkeypatch.setattr(
        shot_composition_qc,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    result = shot_composition_qc.inspect_shot_composition(
        _plan(x=1.0, scale=2.5), {"character-lina": "lina-cutout.png"}
    )
    assert result["passed"] is False
    assert any("severely clipped" in item for item in result["failures"])
