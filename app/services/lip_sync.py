"""Generate simple mouth-open/closed timing cues from speech audio energy."""
import math
import re
import shutil
import subprocess
from pathlib import Path

from app.core.config import get_settings
from app.models.lip_sync import LipSyncRequest


def analyze_lip_sync(request: LipSyncRequest) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    audio_dir = (get_settings().media_dir / "audio").resolve()
    asset_dir = (get_settings().media_dir / "assets").resolve()
    audio_name = request.audio_url.rsplit("/", 1)[-1]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\\.mp3", audio_name, re.IGNORECASE):
        raise ValueError("Audio URL must point to an MP3 file in media/audio.")
    audio_path = (audio_dir / audio_name).resolve()
    if audio_path.parent != audio_dir or not audio_path.is_file():
        raise ValueError("Audio file was not found inside media/audio.")

    overlays = []
    for name in (request.open_mouth_image, request.closed_mouth_image):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\\.(png|webp)", name, re.IGNORECASE):
            raise ValueError("Mouth overlays must be PNG or WEBP filenames.")
        path = (asset_dir / name).resolve()
        if path.parent != asset_dir or not path.is_file():
            raise ValueError(f"Mouth overlay not found inside media/assets: {name}")
        overlays.append(name)

    sample_rate = 1000
    command = [
        ffmpeg, "-v", "error", "-i", str(audio_path), "-vn", "-ac", "1",
        "-ar", str(sample_rate), "-f", "s16le", "-",
    ]
    try:
        result = subprocess.run(command, check=True, capture_output=True, timeout=120)
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace")[-800:]
        raise RuntimeError(f"FFmpeg could not decode speech audio: {detail}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Speech audio analysis timed out.") from exc

    pcm = result.stdout
    sample_count = len(pcm) // 2
    if sample_count == 0:
        raise ValueError("Speech audio contains no decodable samples.")
    samples = [int.from_bytes(pcm[i:i + 2], "little", signed=True) for i in range(0, sample_count * 2, 2)]
    duration = sample_count / sample_rate
    window = max(40, min(200, request.sample_window_ms))
    active = []
    for start in range(0, sample_count, window):
        chunk = samples[start:start + window]
        rms = math.sqrt(sum(value * value for value in chunk) / max(1, len(chunk)))
        active.append(rms >= request.sensitivity * 32768)

    # Bridge very short gaps to avoid rapid mouth flicker.
    max_gap = max(1, round(120 / window))
    index = 1
    while index < len(active) - 1:
        if not active[index]:
            end = index
            while end < len(active) and not active[end]:
                end += 1
            if end - index <= max_gap and end < len(active) and active[index - 1] and active[end]:
                for gap_index in range(index, end):
                    active[gap_index] = True
            index = end
        else:
            index += 1

    min_windows = max(1, math.ceil(request.min_cue_ms / window))
    runs = []
    run_start = 0
    state = active[0]
    for index in range(1, len(active) + 1):
        if index == len(active) or active[index] != state:
            if index - run_start >= min_windows:
                runs.append((run_start, index, state))
            elif runs and runs[-1][2] == state:
                previous = runs.pop()
                runs.append((previous[0], index, state))
            run_start = index
            if index < len(active):
                state = active[index]

    cues = []
    cursor = 0
    for start, end, is_open in runs:
        start_seconds = cursor * window / sample_rate
        end_seconds = min(duration, end * window / sample_rate)
        if end_seconds > start_seconds:
            cues.append({
                "kind": "mouth",
                "image_name": request.open_mouth_image if is_open else request.closed_mouth_image,
                "start_time": round(start_seconds, 3),
                "end_time": round(end_seconds, 3),
                "x": request.x,
                "y": request.y,
                "z_index": request.z_index,
            })
        cursor = end
    if cursor < len(active):
        cues.append({
            "kind": "mouth",
            "image_name": request.open_mouth_image if active[-1] else request.closed_mouth_image,
            "start_time": round(cursor * window / sample_rate, 3),
            "end_time": round(duration, 3),
            "x": request.x,
            "y": request.y,
            "z_index": request.z_index,
        })

    return {
        "audio_url": request.audio_url,
        "duration_seconds": round(duration, 3),
        "cue_count": len(cues),
        "method": "audio-energy mouth-open/closed estimation",
        "cues": cues,
        "note": "This estimates mouth opening from audio amplitude; it is not phoneme/viseme recognition and does not infer exact lip shapes. Use the returned cues as face_cues in /episodes/animate-character.",
    }
