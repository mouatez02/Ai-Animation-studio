"""Mix generated narration, dialogue, music and effects into one episode soundtrack."""
import shutil
import subprocess
import uuid
from pathlib import Path

from app.core.config import get_settings
from app.models.speech import AudioMixRequest


def mix_episode_audio(request: AudioMixRequest) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    audio_dir = (get_settings().media_dir / "audio").resolve()
    inputs: list[Path] = []
    for track in request.tracks:
        filename = track.audio_url.rsplit("/", 1)[-1]
        path = (audio_dir / filename).resolve()
        if path.parent != audio_dir or not path.is_file():
            raise ValueError(f"Audio asset does not exist: {filename}")
        inputs.append(path)

    output_dir = get_settings().media_dir / "audio"
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_title = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in request.title).strip("-_")[:48] or "episode"
    output_name = f"mix-{safe_title}-{uuid.uuid4().hex[:10]}.mp3"
    output_path = output_dir / output_name

    command = [ffmpeg, "-y", "-loglevel", "error"]
    for path in inputs:
        command.extend(["-i", str(path)])

    filters = []
    labels = []
    for index, track in enumerate(request.tracks):
        label = f"a{index}"
        delay_ms = round(track.start_seconds * 1000)
        filters.append(
            f"[{index}:a]atrim=0:{request.duration_seconds},"
            f"asetpts=PTS-STARTPTS,volume={track.volume},"
            f"adelay={delay_ms}|{delay_ms},apad,atrim=0:{request.duration_seconds}[{label}]"
        )
        labels.append(f"[{label}]")

    mix_filter = "".join(labels) + f"amix=inputs={len(labels)}:duration=longest:dropout_transition=2"
    if request.normalize:
        mix_filter += ",loudnorm=I=-16:TP=-1.5:LRA=11"
    mix_filter += "[mixed]"
    filters.append(mix_filter)

    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[mixed]", "-t", str(request.duration_seconds),
        "-vn", "-codec:a", "libmp3lame", "-b:a", "192k",
        "-metadata", f"title={request.title}", str(output_path),
    ])
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg audio mix failed: {result.stderr[-1600:]}")

    return {
        "audio_url": f"/media/audio/{output_name}",
        "duration_seconds": request.duration_seconds,
        "track_count": len(request.tracks),
        "format": "mp3",
    }
