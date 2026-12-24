"""Render one composed shot from a background and transparent character cutouts."""
import math
import re
import shutil
import subprocess
import tempfile
import threading
import uuid

from PIL import Image

from app.core.config import get_settings
from app.models.shot_composition import ShotCompositionRequest

MAX_PIXELS = 40_000_000
SHOT_RENDER_TIMEOUT_SECONDS = 1200


def _load_asset(asset_dir, name, require_alpha=False):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.(png|jpg|jpeg|webp)", name, re.IGNORECASE):
        raise ValueError("Asset names must be supported image filenames.")
    path = (asset_dir / name).resolve()
    if path.parent != asset_dir or not path.is_file():
        raise ValueError(f"Asset not found inside media/assets: {name}")
    with Image.open(path) as source:
        if source.width * source.height > MAX_PIXELS:
            raise ValueError(f"Asset exceeds the 40 megapixel safety limit: {name}")
        source.load()
        image = source.convert("RGBA").copy()
    if require_alpha and image.getchannel("A").getextrema() == (255, 255):
        raise ValueError(f"Character asset must have transparent background: {name}. Run /episodes/assets/remove-background first.")
    return image


def _cover(image, width, height):
    ratio = max(width / image.width, height / image.height)
    size = (max(width, round(image.width * ratio)), max(height, round(image.height * ratio)))
    resized = image.resize(size, Image.Resampling.LANCZOS)
    left = (resized.width - width) // 2
    top = (resized.height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def _character_motion(item, t):
    x, y, rotation = item.x, item.y, 0.0
    strength = item.motion_strength
    if item.motion == "idle":
        y += math.sin(2 * math.pi * 0.8 * t) * 4 * strength
        rotation += math.sin(2 * math.pi * 0.8 * t) * 1.5 * strength
    elif item.motion == "walk":
        y -= abs(math.sin(2 * math.pi * 2 * t)) * 7 * strength
        rotation = math.sin(2 * math.pi * 2 * t) * 4 * strength
    elif item.motion == "wave":
        rotation = math.sin(2 * math.pi * 1.5 * t) * 8 * strength
    return x, y, rotation



def _camera_transform(camera_cues, time_value):
    """Resolve eased camera zoom/pan, holding the last framing between cues."""
    zoom, pan_x, pan_y = 1.0, 0.0, 0.0
    for cue in camera_cues:
        if time_value < cue.start_time:
            break
        start_zoom, start_x, start_y = zoom, pan_x, pan_y
        if time_value >= cue.end_time:
            zoom, pan_x, pan_y = cue.zoom, cue.pan_x, cue.pan_y
            continue
        progress = (time_value - cue.start_time) / (cue.end_time - cue.start_time)
        if cue.easing == "ease_in_out":
            progress = progress * progress * (3 - 2 * progress)
        return (
            start_zoom + (cue.zoom - start_zoom) * progress,
            start_x + (cue.pan_x - start_x) * progress,
            start_y + (cue.pan_y - start_y) * progress,
        )
    return zoom, pan_x, pan_y


def _apply_camera_transform(canvas, zoom, pan_x, pan_y):
    """Apply a virtual-camera crop while keeping output dimensions unchanged."""
    width, height = canvas.size
    scaled_width = max(width, round(width * zoom))
    scaled_height = max(height, round(height * zoom))
    if (scaled_width, scaled_height) == (width, height):
        return canvas
    scaled = canvas.resize((scaled_width, scaled_height), Image.Resampling.LANCZOS)
    excess_x, excess_y = scaled_width - width, scaled_height - height
    left = round(excess_x * (0.5 + 0.5 * pan_x))
    top = round(excess_y * (0.5 + 0.5 * pan_y))
    return scaled.crop((left, top, left + width, top + height))


def _prepare_frame_assets(background, character_images, face_images, request):
    """Precompute image transforms that remain constant for every frame."""
    canvas_background = _cover(background, request.width, request.height).convert("RGBA")
    prepared_characters = []
    for item, image in character_images:
        size = (
            max(1, round(image.width * item.scale)),
            max(1, round(image.height * item.scale)),
        )
        character = image.resize(size, Image.Resampling.LANCZOS)
        if item.facing == "left":
            character = character.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        prepared_characters.append((item, character))

    prepared_faces = []
    for cue, overlay in face_images:
        size = (
            max(1, round(overlay.width * cue.scale)),
            max(1, round(overlay.height * cue.scale)),
        )
        face = overlay if size == overlay.size else overlay.resize(
            size, Image.Resampling.LANCZOS
        )
        prepared_faces.append((cue, face))
    return canvas_background, prepared_characters, prepared_faces


def _compose_frame(background, character_images, face_images, request, t, prepared_assets=None):
    width, height = request.width, request.height
    if prepared_assets is None:
        canvas = _cover(background, width, height).convert("RGBA")
    else:
        canvas = prepared_assets[0].copy()
        character_images = prepared_assets[1]
        face_images = prepared_assets[2]
    for item, image in character_images:
        x, y, rotation = _character_motion(item, t)
        if prepared_assets is None:
            new_size = (max(1, round(image.width * item.scale)), max(1, round(image.height * item.scale)))
            character = image.resize(new_size, Image.Resampling.LANCZOS)
            if item.facing == "left":
                character = character.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        else:
            character = image
        if rotation:
            character = character.rotate(rotation, resample=Image.Resampling.BICUBIC, expand=True)
        px = round(width / 2 + x - character.width / 2)
        py = round(height / 2 + y - character.height / 2)
        canvas.alpha_composite(character, (px, py))

    for cue, overlay in face_images:
        if cue.start_time <= t < cue.end_time:
            if prepared_assets is None:
                overlay_size = (
                    max(1, round(overlay.width * cue.scale)),
                    max(1, round(overlay.height * cue.scale)),
                )
                face = overlay if overlay_size == overlay.size else overlay.resize(
                    overlay_size, Image.Resampling.LANCZOS
                )
            else:
                face = overlay
            px = round(width / 2 + cue.x - face.width / 2)
            py = round(height / 2 + cue.y - face.height / 2)
            canvas.alpha_composite(face, (px, py))

    if request.camera_cues:
        zoom, pan_x, pan_y = _camera_transform(request.camera_cues, t)
        canvas = _apply_camera_transform(canvas, zoom, pan_x, pan_y)
    elif request.camera_motion != "none":
        progress = t / max(request.duration_seconds, 0.001)
        zoom = 1.0 + (0.07 * progress if request.camera_motion == "slow_zoom" else 0.025 * progress)
        if request.camera_motion == "pan_left":
            pan_x = 2 * progress - 1
        elif request.camera_motion == "pan_right":
            pan_x = 1 - 2 * progress
        else:
            pan_x = 0
        canvas = _apply_camera_transform(canvas, zoom, pan_x, 0)
    return canvas.convert("RGB")


def render_composed_shot(request: ShotCompositionRequest) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    asset_dir = (get_settings().media_dir / "assets").resolve()
    background = _load_asset(asset_dir, request.background_image)
    character_images = []
    for item in sorted(request.characters, key=lambda value: value.z_index):
        character_images.append((item, _load_asset(asset_dir, item.image_name, require_alpha=True)))

    face_images = [
        (cue, _load_asset(asset_dir, cue.image_name, require_alpha=True))
        for cue in sorted(request.face_cues, key=lambda value: value.z_index)
    ]

    frame_count = round(request.duration_seconds * request.fps)
    output_dir = get_settings().media_dir / "renders"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_name = f"shot-{uuid.uuid4().hex[:12]}.mp4"
    output_path = output_dir / output_name
    command = [
        ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{request.width}x{request.height}", "-r", str(request.fps),
        "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output_path),
    ]
    prepared_assets = _prepare_frame_assets(background, character_images, face_images, request)
    with tempfile.TemporaryFile() as stderr_file:
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
        )
        timed_out = threading.Event()

        def terminate_on_timeout():
            timed_out.set()
            if process.poll() is None:
                process.kill()

        watchdog = threading.Timer(SHOT_RENDER_TIMEOUT_SECONDS, terminate_on_timeout)
        watchdog.daemon = True
        watchdog.start()
        try:
            assert process.stdin is not None
            for index in range(frame_count):
                frame = _compose_frame(
                    background, character_images, face_images, request,
                    index / request.fps, prepared_assets=prepared_assets,
                )
                process.stdin.write(frame.tobytes())
            process.stdin.close()
            code = process.wait(timeout=SHOT_RENDER_TIMEOUT_SECONDS)
            if timed_out.is_set():
                raise RuntimeError(
                    f"FFmpeg shot composition timed out after {SHOT_RENDER_TIMEOUT_SECONDS} seconds."
                )
            stderr_file.seek(0)
            stderr = stderr_file.read()
            if code:
                raise RuntimeError(
                    f"FFmpeg shot composition failed: {stderr.decode(errors='replace')[-1200:]}"
                )
        except subprocess.TimeoutExpired as exc:
            if process.poll() is None:
                process.kill()
            process.wait()
            output_path.unlink(missing_ok=True)
            raise RuntimeError(
                f"FFmpeg shot composition timed out after {SHOT_RENDER_TIMEOUT_SECONDS} seconds."
            ) from exc
        except BaseException as exc:
            # Cancellation and other BaseException paths must not orphan FFmpeg
            # or leave a partial output behind.
            if process.poll() is None:
                process.kill()
            process.wait()
            output_path.unlink(missing_ok=True)
            if timed_out.is_set():
                raise RuntimeError(
                    f"FFmpeg shot composition timed out after {SHOT_RENDER_TIMEOUT_SECONDS} seconds."
                ) from exc
            raise
        finally:
            watchdog.cancel()

    return {
        "title": request.title,
        "video_url": f"/media/renders/{output_name}",
        "duration_seconds": request.duration_seconds,
        "fps": request.fps,
        "frame_count": frame_count,
        "resolution": f"{request.width}x{request.height}",
        "character_count": len(character_images),
        "camera_motion": request.camera_motion,
        "audio_included": False,
    }
