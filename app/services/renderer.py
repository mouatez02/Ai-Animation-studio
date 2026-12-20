import math
import shutil
import subprocess
import uuid

from PIL import Image, ImageDraw, ImageFont

from app.core.config import get_settings
from app.models.schemas import AnimationSpec


def font(size):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def draw_frame(spec, index, local, count):
    scene = spec.scenes[index]
    im = Image.new("RGB", (spec.width, spec.height), scene.background)
    d = ImageDraw.Draw(im)
    w, h = im.size
    floor = int(h * .79)
    d.rectangle((0, floor, w, h), fill="#CBB69A")
    d.line((0, floor, w, floor), fill="#927D65", width=4)
    cx = int(w * scene.character.x)
    bob = int(9 * abs(math.sin(local / max(count, 1) * math.tau)))
    hy = int(h * .42) - bob
    radius = int(w * .105)
    top, bottom = hy + radius, int(h * .68) - bob
    d.ellipse((cx - 90, floor - 12, cx + 90, floor + 10), fill="#A9947C")
    d.line((cx - 20, bottom - 4, cx - 48, floor - 8), fill="#303B4A", width=13)
    d.line((cx + 20, bottom - 4, cx + 48, floor - 8), fill="#303B4A", width=13)
    d.rounded_rectangle((cx - 48, top, cx + 48, bottom), radius=24, fill=scene.character.shirt_color)
    d.line((cx - 40, top + 25, cx - 92, top + 95), fill="#303B4A", width=10)
    d.line((cx + 40, top + 25, cx + 92, top + 95), fill="#303B4A", width=10)
    d.ellipse((cx - radius, hy - radius, cx + radius, hy + radius),
              fill="#FFFDF8", outline="#303B4A", width=5)
    d.ellipse((cx - 27, hy - 5, cx - 17, hy + 8), fill="#202833")
    d.ellipse((cx + 17, hy - 5, cx + 27, hy + 8), fill="#202833")
    if scene.character.emotion == "surprised":
        d.ellipse((cx - 9, hy + 22, cx + 9, hy + 44), outline="#202833", width=4)
    else:
        d.arc((cx - 20, hy + 12, cx + 20, hy + 45), 5, 175, fill="#202833", width=4)
    if scene.caption:
        f = font(max(20, w // 26))
        tw = d.textbbox((0, 0), scene.caption, font=f)[2]
        x, y = max(12, (w - tw) // 2), int(h * .11)
        d.rounded_rectangle((x - 15, y - 12, min(w - 12, x + tw + 15), y + 55),
                            radius=15, fill="white")
        d.text((x, y), scene.caption, font=f, fill="#243447")
    return im


def _make_voice_track(spec, folder):
    cfg = get_settings()
    if not cfg.piper_voice_model:
        return None
    piper = shutil.which(cfg.piper_executable)
    if not piper:
        raise RuntimeError("Piper is configured but its executable was not found on PATH.")
    offsets = []
    elapsed = 0
    scene_duration = spec.duration_seconds / len(spec.scenes)
    wavs = []
    for index, scene in enumerate(spec.scenes):
        if scene.narration.strip():
            wav = folder / f"voice-{index}.wav"
            result = subprocess.run(
                [piper, "--model", cfg.piper_voice_model, "--output_file", str(wav)],
                input=scene.narration.strip(), text=True, capture_output=True, timeout=120,
            )
            if result.returncode:
                raise RuntimeError(f"Piper voice generation failed: {result.stderr[-800:]}")
            offsets.append(elapsed)
            wavs.append(wav)
        elapsed += scene_duration
    if not wavs:
        return None
    return wavs, offsets


def render_video(spec: AnimationSpec):
    cfg = get_settings()
    cfg.media_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is missing. Install it and add it to PATH.")
    job = uuid.uuid4().hex[:10]
    folder = cfg.media_dir / f".render-{job}"
    folder.mkdir()
    output = cfg.media_dir / f"{job}.mp4"
    silent = folder / "silent.mp4"
    total = spec.duration_seconds * spec.fps
    try:
        done = 0
        for i in range(len(spec.scenes)):
            count = total // len(spec.scenes) if i < len(spec.scenes) - 1 else total - done
            for j in range(count):
                draw_frame(spec, i, j, count).save(folder / f"frame-{done:06d}.png")
                done += 1
        subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(spec.fps),
             "-i", str(folder / "frame-%06d.png"), "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-an", str(silent)],
            check=True, capture_output=True, text=True, timeout=300,
        )
        voice = _make_voice_track(spec, folder)
        if voice is None:
            shutil.move(str(silent), str(output))
        else:
            wavs, offsets = voice
            inputs = []
            for wav in wavs:
                inputs.extend(["-i", str(wav)])
            filters = []
            labels = []
            for i, offset in enumerate(offsets):
                label = f"a{i}"
                delay = int(offset * 1000)
                filters.append(f"[{i}:a]adelay={delay}|{delay}[{label}]")
                labels.append(f"[{label}]")
            filters.append("".join(labels) +
                           f"amix=inputs={len(labels)}:duration=longest,apad,atrim=duration={spec.duration_seconds}[mix]")
            subprocess.run(
                [ffmpeg, "-y", "-loglevel", "error", "-i", str(silent), *inputs,
                 "-filter_complex", ";".join(filters), "-map", "0:v:0", "-map", "[mix]",
                 "-c:v", "copy", "-c:a", "aac", "-shortest", "-t", str(spec.duration_seconds),
                 "-movflags", "+faststart", str(output)],
                check=True, capture_output=True, text=True, timeout=300,
            )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"Media rendering failed: {exc.stderr[-1000:]}") from exc
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return output
