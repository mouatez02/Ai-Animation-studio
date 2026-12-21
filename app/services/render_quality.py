"""Probe rendered episode files and report objective delivery checks."""
import json
import math
import re
import shutil
import subprocess
from statistics import median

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

def _inspect_audio_levels(ffmpeg: str, video_path, duration_seconds: float) -> tuple[float | None, float | None, list[dict], str]:
    command = [ffmpeg, "-hide_banner", "-i", str(video_path), "-map", "0:a:0", "-af", "volumedetect,silencedetect=noise=-50dB:d=2", "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, check=False)
    output = result.stderr.decode(errors="replace")
    if result.returncode != 0:
        return None, None, [], output[-1200:] or "FFmpeg could not analyze audio."
    peak_match = re.search(r"max_volume:\s*(-?inf|-?\d+(?:\.\d+)?)\s*dB", output)
    mean_match = re.search(r"mean_volume:\s*(-?inf|-?\d+(?:\.\d+)?)\s*dB", output)
    peak = float(peak_match.group(1)) if peak_match and peak_match.group(1) != "-inf" else None
    mean = float(mean_match.group(1)) if mean_match and mean_match.group(1) != "-inf" else None
    segments = []
    active_silence = None
    events = re.finditer(r"silence_(start|end):\s*([\d.]+)", output)
    for event in events:
        event_type, timestamp = event.groups()
        point = float(timestamp)
        if event_type == "start":
            active_silence = point
        elif active_silence is not None:
            if point >= active_silence:
                segments.append({
                    "start_seconds": round(active_silence, 3),
                    "end_seconds": round(point, 3),
                    "duration_seconds": round(point - active_silence, 3),
                })
            active_silence = None
    if active_silence is not None and duration_seconds >= active_silence:
        segments.append({
            "start_seconds": round(active_silence, 3),
            "end_seconds": round(duration_seconds, 3),
            "duration_seconds": round(duration_seconds - active_silence, 3),
        })
    return peak, mean, segments, output[-1200:]

def _stream_duration(stream: dict | None) -> float | None:
    if not stream or stream.get("duration") in (None, "N/A", ""):
        return None
    try:
        value = float(stream["duration"])
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def _inspect_subtitle_timing(subtitle_path, media_duration: float, tolerance: float) -> tuple[int, int, int, int, int]:
    """Return valid cues, malformed blocks, out-of-bounds, overlapping and out-of-order cues."""
    content = subtitle_path.read_text(encoding="utf-8-sig")
    blocks = [block for block in re.split(r"\n\s*\n", content.replace("\r\n", "\n").replace("\r", "\n")) if block.strip()]
    pattern = re.compile(r"^(\d{2,}:\d{2}:\d{2}[,.]\d{3})\s+-->\s+(\d{2,}:\d{2}:\d{2}[,.]\d{3})(?:\s+.*)?$")
    def to_seconds(value: str) -> float:
        hours, minutes, rest = value.replace(",", ".").split(":")
        return int(hours) * 3600 + int(minutes) * 60 + float(rest)
    valid = malformed = outside = overlapping = out_of_order = 0
    previous_start = -1.0
    latest_end = -1.0
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        line = next((item for item in lines if "-->" in item), None)
        match = pattern.match(line) if line else None
        if not match:
            malformed += 1
            continue
        valid += 1
        start, end = map(to_seconds, match.groups())
        if start < 0 or end <= start or end > media_duration + tolerance:
            outside += 1
        if start < previous_start:
            out_of_order += 1
        if start < latest_end:
            overlapping += 1
        previous_start = start
        latest_end = max(latest_end, end)
    return valid, malformed, outside, overlapping, out_of_order


def inspect_render(request: RenderQualityRequest) -> dict:
    media_dir = get_settings().media_dir.resolve()
    render_dir = (media_dir / "renders").resolve()
    video_name = request.video_url.rsplit("/", 1)[-1]
    video_path = (render_dir / video_name).resolve()
    if video_path.parent != render_dir or not video_path.is_file():
        raise ValueError(f"Rendered video does not exist: {video_name}")

    subtitle_present = False
    subtitle_cue_count = subtitle_malformed_cues = subtitle_out_of_bounds_cues = 0
    subtitle_overlapping_cues = subtitle_out_of_order_cues = 0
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
        "format=duration:stream=codec_type,width,height,avg_frame_rate,duration",
        "-of", "json", str(video_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"FFprobe could not inspect the rendered video: {result.stderr[-1200:]}")
    try:
        metadata = json.loads(result.stdout)
        duration = float(metadata["format"]["duration"])
        streams = metadata.get("streams", [])
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Media duration must be a finite positive number.")
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError("FFprobe returned incomplete or invalid media metadata.") from exc

    if request.subtitle_url and subtitle_present:
        subtitle_cue_count, subtitle_malformed_cues, subtitle_out_of_bounds_cues, subtitle_overlapping_cues, subtitle_out_of_order_cues = _inspect_subtitle_timing(subtitle_path, duration, request.duration_tolerance_seconds)

    video_stream = next((item for item in streams if item.get("codec_type") == "video"), None)
    audio_stream = next((item for item in streams if item.get("codec_type") == "audio"), None)
    has_video = video_stream is not None
    has_audio = audio_stream is not None
    video_duration = _stream_duration(video_stream)
    audio_duration = _stream_duration(audio_stream)
    av_duration_delta = abs(video_duration - audio_duration) if video_duration is not None and audio_duration is not None else None
    width = int(video_stream.get("width", 0)) if video_stream else 0
    height = int(video_stream.get("height", 0)) if video_stream else 0
    fps_text = video_stream.get("avg_frame_rate", "0/1") if video_stream else "0/1"
    try:
        numerator, denominator = fps_text.split("/", 1)
        fps = float(numerator) / float(denominator) if float(denominator) else 0.0
    except (ValueError, ZeroDivisionError):
        fps = 0.0

    decode_valid, decode_details = _verify_full_decode(ffmpeg, video_path) if has_video else (False, "No video stream to decode.")
    audio_peak, audio_mean, silence_segments = (None, None, [])
    audio_analysis_details = "No audio stream to analyze."
    if has_audio:
        audio_peak, audio_mean, silence_segments, audio_analysis_details = _inspect_audio_levels(ffmpeg, video_path, duration)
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
    if av_duration_delta is not None:
        checks.append({
            "name": "audio_video_duration",
            "passed": av_duration_delta <= request.duration_tolerance_seconds,
            "details": f"Video stream {video_duration:.2f}s; audio stream {audio_duration:.2f}s; difference {av_duration_delta:.2f}s (allowed {request.duration_tolerance_seconds:.2f}s).",
        })
    if has_audio:
        analysis_ok = audio_peak is not None or "max_volume: -inf dB" in audio_analysis_details
        checks.append({"name": "audio_peak", "passed": analysis_ok and (audio_peak is None or audio_peak < -0.1), "details": (f"Peak level {audio_peak:.2f} dBFS; clipping threshold is -0.10 dBFS." if audio_peak is not None else ("Audio stream is silent (peak -inf dBFS)." if analysis_ok else "Audio level analysis failed."))})
        checks.append({"name": "audio_silence", "passed": True, "details": (f"Detected {len(silence_segments)} silence interval(s) at or below -50 dBFS for at least 2 seconds; review whether intentional." if silence_segments else "No silence intervals of 2 seconds or longer were detected at -50 dBFS.")})
    if request.expected_duration_seconds is not None:
        delta = abs(duration - request.expected_duration_seconds)
        checks.append({
            "name": "duration",
            "passed": delta <= request.duration_tolerance_seconds,
            "details": f"Actual {duration:.2f}s; expected {request.expected_duration_seconds:.2f}s; difference {delta:.2f}s.",
        })
    if request.expected_fps is not None:
        fps_ok = abs(fps - request.expected_fps) <= request.fps_tolerance
        checks.append({
            "name": "frame_rate",
            "passed": fps_ok,
            "details": f"Actual {fps:.3f} fps; expected {request.expected_fps:.3f} fps; tolerance ±{request.fps_tolerance:.3f} fps.",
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
        if subtitle_present:
            subtitle_ok = subtitle_cue_count > 0 and subtitle_malformed_cues == 0 and subtitle_out_of_bounds_cues == 0 and subtitle_overlapping_cues == 0 and subtitle_out_of_order_cues == 0
            checks.append({"name": "subtitle_timing", "passed": subtitle_ok, "details": f"{subtitle_cue_count} valid cue(s); {subtitle_malformed_cues} malformed block(s); {subtitle_out_of_bounds_cues} cue(s) outside media duration; {subtitle_overlapping_cues} overlapping cue(s); {subtitle_out_of_order_cues} out-of-order cue(s)."})

    return {
        "video_url": request.video_url,
        "passed": all(item["passed"] for item in checks),
        "duration_seconds": round(duration, 3),
        "video_duration_seconds": round(video_duration, 3) if video_duration is not None else None,
        "audio_duration_seconds": round(audio_duration, 3) if audio_duration is not None else None,
        "audio_video_duration_delta_seconds": round(av_duration_delta, 3) if av_duration_delta is not None else None,
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "has_video": has_video,
        "has_audio": has_audio,
        "subtitle_present": subtitle_present,
        "subtitle_cue_count": subtitle_cue_count,
        "subtitle_malformed_cues": subtitle_malformed_cues,
        "subtitle_out_of_bounds_cues": subtitle_out_of_bounds_cues,
        "subtitle_overlapping_cues": subtitle_overlapping_cues,
        "subtitle_out_of_order_cues": subtitle_out_of_order_cues,
        "sampled_frames": sampled_frames,
        "black_frames": black_frames,
        "black_frame_ratio": round(black_ratio, 4),
        "decode_valid": decode_valid,
        "audio_peak_dbfs": round(audio_peak, 3) if audio_peak is not None else None,
        "audio_mean_dbfs": round(audio_mean, 3) if audio_mean is not None else None,
        "silence_segments": silence_segments,
        "checks": checks,
    }

def inspect_mixed_audio(
    audio_url: str,
    *,
    expected_duration_seconds: float,
    duration_tolerance_seconds: float = 0.25,
) -> dict:
    """Inspect the encoded post-mix soundtrack; editorial silence remains advisory."""
    media_dir = get_settings().media_dir.resolve()
    audio_dir = (media_dir / "audio").resolve()
    filename = audio_url.rsplit("/", 1)[-1]
    audio_path = (audio_dir / filename).resolve()
    if audio_path.parent != audio_dir or not audio_path.is_file():
        raise ValueError(f"Mixed audio asset does not exist: {filename}")

    ffprobe = shutil.which("ffprobe")
    ffmpeg = shutil.which("ffmpeg")
    if not ffprobe or not ffmpeg:
        raise RuntimeError("FFmpeg and FFprobe are required for post-mix audio QC.")

    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "json", str(audio_path)],
        capture_output=True, text=True, check=False,
    )
    if probe.returncode != 0:
        raise RuntimeError(f"FFprobe could not inspect mixed audio {filename}: {probe.stderr[-1200:]}")
    try:
        metadata = json.loads(probe.stdout)
        duration = float(metadata["format"]["duration"])
        has_audio = any(item.get("codec_type") == "audio" for item in metadata.get("streams", []))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"FFprobe returned invalid mixed-audio metadata for {filename}.") from exc
    if duration <= 0 or not has_audio:
        raise RuntimeError(f"Mixed audio is empty or has no audio stream: {filename}")

    peak, mean, silence_segments, details = _inspect_audio_levels(ffmpeg, audio_path, duration)
    if peak is None and "max_volume: -inf dB" not in details:
        raise RuntimeError(f"FFmpeg could not analyze mixed audio {filename}: {details}")
    delta = abs(duration - expected_duration_seconds)
    issues = []
    if delta > duration_tolerance_seconds:
        issues.append({
            "severity": "warning",
            "code": "mixed_audio_duration_mismatch",
            "delta_seconds": round(delta, 3),
            "message": f"Mixed audio is {duration:.2f}s; expected {expected_duration_seconds:.2f}s.",
        })
    if peak is None:
        issues.append({
            "severity": "warning", "code": "mixed_audio_silent",
            "message": "The mixed soundtrack has no measurable signal.",
        })
    elif peak >= -0.1:
        issues.append({
            "severity": "warning", "code": "mixed_audio_peak_near_full_scale",
            "peak_dbfs": round(peak, 3),
            "message": "The mixed soundtrack peak is at or above -0.10 dBFS; inspect for clipping or harsh transients.",
        })
    if silence_segments:
        issues.append({
            "severity": "warning", "code": "mixed_audio_long_silence",
            "segments": silence_segments,
            "message": "Long low-level intervals were detected; they may be intentional pauses and require editorial review.",
        })
    return {
        "passed": True,
        "audio_url": audio_url,
        "duration_seconds": round(duration, 3),
        "expected_duration_seconds": round(expected_duration_seconds, 3),
        "duration_delta_seconds": round(delta, 3),
        "peak_dbfs": round(peak, 3) if peak is not None else None,
        "mean_dbfs": round(mean, 3) if mean is not None else None,
        "long_silence_segments": silence_segments,
        "warning_count": len(issues),
        "issues": issues,
        "scope": "Advisory signal-level and duration checks on the encoded mixed soundtrack. Peak level alone does not prove audible clipping; silence may be intentional. Per-source loudness balance is not inferred from the combined waveform.",
    }


def inspect_audio_track_balance(tracks: list[dict]) -> dict:
    """Measure each source after its configured gain, before summing tracks."""
    media_dir = get_settings().media_dir.resolve()
    audio_dir = (media_dir / "audio").resolve()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for pre-mix audio track balance inspection.")

    measurements = []
    for index, track in enumerate(tracks):
        audio_url = track["audio_url"]
        filename = audio_url.rsplit("/", 1)[-1]
        audio_path = (audio_dir / filename).resolve()
        if audio_path.parent != audio_dir or not audio_path.is_file():
            raise ValueError(f"Audio track asset does not exist: {filename}")
        gain = float(track.get("volume", 1.0))
        if not 0 <= gain <= 2:
            raise ValueError(f"Audio track gain is outside the supported range: {filename}")
        command = [
            ffmpeg, "-hide_banner", "-i", str(audio_path),
            "-af", f"volume={gain:.6f},volumedetect",
            "-f", "null", "-",
        ]
        result = subprocess.run(command, capture_output=True, check=False)
        details = result.stderr.decode(errors="replace") if isinstance(result.stderr, bytes) else str(result.stderr or "")
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg could not inspect source track {filename}: {details[-1000:]}")
        peak_match = re.search(r"max_volume:\s*(-?inf|-?\d+(?:\.\d+)?)\s*dB", details)
        mean_match = re.search(r"mean_volume:\s*(-?inf|-?\d+(?:\.\d+)?)\s*dB", details)
        if not peak_match or not mean_match:
            raise RuntimeError(f"FFmpeg returned incomplete level metrics for source track {filename}.")
        def parse_db(match):
            return None if match.group(1) == "-inf" else float(match.group(1))
        measurements.append({
            "track_index": index,
            "audio_url": audio_url,
            "track_type": track.get("track_type", "dialogue"),
            "applied_gain": gain,
            "peak_dbfs": parse_db(peak_match),
            "mean_dbfs": parse_db(mean_match),
        })

    voice_levels = [
        item["mean_dbfs"] for item in measurements
        if item["track_type"] in {"narration", "dialogue"} and item["mean_dbfs"] is not None
    ]
    issues = []
    if len(voice_levels) >= 2 and max(voice_levels) - min(voice_levels) > 12:
        issues.append({
            "severity": "warning",
            "code": "voice_track_level_spread",
            "spread_db": round(max(voice_levels) - min(voice_levels), 2),
            "message": "Narration/dialogue source levels differ by more than 12 dB after configured gain; review track-by-track balance.",
        })
    voice_reference = median(voice_levels) if voice_levels else None
    if voice_reference is not None:
        for item in measurements:
            if item["track_type"] in {"narration", "dialogue"} and item["mean_dbfs"] is not None:
                adjustment = max(-3.0, min(3.0, voice_reference - item["mean_dbfs"]))
                # Do not recommend a positive boost that would move the measured
                # source peak above the conservative -1 dBFS review ceiling.
                if adjustment > 0 and item["peak_dbfs"] is not None:
                    adjustment = min(adjustment, max(0.0, -1.0 - item["peak_dbfs"]))
                item["suggested_adjustment_db"] = round(adjustment, 2)
                item["recommendation_basis"] = "align_voice_mean_to_median_reference"
            elif item["track_type"] == "sfx" and item["mean_dbfs"] is not None:
                difference = item["mean_dbfs"] - voice_reference
                if difference > 6:
                    issues.append({
                        "severity": "warning",
                        "code": "sfx_track_above_voice_reference",
                        "track_index": item["track_index"],
                        "difference_db": round(difference, 2),
                        "message": "This SFX source is more than 6 dB louder on average than the median voice source; review whether it masks speech.",
                    })
                    item["suggested_adjustment_db"] = round(-min(3.0, difference - 6.0), 2)
                    item["recommendation_basis"] = "reduce_sfx_above_voice_reference"
                else:
                    item["suggested_adjustment_db"] = None
                    item["recommendation_basis"] = None
            else:
                item["suggested_adjustment_db"] = None
                item["recommendation_basis"] = None
    else:
        for item in measurements:
            item["suggested_adjustment_db"] = None
            item["recommendation_basis"] = None
    return {
        "passed": True,
        "track_count": len(measurements),
        "voice_reference_mean_dbfs": round(voice_reference, 2) if voice_reference is not None else None,
        "recommendation_limit_db": 3.0,
        "recommendations_applied": False,
        "warning_count": len(issues),
        "tracks": measurements,
        "issues": issues,
        "scope": "Per-source mean and peak levels are measured after configured static gain and before mixing. Suggested per-track dB changes are advisory, capped at +/-3 dB, and positive voice boosts are additionally limited to keep the measured peak at or below -1 dBFS. Recommendations are not applied to the mixer; fades, overlap, masking, perceived loudness and final bus processing are not fully modeled.",
    }
