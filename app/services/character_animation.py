"""Render articulated 2D characters from independently animated transparent PNG layers."""
import math
import shutil
import subprocess
import uuid

from PIL import Image

from app.core.config import get_settings
from app.models.character_animation import LayeredCharacterRequest


WIDTH, HEIGHT = 1280, 720


def _sample_keyframes(keyframes, time_value):
    if time_value <= keyframes[0].time:
        frame = keyframes[0]
        return frame.x, frame.y, frame.rotation, frame.scale
    if time_value >= keyframes[-1].time:
        frame = keyframes[-1]
        return frame.x, frame.y, frame.rotation, frame.scale
    for left, right in zip(keyframes, keyframes[1:]):
        if left.time <= time_value <= right.time:
            ratio = (time_value - left.time) / (right.time - left.time)
            return tuple(
                getattr(left, field) + (getattr(right, field) - getattr(left, field)) * ratio
                for field in ("x", "y", "rotation", "scale")
            )
    raise ValueError("Could not interpolate layer keyframes.")


def _apply_motion_preset(layer, values, time_value):
    x, y, rotation, scale = values
    strength = layer.motion_strength
    if layer.motion_preset == "wave":
        rotation += math.sin(2 * math.pi * 1.5 * time_value) * 28 * strength
    elif layer.motion_preset == "walk":
        rotation += math.sin(2 * math.pi * 2.0 * time_value) * 22 * strength
        y += abs(math.sin(2 * math.pi * 2.0 * time_value)) * 5 * strength
    elif layer.motion_preset == "idle":
        y += math.sin(2 * math.pi * 0.8 * time_value) * 3 * strength
        rotation += math.sin(2 * math.pi * 0.8 * time_value) * 2 * strength
    return x, y, rotation, scale


def _compose_character_frame(layer_images, request, time_value):
    background = (255, 255, 255, 255) if request.background == "white" else (0, 0, 0, 255)
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), background)
    for layer, image in layer_images:
        x, y, rotation, scale = _apply_motion_preset(layer, _sample_keyframes(layer.keyframes, time_value), time_value)
        new_size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        transformed = image.resize(new_size, Image.Resampling.LANCZOS)
        pivot_x = layer.pivot_x * new_size[0]
        pivot_y = layer.pivot_y * new_size[1]
        if rotation:
            transformed = transformed.rotate(rotation, resample=Image.Resampling.BICUBIC, expand=True)
            angle = rotation * 3.141592653589793 / 180
            dx = pivot_x - new_size[0] / 2
            dy = pivot_y - new_size[1] / 2
            rotated_pivot_x = transformed.width / 2 + dx * math.cos(angle) + dy * math.sin(angle)
            rotated_pivot_y = transformed.height / 2 - dx * math.sin(angle) + dy * math.cos(angle)
        else:
            rotated_pivot_x, rotated_pivot_y = pivot_x, pivot_y
        target_x = WIDTH / 2 + x
        target_y = HEIGHT / 2 + y
        px = round(target_x - rotated_pivot_x)
        py = round(target_y - rotated_pivot_y)
        canvas.paste(transformed, (px, py), transformed)
    return canvas.convert("RGB")


def render_layered_character(request: LayeredCharacterRequest) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    asset_dir = (get_settings().media_dir / "assets").resolve()
    layer_images = []
    for layer in sorted(request.layers, key=lambda item: item.z_index):
        path = (asset_dir / layer.image_name).resolve()
        if path.parent != asset_dir or not path.is_file():
            raise ValueError(f"Layer image not found inside assets: {layer.image_name}")
        with Image.open(path) as source:
            image = source.convert("RGBA").copy()
        if image.width * image.height > 40_000_000:
            raise ValueError("Layer image exceeds the 40 megapixel safety limit.")
        layer_images.append((layer, image))

    frame_count = round(request.duration_seconds * request.fps)
    output_dir = get_settings().media_dir / "renders"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_name = f"character-{uuid.uuid4().hex[:12]}.mp4"
    output_path = output_dir / output_name
    command = [
        ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(request.fps),
        "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output_path),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        assert process.stdin is not None
        for index in range(frame_count):
            t = index / request.fps
            frame = _compose_character_frame(layer_images, request, t)
            process.stdin.write(frame.tobytes())
        process.stdin.close()
        stderr = process.stderr.read() if process.stderr else b""
        code = process.wait()
        if code:
            raise RuntimeError(f"FFmpeg character render failed: {stderr.decode(errors='replace')[-1200:]}")
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        if output_path.exists():
            output_path.unlink()
        raise
    return {
        "video_url": f"/media/renders/{output_name}",
        "duration_seconds": request.duration_seconds,
        "fps": request.fps,
        "frame_count": frame_count,
        "resolution": f"{WIDTH}x{HEIGHT}",
        "layer_count": len(layer_images),
        "audio_included": False,
        "motion_presets": sorted({layer.motion_preset for layer, _ in layer_images if layer.motion_preset != "none"}),
        "note": "Layer-based 2D transform animation with reusable motion presets. The transparent option is composited onto black for MP4 output. Facial rigging and lip-sync are not included.",
    }
