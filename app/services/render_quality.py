"""Probe rendered episode files and report objective delivery checks."""
import json
import shutil
import subprocess

from PIL import Image, ImageStat

from app.core.config import get_settings
from app.models.render_quality import RenderQualityRequest


def _sample_black_frames(ffmpeg: str, video_path, sample_fps: float, threshold: int) -> tuple[int, int]:
    width, height = 64, 36
    command = [
        ffmpeg, "-v", "error", "-i", str(video_path), "-vf",
        f"fps={sample_fps},scale={width}:{height}:flags=area",
        "-frames:v", "120", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    result = subprocess.run(command, capture_output=True, check=False)
    if result.returncode != 0:
        message = result.stderr.decode(errors="replace")[-1000:]
        raise RuntimeError(f"FFmpeg could not sample video frames: {message}")
    frame_size = width * height * 3
    if len(result.stdout) % frame_size:
        raise RuntimeError("FFmpeg returned incomplete sampled frame data.")
    frame_count = len(result.stdout) // frame_size
    black_count = 0
    for index in range(frame_count):
        start = index * frame_size
        frame = Image.frombytes("RGB", (width, height), result.stdout[start:start + frame_size])
        if ImageStat.Stat(frame.convert("L")).mean[0] <= threshold:
            black_count += 1
    return frame_count, black_count


def _verify_full_decode(ffmpeg: str, video_path) -> tuple[bool, str]:
    command = [ffmpeg, "-v", "error", "-i", str(video_path), "-map", "0:v:0", "-map", "0:a?", "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, check=False)
    details = result.stderr.decode(errors="replace")[-2000:]
    if result.returncode == 0:
        return True, "Full video/audio decode completed without FFmpeg errors."
    return False, details or "FFmpeg reported a decode failure."

def inspect_render(request: RenderQualityRequest) -> dict:
    media_dir = get_settings().media_dir.resolve()
    render_dir = (media_dir / "renders").resolve()
    video_name = request.video_url.rsplit("/", 1)[-1]
    video_path = (render_dir / video_name).resolve()
    if video_path.parent != render_dir or not video_path.is_file():
        raise ValueError(f"Rendered video does not exist: {video_name}")

    subtitle_present = False
    if request.subtitle_url:
        subtitle_dir = (media_dir / "captions").resolve()
        subtitle_name = request.subtitle_url.rsplit("/", 1)[-1]
        subtitle_path = (subtitle_dir / subtitle_name).resolve()
        if subtitle_path.parent != subtitle_dir:
            raise ValueError("Invalid subtitle path.")
        subtitle_present = subtitle_path.is_file()

    ffprobe = shutil.which("ffprobe")
    ffmpeg = shutil.which("ffmpeg")
    if not ffprobe or not ffmpeg:
        raise RuntimeError("FFmpeg and FFprobe are required for render quality inspection.")

    command = [
        ffprobe, "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height,avg_frame_rate",
        "-of", "json", str(video_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"FFprobe could not inspect the rendered video: {result.stderr[-1200:]}")
    try:
        metadata = json.loads(result.stdout)
        duration = float(metadata["format"]["duration"])
        streams = metadata.get("streams", [])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError("FFprobe returned incomplete or invalid media metadata.") from exc

    video_stream = next((item for item in streams if item.get("codec_type") == "video"), None)
    audio_stream = next((item for item in streams if item.get("codec_type") == "audio"), None)
    has_video = video_stream is not None
    has_audio = audio_stream is not None
    width = int(video_stream.get("width", 0)) if video_stream else 0
    height = int(video_stream.get("height", 0)) if video_stream else 0
    fps_text = video_stream.get("avg_frame_rate", "0/1") if video_stream else "0/1"
    try:
        numerator, denominator = fps_text.split("/", 1)
        fps = float(numerator) / float(denominator) if float(denominator) else 0.0
    except (ValueError, ZeroDivisionError):
        fps = 0.0

    decode_valid, decode_details = _verify_full_decode(ffmpeg, video_path) if has_video else (False, "No video stream to decode.")
    sampled_frames, black_frames = (0, 0)
    if has_video:
        sampled_frames, black_frames = _sample_black_frames(
            ffmpeg, video_path, request.sample_fps, request.black_luma_threshold
        )
    black_ratio = black_frames / sampled_frames if sampled_frames else 0.0

    checks = [
        {"name": "video_stream", "passed": has_video, "details": "Video stream detected." if has_video else "No video stream found."},
        {"name": "audio_stream", "passed": has_audio, "details": "Audio stream detected." if has_audio else "No audio stream found."},
        {"name": "full_decode", "passed": decode_valid, "details": decode_details},
        {
            "name": "black_frames",
            "passed": sampled_frames > 0 and black_ratio <= request.max_black_frame_ratio,
            "details": f"{black_frames} of {sampled_frames} sampled frames were near-black ({black_ratio:.1%}); allowed maximum {request.max_black_frame_ratio:.1%}.",
        },
    ]
    if request.expected_duration_seconds is not None:
        delta = abs(duration - request.expected_duration_seconds)
        checks.append({
            "name": "duration",
            "passed": delta <= request.duration_tolerance_seconds,
            "details": f"Actual {duration:.2f}s; expected {request.expected_duration_seconds:.2f}s; difference {delta:.2f}s.",
        })
    if request.expected_width is not None and request.expected_height is not None:
        dimensions_ok = width == request.expected_width and height == request.expected_height
        checks.append({
            "name": "resolution",
            "passed": dimensions_ok,
            "details": f"Actual {width}x{height}; expected {request.expected_width}x{request.expected_height}.",
        })
    if request.subtitle_url:
        checks.append({
            "name": "subtitle_file",
            "passed": subtitle_present,
            "details": "Subtitle file exists." if subtitle_present else "Subtitle file is missing.",
        })

    return {
        "video_url": request.video_url,
        "passed": all(item["passed"] for item in checks),
        "duration_seconds": round(duration, 3),
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "has_video": has_video,
        "has_audio": has_audio,
        "subtitle_present": subtitle_present,
        "sampled_frames": sampled_frames,
        "black_frames": black_frames,
        "black_frame_ratio": round(black_ratio, 4),
        "decode_valid": decode_valid,
        "checks": checks,
    }
