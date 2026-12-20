from types import SimpleNamespace

from PIL import Image

from app.models.production import EpisodePlan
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


def _configure(tmp_path, monkeypatch):
    monkeypatch.setattr(
        shot_composition_qc,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )


def test_composition_qc_accepts_character_inside_frame(tmp_path, monkeypatch):
    _cutout(tmp_path)
    _configure(tmp_path, monkeypatch)
    result = shot_composition_qc.inspect_shot_composition(
        _plan(), {"character-lina": "lina-cutout.png"}
    )
    assert result["passed"] is True
    assert result["checked_placements"] == 1


def test_composition_qc_rejects_severe_frame_clipping(tmp_path, monkeypatch):
    _cutout(tmp_path)
    _configure(tmp_path, monkeypatch)
    result = shot_composition_qc.inspect_shot_composition(
        _plan(x=1.0, scale=2.5), {"character-lina": "lina-cutout.png"}
    )
    assert result["passed"] is False
    assert any("severely clipped" in item for item in result["failures"])


def test_composition_qc_fails_when_required_cutout_is_missing(tmp_path, monkeypatch):
    _cutout(tmp_path)
    _configure(tmp_path, monkeypatch)
    result = shot_composition_qc.inspect_shot_composition(_plan(), {})
    assert result["passed"] is False
    assert result["checked_placements"] == 0
    assert any("cutout is missing" in item for item in result["failures"])


def test_composition_qc_fails_when_cutout_file_is_missing(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    _configure(tmp_path, monkeypatch)
    result = shot_composition_qc.inspect_shot_composition(
        _plan(), {"character-lina": "missing.png"}
    )
    assert result["passed"] is False
    assert any("file is missing" in item for item in result["failures"])


def test_composition_qc_fails_for_unreadable_or_transparent_cutout(tmp_path, monkeypatch):
    folder = tmp_path / "assets"
    folder.mkdir()
    (folder / "broken.png").write_bytes(b"not an image")
    Image.new("RGBA", (200, 200), (0, 0, 0, 0)).save(folder / "empty.png")
    _configure(tmp_path, monkeypatch)

    broken = shot_composition_qc.inspect_shot_composition(
        _plan(), {"character-lina": "broken.png"}
    )
    assert broken["passed"] is False
    assert any("not a readable image" in item for item in broken["failures"])

    empty = shot_composition_qc.inspect_shot_composition(
        _plan(), {"character-lina": "empty.png"}
    )
    assert empty["passed"] is False
    assert any("fully transparent" in item for item in empty["failures"])


def test_composition_qc_rejects_windows_style_cutout_path(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    result = shot_composition_qc.inspect_shot_composition(
        _plan(), {"character-lina": r"..\\outside.png"}
    )
    assert result["passed"] is False
    assert any("unsafe character cutout filename" in item for item in result["failures"])
