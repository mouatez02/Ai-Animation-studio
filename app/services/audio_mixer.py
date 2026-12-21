"""Mix generated narration, dialogue, music and effects into one episode soundtrack."""
import math
import shutil
import subprocess
import uuid
from pathlib import Path

from app.core.config import get_settings
from app.models.speech import AudioMixRequest


def _probe_audio_duration(path: Path) -> float | None:
    """Return the encoded file duration when ffprobe is available and reports a valid value."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        result = subprocess.run(
            [
                ffprobe,
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        if result.returncode != 0:
            return None
        stdout = getattr(result, "stdout", "")
        if not isinstance(stdout, str) or not stdout.strip():
            return None
        duration = float(stdout.strip())
        if duration <= 0 or not math.isfinite(duration):
            return None
        return round(duration, 3)
    except (OSError, subprocess.SubprocessError, TypeError, ValueError):
        return None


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
    labels_by_type = {"narration": [], "dialogue": [], "music": [], "sfx": []}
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
        labels_by_type[track.track_type].append(f"[{label}]")

    voice_labels = labels_by_type["narration"] + labels_by_type["dialogue"]
    music_labels = labels_by_type["music"]
    sfx_labels = labels_by_type["sfx"]
    final_inputs = []

    def add_bus(bus_labels: list[str], bus_name: str) -> str | None:
        if not bus_labels:
            return None
        if len(bus_labels) == 1:
            return bus_labels[0]
        filters.append(
            "".join(bus_labels)
            + f"amix=inputs={len(bus_labels)}:duration=longest:dropout_transition=2[{bus_name}]"
        )
        return f"[{bus_name}]"

    if request.duck_music_under_speech and voice_labels and music_labels:
        voice_bus = add_bus(voice_labels, "voicebus")
        music_bus = add_bus(music_labels, "musicbus")
        filters.append(f"{voice_bus}asplit=2[voicekey][voiceout]")
        filters.append(
            f"{music_bus}[voicekey]sidechaincompress=threshold=0.03:ratio=8:"
            "attack=20:release=350[duckedmusic]"
        )
        final_inputs.extend(["[duckedmusic]", "[voiceout]"])
        if sfx_labels:
            final_inputs.append(add_bus(sfx_labels, "sfxbus"))
    else:
        final_inputs.extend(labels)

    if len(final_inputs) == 1:
        filters.append(f"{final_inputs[0]}anull[mixed]")
    else:
        mix_filter = "".join(final_inputs) + f"amix=inputs={len(final_inputs)}:duration=longest:dropout_transition=2"
        filters.append(mix_filter + "[mixed]")
    if request.normalize:
        filters.append("[mixed]loudnorm=I=-16:TP=-1.5:LRA=11[normalized]")
        output_label = "[normalized]"
    else:
        output_label = "[mixed]"

    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", output_label, "-t", str(request.duration_seconds),
        "-vn", "-codec:a", "libmp3lame", "-b:a", "192k",
        "-metadata", f"title={request.title}", str(output_path),
    ])
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=600
        )
    except subprocess.TimeoutExpired as exc:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("FFmpeg audio mix timed out after 600 seconds.") from exc
    if result.returncode != 0:
        output_path.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg audio mix failed: {result.stderr[-1600:]}")

    response = {
        "audio_url": f"/media/audio/{output_name}",
        "duration_seconds": request.duration_seconds,
        "track_count": len(request.tracks),
        "format": "mp3",
    }
    measured_duration = _probe_audio_duration(output_path)
    if measured_duration is not None:
        response["measured_duration_seconds"] = measured_duration
    return response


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
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=900
        )
    except subprocess.TimeoutExpired as exc:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("FFmpeg audio/video mux timed out after 900 seconds.") from exc
    if result.returncode != 0:
        output_path.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg audio/video mux failed: {result.stderr[-1600:]}")
    return {"video_url": f"/media/renders/{output_name}", "format": "mp4", "audio_included": True}
