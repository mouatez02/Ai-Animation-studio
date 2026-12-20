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
        track_end = track.end_seconds if track.end_seconds is not None else request.duration_seconds
        clip_duration = track_end - track.start_seconds
        chain = [
            f"atrim=0:{clip_duration:.3f}",
            "asetpts=PTS-STARTPTS",
            f"volume={track.volume}",
        ]
        if track.fade_in_seconds:
            chain.append(f"afade=t=in:st=0:d={track.fade_in_seconds:.3f}")
        if track.fade_out_seconds:
            fade_start = clip_duration - track.fade_out_seconds
            chain.append(f"afade=t=out:st={fade_start:.3f}:d={track.fade_out_seconds:.3f}")
        chain.extend([
            f"adelay={delay_ms}|{delay_ms}",
            "apad",
            f"atrim=0:{request.duration_seconds:.3f}",
        ])
        filters.append(f"[{index}:a]{','.join(chain)}[{label}]")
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


def mux_video_with_audio(video_url: str, audio_url: str, title: str) -> dict:
    """Attach a finished soundtrack to a silent rendered MP4."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    media_dir = get_settings().media_dir.resolve()
    video_name = video_url.rsplit("/", 1)[-1]
    audio_name = audio_url.rsplit("/", 1)[-1]
    video_path = (media_dir / "renders" / video_name).resolve()
    audio_path = (media_dir / "audio" / audio_name).resolve()
    if video_path.parent != (media_dir / "renders").resolve() or not video_path.is_file():
        raise ValueError("The requested rendered video does not exist.")
    if audio_path.parent != (media_dir / "audio").resolve() or not audio_path.is_file():
        raise ValueError("The requested soundtrack does not exist.")

    output_dir = media_dir / "renders"
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_title = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in title).strip("-_")[:48] or "episode-final"
    output_name = f"{safe_title}-{uuid.uuid4().hex[:10]}.mp4"
    output_path = output_dir / output_name
    command = [
        ffmpeg, "-y", "-loglevel", "error",
        "-i", str(video_path), "-i", str(audio_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(output_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg audio/video mux failed: {result.stderr[-1600:]}")
    return {"video_url": f"/media/renders/{output_name}", "format": "mp4", "audio_included": True}
