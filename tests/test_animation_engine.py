from pathlib import Path

import pytest

from app.services.animation_engine import render_image_motion


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"image_name": "../outside.png"}, "filename inside"),
        ({"image_name": "scene.png", "duration_seconds": 0}, "between 1 and 30"),
        ({"image_name": "scene.png", "duration_seconds": 31}, "between 1 and 30"),
        ({"image_name": "scene.png", "fps": 11}, "between 12 and 30"),
        ({"image_name": "scene.png", "fps": 61}, "between 12 and 60"),
        ({"image_name": "scene.png", "motion": "rotate"}, "Unsupported motion"),
    ],
)
def test_render_image_motion_rejects_invalid_input(kwargs, message):
    with pytest.raises(ValueError, match=message):
        render_image_motion(**kwargs)


def test_render_image_motion_removes_partial_output_after_ffmpeg_failure(tmp_path, monkeypatch):
    from io import BytesIO
    from types import SimpleNamespace

    from PIL import Image

    from app.services import animation_engine

    assets = tmp_path / "assets"
    assets.mkdir()
    Image.new("RGB", (16, 16), "red").save(assets / "scene.png")
    renders = tmp_path / "renders"
    monkeypatch.setattr(
        animation_engine,
        "get_settings",
        lambda: SimpleNamespace(media_dir=tmp_path),
    )
    monkeypatch.setattr(animation_engine.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    class FailedProcess:
        def __init__(self, command, **kwargs):
            self.output_path = command[-1]
            self.stdin = BytesIO()
            self.stderr = BytesIO(b"simulated encoder failure")
            self.returncode = 1
            Path(self.output_path).write_bytes(b"partial-mp4")

        def poll(self):
            return self.returncode

        def wait(self):
            return self.returncode

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr(animation_engine.subprocess, "Popen", FailedProcess)

    with pytest.raises(RuntimeError, match="FFmpeg render failed"):
        render_image_motion("scene.png", duration_seconds=1, fps=12)

    assert renders.is_dir()
    assert list(renders.iterdir()) == []


def test_render_image_motion_accepts_60_fps_input(monkeypatch):
    from app.services import animation_engine

    monkeypatch.setattr(animation_engine.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="FFmpeg was not found"):
        render_image_motion("scene.png", duration_seconds=1, fps=60)
