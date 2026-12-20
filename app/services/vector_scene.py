"""Render declarative vector scenes into silent MP4 using Pillow and FFmpeg."""
import math
import shutil
import subprocess
import uuid

from PIL import Image, ImageDraw

from app.core.config import get_settings
from app.models.vector_scene import VectorSceneRequest, VectorObject


def _rgb(value: str) -> tuple[int, int, int]:
    return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))


def _motion(obj: VectorObject, t: float) -> tuple[float, float, float, float]:
    x, y, rotation, scale = obj.x, obj.y, obj.rotation, 1.0
    strength = obj.motion_strength
    if obj.motion == "float":
        y += math.sin(t * 2 * math.pi * 0.7) * 12 * strength
    elif obj.motion == "walk_bob":
        y += abs(math.sin(t * 2 * math.pi * 2.0)) * 7 * strength
        rotation += math.sin(t * 2 * math.pi * 2.0) * 4 * strength
    elif obj.motion == "sway":
        rotation += math.sin(t * 2 * math.pi * 0.8) * 12 * strength
    elif obj.motion == "pulse":
        scale += (math.sin(t * 2 * math.pi * 1.2) * 0.06 * strength)
    return x, y, rotation, scale


def _draw_object(canvas: Image.Image, obj: VectorObject, t: float) -> None:
    x, y, rotation, scale = _motion(obj, t)
    w, h = obj.width * scale, obj.height * scale
    pad = max(8, round(max(w, h) * 0.2))
    layer = Image.new("RGBA", (max(2, round(w + pad * 2)), max(2, round(h + pad * 2))), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    box = (pad, pad, pad + w, pad + h)
    fill = _rgb(obj.fill)
    outline = _rgb(obj.stroke) if obj.stroke else None
    sw = max(1, round(obj.stroke_width)) if outline else 0
    if obj.kind == "ellipse":
        draw.ellipse(box, fill=fill, outline=outline, width=sw)
    elif obj.kind == "rectangle":
        draw.rectangle(box, fill=fill, outline=outline, width=sw)
    elif obj.kind == "rounded_rectangle":
        draw.rounded_rectangle(box, radius=min(round(obj.radius), round(min(w, h) / 2)), fill=fill, outline=outline, width=sw)
    elif obj.kind in {"polygon", "line"}:
        pts = [(pad + px * scale, pad + py * scale) for px, py in obj.points]
        if obj.kind == "polygon":
            draw.polygon(pts, fill=fill)
            if outline:
                draw.line(pts + [pts[0]], fill=outline, width=sw, joint="curve")
        else:
            draw.line(pts, fill=outline or fill, width=max(1, sw), joint="curve")
    if rotation:
        layer = layer.rotate(rotation, resample=Image.Resampling.BICUBIC, expand=True)
    px = round(x + w / 2 - layer.width / 2)
    py = round(y + h / 2 - layer.height / 2)
    canvas.alpha_composite(layer, (px, py))


def render_vector_scene(request: VectorSceneRequest) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")
    frame_count = round(request.duration_seconds * request.fps)
    output_dir = get_settings().media_dir / "renders"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_name = f"vector-scene-{uuid.uuid4().hex[:12]}.mp4"
    output_path = output_dir / output_name
    command = [
        ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{request.width}x{request.height}", "-r", str(request.fps),
        "-i", "-", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        assert process.stdin is not None
        for index in range(frame_count):
            t = index / request.fps
            canvas = Image.new("RGBA", (request.width, request.height), _rgb(request.background) + (255,))
            for obj in request.objects:
                _draw_object(canvas, obj, t)
            process.stdin.write(canvas.convert("RGB").tobytes())
        process.stdin.close()
        stderr = process.stderr.read() if process.stderr else b""
        code = process.wait()
        if code:
            raise RuntimeError(f"FFmpeg vector scene render failed: {stderr.decode(errors='replace')[-1200:]}")
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        output_path.unlink(missing_ok=True)
        raise
    return {
        "title": request.title,
        "video_url": f"/media/renders/{output_name}",
        "duration_seconds": request.duration_seconds,
        "fps": request.fps,
        "frame_count": frame_count,
        "resolution": f"{request.width}x{request.height}",
        "object_count": len(request.objects),
        "audio_included": False,
    }
