"""Deterministic 2D still-image motion and MP4 rendering using Pillow + FFmpeg."""
from pathlib import Path
import shutil
import subprocess
import uuid

from PIL import Image, ImageOps

from app.core.config import get_settings


def render_image_motion(
    image_name: str,
    duration_seconds: float = 5,
    fps: int = 30,
    motion: str = "slow_zoom",
) -> dict:
    if not image_name or Path(image_name).name != image_name:
        raise ValueError("image_name must be a filename inside the assets directory.")
    if not 1 <= duration_seconds <= 30:
        raise ValueError("duration_seconds must be between 1 and 30.")
    if not 12 <= fps <= 60:
        raise ValueError("fps must be between 12 and 60.")
    if motion not in {"slow_zoom", "pan_left", "pan_right", "ken_burns"}:
        raise ValueError("Unsupported motion preset.")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    asset_dir = get_settings().media_dir / "assets"
    source_path = (asset_dir / image_name).resolve()
    if source_path.parent != asset_dir.resolve() or not source_path.is_file():
        raise ValueError("The requested image asset does not exist.")

    with Image.open(source_path) as source:
        base = ImageOps.exif_transpose(source).convert("RGB")
    width, height = base.size
    # Render at the vertical short-form default canvas with cover scaling.
    out_w, out_h = 1080, 1920
    scale = max(out_w / width, out_h / height)
    base = base.resize((round(width * scale), round(height * scale)), Image.Resampling.LANCZOS)
    bw, bh = base.size
    frames = max(1, round(duration_seconds * fps))
    output_dir = get_settings().media_dir / "renders"
    output_dir.mkdir(parents=True, exist_ok=True)
    # Every render gets a unique output path so reruns never overwrite prior work.
    output_name = f"motion-{source_path.stem}-{uuid.uuid4().hex[:12]}.mp4"
    output_path = output_dir / output_name

    command = [
        ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{out_w}x{out_h}", "-r", str(fps),
        "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output_path),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        assert process.stdin is not None
        for index in range(frames):
            progress = index / max(frames - 1, 1)
            zoom = 1.0 + 0.10 * progress if motion in {"slow_zoom", "ken_burns"} else 1.0
            # A zoom-in must crop a smaller source region, then scale it up.
            # Keeping the crop at output size would silently produce no zoom.
            crop_w = max(2, round(out_w / zoom))
            crop_h = max(2, round(out_h / zoom))
            max_x, max_y = max(0, bw - crop_w), max(0, bh - crop_h)
            if motion == "pan_left":
                x = round(max_x * (1 - progress))
            elif motion == "pan_right":
                x = round(max_x * progress)
            else:
                x = round(max_x / 2)
            y = round(max_y / 2)
            frame = base.crop((x, y, x + crop_w, y + crop_h)).resize((out_w, out_h), Image.Resampling.LANCZOS)
            process.stdin.write(frame.tobytes())
        process.stdin.close()
        stderr = process.stderr.read() if process.stderr else b""
        code = process.wait()
        if code != 0:
            raise RuntimeError(f"FFmpeg render failed: {stderr.decode(errors='replace')[-1200:]}")
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        output_path.unlink(missing_ok=True)
        raise
    return {
        "video_url": f"/media/renders/{output_name}",
        "duration_seconds": duration_seconds,
        "fps": fps,
        "frame_count": frames,
        "motion": motion,
        "resolution": f"{out_w}x{out_h}",
        "audio_included": False,
        "note": "Still-image camera motion rendered. This is not character skeletal animation.",
    }
