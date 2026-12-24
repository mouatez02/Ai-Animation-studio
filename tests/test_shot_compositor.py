from PIL import Image
import pytest

from app.models.shot_composition import ShotCompositionRequest
from app.services import shot_compositor


def test_load_asset_requires_transparency_for_character(tmp_path):
    Image.new("RGB", (20, 20), "red").save(tmp_path / "opaque.png")
    with pytest.raises(ValueError, match="transparent background"):
        shot_compositor._load_asset(tmp_path, "opaque.png", require_alpha=True)


def test_cover_fills_frame():
    image = Image.new("RGB", (100, 50), "blue")
    result = shot_compositor._cover(image, 80, 80)
    assert result.size == (80, 80)


def test_composition_request_rejects_unsafe_asset_names():
    with pytest.raises(ValueError, match="filenames"):
        ShotCompositionRequest(background_image="../outside.png")


def test_character_motion_is_deterministic():
    request = ShotCompositionRequest(
        background_image="background.png",
        characters=[{"image_name": "person.png", "motion": "walk"}],
    )
    item = request.characters[0]
    assert shot_compositor._character_motion(item, 0.5) == shot_compositor._character_motion(item, 0.5)


def test_face_overlay_cue_requires_valid_interval_and_shot_bounds():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ShotCompositionRequest(
            background_image="background.png",
            duration_seconds=3,
            face_cues=[{
                "image_name": "mouth-open.png",
                "start_time": 2,
                "end_time": 4,
            }],
        )


def test_face_overlay_is_composited_only_during_its_time_window():
    from app.models.shot_composition import ShotFaceOverlayCue

    background = Image.new("RGBA", (640, 360), "white")
    overlay = Image.new("RGBA", (10, 10), (255, 0, 0, 255))
    cue = ShotFaceOverlayCue(
        image_name="mouth-open.png",
        start_time=0.5,
        end_time=1.0,
        x=0,
        y=0,
    )
    request = ShotCompositionRequest(
        background_image="background.png",
        duration_seconds=2,
        width=640,
        height=360,
        face_cues=[cue],
    )
    before = shot_compositor._compose_frame(background, [], [(cue, overlay)], request, 0.25)
    active = shot_compositor._compose_frame(background, [], [(cue, overlay)], request, 0.75)
    assert before.getpixel((320, 180)) == (255, 255, 255)
    assert active.getpixel((320, 180)) == (255, 0, 0)



def test_face_overlay_scale_changes_composited_size():
    from app.models.shot_composition import ShotFaceOverlayCue

    background = Image.new("RGBA", (640, 360), "white")
    overlay = Image.new("RGBA", (10, 10), (255, 0, 0, 255))
    cue = ShotFaceOverlayCue(
        image_name="mouth-open.png",
        start_time=0,
        end_time=1,
        x=0,
        y=0,
        scale=2,
    )
    request = ShotCompositionRequest(
        background_image="background.png",
        duration_seconds=1,
        width=640,
        height=360,
        face_cues=[cue],
    )
    frame = shot_compositor._compose_frame(background, [], [(cue, overlay)], request, 0.5)
    assert frame.getpixel((329, 180)) == (255, 0, 0)
    assert frame.getpixel((331, 180)) == (255, 255, 255)


def test_timed_camera_cue_eases_from_center_and_holds_final_framing():
    from app.services.shot_compositor import _camera_transform

    request = ShotCompositionRequest(
        background_image="background.png",
        duration_seconds=4,
        camera_cues=[{
            "start_time": 1,
            "end_time": 3,
            "zoom": 1.2,
            "pan_x": 0.5,
            "pan_y": -0.25,
            "easing": "ease_in_out",
        }],
    )
    assert _camera_transform(request.camera_cues, 0.5) == (1, 0, 0)
    middle = _camera_transform(request.camera_cues, 2)
    assert middle == pytest.approx((1.1, 0.25, -0.125))
    assert _camera_transform(request.camera_cues, 3.5) == (1.2, 0.5, -0.25)


def test_timed_camera_cues_reject_overlaps_and_out_of_shot_timing():
    with pytest.raises(ValueError, match="cannot overlap"):
        ShotCompositionRequest(
            background_image="background.png",
            duration_seconds=4,
            camera_cues=[
                {"start_time": 0, "end_time": 2, "zoom": 1.1},
                {"start_time": 1.5, "end_time": 3, "zoom": 1.2},
            ],
        )
    with pytest.raises(ValueError, match="shot duration"):
        ShotCompositionRequest(
            background_image="background.png",
            duration_seconds=2,
            camera_cues=[{"start_time": 1, "end_time": 2.5, "zoom": 1.1}],
        )


def test_camera_transform_preserves_output_dimensions_and_moves_crop():
    canvas = Image.new("RGBA", (100, 60), "white")
    for x in range(5, 25):
        for y in range(20, 40):
            canvas.putpixel((x, y), (255, 0, 0, 255))
    centered = shot_compositor._apply_camera_transform(canvas, 1.5, 0, 0)
    shifted = shot_compositor._apply_camera_transform(canvas, 1.5, 1, 0)
    assert centered.size == shifted.size == (100, 60)
    assert centered.tobytes() != shifted.tobytes()



def test_prepared_frame_assets_are_pixel_equivalent_to_uncached_composition():
    background = Image.new("RGBA", (320, 180), (20, 40, 60, 255))
    character = Image.new("RGBA", (24, 36), (0, 0, 0, 0))
    for x in range(5, 20):
        for y in range(4, 32):
            character.putpixel((x, y), (220, 30, 40, 220))
    face = Image.new("RGBA", (12, 8), (0, 0, 0, 0))
    for x in range(2, 10):
        for y in range(2, 6):
            face.putpixel((x, y), (30, 180, 240, 190))

    request = ShotCompositionRequest(
        background_image="background.png",
        duration_seconds=2,
        width=640,
        height=360,
        characters=[{
            "image_name": "person.png",
            "x": -12,
            "y": 5,
            "scale": 1.4,
            "facing": "left",
            "motion": "walk",
            "motion_strength": 0.8,
        }],
        face_cues=[{
            "image_name": "mouth.png",
            "start_time": 0.25,
            "end_time": 1.5,
            "x": 8,
            "y": -4,
            "scale": 1.5,
        }],
        camera_cues=[{
            "start_time": 0,
            "end_time": 2,
            "zoom": 1.08,
            "pan_x": 0.2,
            "pan_y": -0.1,
        }],
    )
    character_images = [(request.characters[0], character)]
    face_images = [(request.face_cues[0], face)]
    prepared = shot_compositor._prepare_frame_assets(
        background, character_images, face_images, request
    )

    for time_value in (0.0, 0.5, 1.0, 1.75):
        uncached = shot_compositor._compose_frame(
            background, character_images, face_images, request, time_value
        )
        cached = shot_compositor._compose_frame(
            background, character_images, face_images, request, time_value,
            prepared_assets=prepared,
        )
        assert cached.tobytes() == uncached.tobytes()


def test_prepare_frame_assets_applies_static_resizing_once():
    background = Image.new("RGBA", (100, 60), "white")
    character = Image.new("RGBA", (20, 10), (255, 0, 0, 128))
    face = Image.new("RGBA", (8, 6), (0, 0, 255, 128))
    request = ShotCompositionRequest(
        background_image="background.png",
        duration_seconds=1,
        width=640,
        height=360,
        characters=[{"image_name": "person.png", "scale": 2}],
        face_cues=[{
            "image_name": "mouth.png",
            "start_time": 0,
            "end_time": 1,
            "scale": 1.5,
        }],
    )
    prepared = shot_compositor._prepare_frame_assets(
        background,
        [(request.characters[0], character)],
        [(request.face_cues[0], face)],
        request,
    )
    assert prepared[0].size == (640, 360)
    assert prepared[1][0][1].size == (40, 20)
    assert prepared[2][0][1].size == (12, 9)



def test_render_composed_shot_times_out_and_removes_partial_output(tmp_path, monkeypatch):
    render_dir = tmp_path / "renders"
    asset_dir = tmp_path / "assets"
    render_dir.mkdir()
    asset_dir.mkdir()
    Image.new("RGB", (64, 64), "blue").save(asset_dir / "background.png")
    monkeypatch.setattr(shot_compositor, "get_settings", lambda: type(
        "Settings", (), {"media_dir": tmp_path}
    )())
    monkeypatch.setattr(shot_compositor.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    class FakeProcess:
        def __init__(self, command, **kwargs):
            self.stdin = type("Input", (), {
                "write": lambda self, data: len(data),
                "close": lambda self: None,
            })()
            self.killed = False
            self.wait_calls = []

        def wait(self, timeout=None):
            self.wait_calls.append(timeout)
            if len(self.wait_calls) == 1:
                raise shot_compositor.subprocess.TimeoutExpired("ffmpeg", timeout)
            return -9

        def poll(self):
            return None if not self.killed else -9

        def kill(self):
            self.killed = True

    process = FakeProcess(None)
    monkeypatch.setattr(shot_compositor.subprocess, "Popen", lambda *args, **kwargs: process)

    request = ShotCompositionRequest(
        title="Timeout cleanup",
        background_image="background.png",
        duration_seconds=1,
        fps=12,
        width=640,
        height=360,
    )
    with pytest.raises(RuntimeError, match="timed out after 1200 seconds"):
        shot_compositor.render_composed_shot(request)

    assert process.wait_calls == [1200, None]
    assert process.killed is True
    assert list(render_dir.glob("shot-*.mp4")) == []



def test_render_composed_shot_watchdog_kills_process_during_blocked_stdin_write(
    tmp_path, monkeypatch
):
    render_dir = tmp_path / "renders"
    asset_dir = tmp_path / "assets"
    render_dir.mkdir()
    asset_dir.mkdir()
    Image.new("RGB", (64, 64), "blue").save(asset_dir / "background.png")
    monkeypatch.setattr(shot_compositor, "get_settings", lambda: type(
        "Settings", (), {"media_dir": tmp_path}
    )())
    monkeypatch.setattr(shot_compositor.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    timers = []

    class FakeTimer:
        def __init__(self, interval, callback):
            self.interval = interval
            self.callback = callback
            self.cancelled = False
            timers.append(self)

        def start(self):
            pass

        def cancel(self):
            self.cancelled = True

        def fire(self):
            self.callback()

    monkeypatch.setattr(shot_compositor.threading, "Timer", FakeTimer)

    from pathlib import Path

    class FakeProcess:
        def __init__(self, command, **kwargs):
            self.output_path = Path(command[-1])
            self.output_path.write_bytes(b"partial mp4")
            self.killed = False
            self.wait_calls = []

            class Input:
                def write(inner_self, data):
                    timers[0].fire()
                    raise BrokenPipeError("simulated blocked stdin closed by watchdog")

                def close(inner_self):
                    pass

            self.stdin = Input()

        def wait(self, timeout=None):
            self.wait_calls.append(timeout)
            return -9

        def poll(self):
            return -9 if self.killed else None

        def kill(self):
            self.killed = True

    instances = []

    def create_process(command, **kwargs):
        instance = FakeProcess(command, **kwargs)
        instances.append(instance)
        return instance

    monkeypatch.setattr(shot_compositor.subprocess, "Popen", create_process)
    request = ShotCompositionRequest(
        title="Watchdog blocked stdin",
        background_image="background.png",
        duration_seconds=1,
        fps=12,
        width=640,
        height=360,
    )

    with pytest.raises(RuntimeError, match="timed out after 1200 seconds"):
        shot_compositor.render_composed_shot(request)

    assert len(instances) == 1
    assert instances[0].killed is True
    assert instances[0].wait_calls == [None]
    assert timers[0].interval == shot_compositor.SHOT_RENDER_TIMEOUT_SECONDS
    assert timers[0].cancelled is True
    assert list(render_dir.glob("shot-*.mp4")) == []


def test_render_composed_shot_reaps_ffmpeg_on_base_exception(tmp_path, monkeypatch):
    render_dir = tmp_path / "renders"
    asset_dir = tmp_path / "assets"
    render_dir.mkdir()
    asset_dir.mkdir()
    Image.new("RGB", (64, 64), "blue").save(asset_dir / "background.png")
    monkeypatch.setattr(shot_compositor, "get_settings", lambda: type(
        "Settings", (), {"media_dir": tmp_path}
    )())
    monkeypatch.setattr(shot_compositor.shutil, "which", lambda _: "/usr/bin/ffmpeg")

    class FakeProcess:
        def __init__(self, command, **kwargs):
            from pathlib import Path
            self.output_path = Path(command[-1])
            self.output_path.write_bytes(b"partial mp4")
            self.stdin = type("Input", (), {
                "write": lambda self, data: len(data),
                "close": lambda self: None,
            })()
            self.killed = False
            self.wait_calls = []

        def poll(self):
            return -9 if self.killed else None

        def kill(self):
            self.killed = True

        def wait(self, timeout=None):
            self.wait_calls.append(timeout)
            return -9

    process = FakeProcess.__new__(FakeProcess)
    instances = []

    def create_process(command, **kwargs):
        instance = FakeProcess(command, **kwargs)
        instances.append(instance)
        return instance

    monkeypatch.setattr(shot_compositor.subprocess, "Popen", create_process)
    monkeypatch.setattr(
        shot_compositor,
        "_compose_frame",
        lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    request = ShotCompositionRequest(
        title="Base exception cleanup",
        background_image="background.png",
        duration_seconds=1,
        fps=12,
        width=640,
        height=360,
    )

    with pytest.raises(KeyboardInterrupt):
        shot_compositor.render_composed_shot(request)

    assert len(instances) == 1
    assert instances[0].killed is True
    assert instances[0].wait_calls == [None]
    assert list(render_dir.glob("shot-*.mp4")) == []
