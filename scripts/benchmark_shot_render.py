"""Reproducible local benchmark for the composed-shot render path.

The benchmark uses synthetic local assets and the real FFmpeg-backed renderer.
It does not call external image, speech, or LLM providers.
"""
import argparse
import json
import os
import platform
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image

from app.core.config import get_settings
from app.models.shot_composition import ShotCharacterPlacement, ShotCompositionRequest
from app.services.shot_compositor import render_composed_shot


def _arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--duration", type=float, default=1.0)
    parser.add_argument("--iterations", type=int, default=1)
    parser.add_argument("--warmup", type=int, default=0)
    parser.add_argument("--characters", type=int, default=1)
    return parser.parse_args()


def _run(args):
    if args.iterations < 1 or args.warmup < 0 or not 0 <= args.characters <= 12:
        raise SystemExit("iterations must be >= 1, warmup >= 0, characters in [0, 12]")
    if args.width < 640 or args.height < 360 or args.width % 2 or args.height % 2:
        raise SystemExit("width/height must be even and at least 640x360")
    if not 12 <= args.fps <= 60 or not 1 <= args.duration <= 30:
        raise SystemExit("fps must be in [12, 60] and duration in [1, 30]")

    previous_media_dir = os.environ.get("MEDIA_DIR")
    durations = []
    sizes = []
    try:
        with tempfile.TemporaryDirectory(prefix="ai-animation-benchmark-") as temp:
            media_dir = Path(temp)
            asset_dir = media_dir / "assets"
            asset_dir.mkdir()
            Image.new("RGB", (args.width, args.height), "#607080").save(
                asset_dir / "benchmark-background.png"
            )
            character = Image.new("RGBA", (480, 720), (0, 0, 0, 0))
            for y in range(80, 700):
                for x in range(80, 400):
                    if ((x - 240) / 160) ** 2 + ((y - 390) / 310) ** 2 <= 1:
                        character.putpixel((x, y), (230, 180, 120, 255))
            if args.characters:
                character.save(asset_dir / "benchmark-character.png")

            os.environ["MEDIA_DIR"] = str(media_dir)
            get_settings.cache_clear()
            request = ShotCompositionRequest(
                title="Synthetic shot-render benchmark",
                background_image="benchmark-background.png",
                characters=[
                    ShotCharacterPlacement(
                        image_name="benchmark-character.png",
                        x=(index - (args.characters - 1) / 2) * 260,
                        scale=0.8,
                        motion="idle",
                    )
                    for index in range(args.characters)
                ],
                duration_seconds=args.duration,
                fps=args.fps,
                width=args.width,
                height=args.height,
            )
            for index in range(args.warmup + args.iterations):
                started = time.perf_counter()
                result = render_composed_shot(request)
                elapsed = time.perf_counter() - started
                output = media_dir / result["video_url"].removeprefix("/media/")
                output_size = output.stat().st_size
                output.unlink()
                if index >= args.warmup:
                    durations.append(elapsed)
                    sizes.append(output_size)
    finally:
        if previous_media_dir is None:
            os.environ.pop("MEDIA_DIR", None)
        else:
            os.environ["MEDIA_DIR"] = previous_media_dir
        get_settings.cache_clear()

    frames = round(args.duration * args.fps)
    median_seconds = statistics.median(durations)
    report = {
        "benchmark": "shot_compositor_real_ffmpeg",
        "resolution": f"{args.width}x{args.height}",
        "fps_requested": args.fps,
        "duration_seconds": args.duration,
        "frames_per_iteration": frames,
        "characters": args.characters,
        "warmup_iterations": args.warmup,
        "measured_iterations": args.iterations,
        "elapsed_seconds": [round(value, 3) for value in durations],
        "median_elapsed_seconds": round(median_seconds, 3),
        "median_rendered_fps": round(frames / median_seconds, 2),
        "median_realtime_factor": round(args.duration / median_seconds, 3),
        "output_bytes": sizes,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or "not reported",
    }
    ffmpeg = subprocess.run(
        ["ffmpeg", "-version"], capture_output=True, text=True, check=False
    )
    report["ffmpeg_version"] = (
        ffmpeg.stdout.splitlines()[0] if ffmpeg.stdout else "unavailable"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    _run(_arguments())
