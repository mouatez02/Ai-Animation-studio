"""Generate simple mouth-open/closed timing cues from speech audio energy."""
import math
import re
import shutil
import subprocess

from app.core.config import get_settings
from app.models.lip_sync import LipSyncRequest
from app.services.media_storage import cleanup_generated_audio, persist_audio_asset


def analyze_lip_sync(request: LipSyncRequest) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    audio_dir = (get_settings().media_dir / "audio").resolve()
    asset_dir = (get_settings().media_dir / "assets").resolve()
    audio_name = request.audio_url.rsplit("/", 1)[-1]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.mp3", audio_name, re.IGNORECASE):
        raise ValueError("Audio URL must point to an MP3 file in media/audio.")
    audio_path = (audio_dir / audio_name).resolve()
    if audio_path.parent != audio_dir or not audio_path.is_file():
        raise ValueError("Audio file was not found inside media/audio.")

    overlays = []
    for name in (request.open_mouth_image, request.closed_mouth_image):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.(png|webp)", name, re.IGNORECASE):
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

    # Convert the window states into contiguous, non-overlapping mouth overlay cues.
    cues = []
    run_start = 0
    state = active[0]
    for index in range(1, len(active) + 1):
        if index == len(active) or active[index] != state:
            run_ms = (index - run_start) * window
            if run_ms >= request.min_cue_ms or not cues:
                start_seconds = run_start * window / sample_rate
                end_seconds = min(duration, index * window / sample_rate)
                cues.append({
                    "kind": "mouth",
                    "image_name": request.open_mouth_image if state else request.closed_mouth_image,
                    "start_time": round(request.start_offset_seconds + start_seconds, 3),
                    "end_time": round(request.start_offset_seconds + end_seconds, 3),
                    "x": request.x,
                    "y": request.y,
                    "z_index": request.z_index,
                })
            else:
                # Merge a brief state change into the preceding cue to prevent flicker.
                cues[-1]["end_time"] = round(min(duration, index * window / sample_rate), 3)
            run_start = index
            if index < len(active):
                state = active[index]
    if cues:
        cues[-1]["end_time"] = round(request.start_offset_seconds + duration, 3)


    return {
        "audio_url": request.audio_url,
        "duration_seconds": round(duration, 3),
        "timeline_offset_seconds": request.start_offset_seconds,
        "cue_count": len(cues),
        "method": "audio-energy mouth-open/closed estimation",
        "cues": cues,
        "note": "This estimates mouth opening from audio amplitude; it is not phoneme/viseme recognition and does not infer exact lip shapes. Use the returned cues as face_cues in /episodes/animate-character.",
    }



def _merge_short_viseme_runs(runs, min_duration_seconds):
    """Merge transient viseme runs into an adjacent shape without changing timing."""
    merged = [list(run) for run in runs]
    index = 0
    while index < len(merged) and len(merged) > 1:
        viseme, start, end = merged[index]
        if end - start >= min_duration_seconds:
            index += 1
            continue
        if index > 0:
            merged[index - 1][2] = end
            merged.pop(index)
            index -= 1
        else:
            merged[1][1] = start
            merged.pop(0)
    return [(viseme, start, end) for viseme, start, end in merged]

def _validate_character_alignment(characters, starts, ends):
    """Normalize provider timestamps and reject malformed or non-monotonic alignment."""
    if not isinstance(characters, list) or not isinstance(starts, list) or not isinstance(ends, list):
        raise ValueError("Character alignment arrays must be lists.")
    if not characters or len(characters) != len(starts) or len(starts) != len(ends):
        raise ValueError("Character alignment arrays must be non-empty and have matching lengths.")

    normalized = []
    previous_start = -math.inf
    previous_end = -math.inf
    for character, raw_start, raw_end in zip(characters, starts, ends):
        if not isinstance(character, str) or not character:
            raise ValueError("Character alignment entries must be non-empty strings.")
        try:
            start = float(raw_start)
            end = float(raw_end)
        except (TypeError, ValueError) as exc:
            raise ValueError("Character alignment timestamps must be numeric.") from exc
        if not math.isfinite(start) or not math.isfinite(end):
            raise ValueError("Character alignment timestamps must be finite.")
        if start < 0 or end < start:
            raise ValueError("Character alignment timestamps must be non-negative and ordered.")
        if start < previous_start or end < previous_end:
            raise ValueError("Character alignment timestamps must be monotonic.")
        normalized.append((character, start, end))
        previous_start, previous_end = start, end

    return normalized, max(end for _, _, end in normalized)


def _viseme_for_character(character: str) -> str:
    """Approximate visible mouth shape from an aligned written character."""
    char = character.lower()
    if not char.isalpha():
        return "rest"
    if char in "bmpبم":
        return "closed"
    if char in "fvف":
        return "teeth"
    if char in "ouwو":
        return "round"
    if char in "iyي":
        return "wide"
    if char in "aeآاأإةهحع":
        return "open"
    return "open"


async def synthesize_aligned_visemes(request):
    """Use ElevenLabs character alignment to time approximate viseme artwork."""
    import base64
    import httpx

    cfg = get_settings()
    if not cfg.elevenlabs_api_key:
        raise RuntimeError("ElevenLabs is not configured. Set ELEVENLABS_API_KEY in .env.")

    # Validate every supplied overlay before spending a provider request.
    asset_dir = (cfg.media_dir / "assets").resolve()
    for viseme, filename in request.viseme_images.items():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.png", filename, re.IGNORECASE):
            raise ValueError(f"Viseme '{viseme}' must reference a PNG filename.")
        path = (asset_dir / filename).resolve()
        if path.parent != asset_dir or not path.is_file():
            raise ValueError(f"Viseme artwork not found inside media/assets: {filename}")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{request.voice_id}/with-timestamps"
    headers = {"xi-api-key": cfg.elevenlabs_api_key, "Accept": "application/json"}
    payload = {"text": request.text, "model_id": request.model_id}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=15)) as client:
            response = await client.post(
                url,
                params={"output_format": request.output_format},
                headers=headers,
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"ElevenLabs aligned speech request failed: {type(exc).__name__}") from exc
    if response.status_code >= 400:
        detail = response.text[:600].replace(cfg.elevenlabs_api_key, "[REDACTED]")
        raise RuntimeError(f"ElevenLabs aligned speech failed ({response.status_code}): {detail}")

    try:
        data = response.json()
        audio_bytes = base64.b64decode(data["audio_base64"], validate=True)
        alignment = data.get("normalized_alignment") or data.get("alignment") or {}
        characters = alignment["characters"]
        starts = alignment["character_start_times_seconds"]
        ends = alignment["character_end_times_seconds"]
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("ElevenLabs response did not contain valid audio and character alignment.") from exc
    if not audio_bytes:
        raise RuntimeError("ElevenLabs returned an empty audio payload.")
    try:
        aligned_characters, duration = _validate_character_alignment(characters, starts, ends)
    except ValueError as exc:
        raise RuntimeError(f"ElevenLabs returned invalid character alignment: {exc}") from exc

    audio_dir = cfg.media_dir / "audio"
    audio_path = persist_audio_asset(audio_dir, "aligned", audio_bytes)
    try:
        # Collapse character-level alignment into contiguous viseme runs.
        runs = []
        current_viseme = None
        current_start = None
        current_end = None
        for char, start, end in aligned_characters:
            viseme = _viseme_for_character(char)
            if current_viseme is None:
                current_viseme, current_start, current_end = viseme, start, end
            elif viseme == current_viseme and start <= current_end + 0.08:
                current_end = max(current_end, end)
            else:
                if current_end > current_start:
                    runs.append((current_viseme, current_start, current_end))
                current_viseme, current_start, current_end = viseme, start, end
        if current_viseme is not None and current_end > current_start:
            runs.append((current_viseme, current_start, current_end))

        runs = _merge_short_viseme_runs(runs, request.min_viseme_duration_ms / 1000)
        cues = [{
            "kind": "mouth",
            "image_name": request.viseme_images[viseme],
            "start_time": round(request.start_offset_seconds + start, 3),
            "end_time": round(request.start_offset_seconds + end, 3),
            "x": request.x, "y": request.y, "z_index": request.z_index,
        } for viseme, start, end in runs]
        return {
            "audio_url": f"/media/audio/{audio_path.name}",
            "duration_seconds": round(duration, 3),
            "cue_count": len(cues),
            "alignment_character_count": len(aligned_characters),
            "alignment_duration_seconds": round(duration, 3),
            "aligned_text": "".join(character for character, _, _ in aligned_characters),
            "cues": cues,
            "method": "ElevenLabs character timestamps mapped to six approximate viseme groups",
            "note": "Character timing comes from the speech provider; viseme shape is approximated from written letters, not phonetic transcription. For best results, provide carefully aligned transparent artwork for each viseme.",
        }
    except BaseException:
        cleanup_generated_audio([audio_path.name], audio_dir)
        raise
