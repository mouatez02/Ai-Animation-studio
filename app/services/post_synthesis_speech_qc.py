"""Post-synthesis continuity checks using probed speech-audio durations."""
import json
import math
import shutil
import subprocess

from app.core.config import get_settings


def _probe_duration(audio_url: str, ffprobe: str) -> float:
    audio_dir = (get_settings().media_dir / "audio").resolve()
    filename = audio_url.rsplit("/", 1)[-1]
    path = (audio_dir / filename).resolve()
    if path.parent != audio_dir or not path.is_file():
        raise ValueError(f"Speech audio asset does not exist: {filename}")
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"FFprobe could not inspect speech audio {filename}: {result.stderr[-800:]}")
    try:
        duration = float(json.loads(result.stdout)["format"]["duration"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"FFprobe returned an invalid duration for {filename}.") from exc
    if duration <= 0:
        raise RuntimeError(f"Speech audio has a non-positive duration: {filename}")
    return duration


def _normalized_alignment_text(value: str) -> str:
    """Normalize provider text for a conservative trailing-coverage comparison."""
    return "".join(character.casefold() for character in value if character.isalnum())


def inspect_post_synthesis_speech(tracks: list[dict], *, episode_duration: float,
                                  gap_warning_seconds: float = 2.5,
                                  boundary_tolerance_seconds: float = 0.15) -> dict:
    """Probe speech clips and report same-speaker overlaps, long pauses and shot overruns."""
    if not math.isfinite(episode_duration) or episode_duration <= 0:
        raise ValueError("Episode duration must be a finite positive number.")
    if not math.isfinite(gap_warning_seconds) or gap_warning_seconds < 0:
        raise ValueError("Gap warning threshold must be a finite non-negative number.")
    if not math.isfinite(boundary_tolerance_seconds) or boundary_tolerance_seconds < 0:
        raise ValueError("Boundary tolerance must be a finite non-negative number.")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("FFprobe is required for post-synthesis speech continuity QC.")
    speech = []
    for item in tracks:
        duration = _probe_duration(item["audio_url"], ffprobe)
        start = float(item["start_seconds"])
        if not math.isfinite(start):
            raise ValueError(f"Speech track start time must be finite: {item.get('shot_id', 'unknown shot')}.")
        boundary = item.get("shot_end_seconds")
        if boundary is not None and not math.isfinite(float(boundary)):
            raise ValueError(f"Speech shot boundary must be finite: {item.get('shot_id', 'unknown shot')}.")
        end = start + duration
        speech.append({
            "track_type": item["track_type"],
            "character_id": item.get("character_id"),
            "shot_id": item.get("shot_id"),
            "start_seconds": round(start, 3),
            "duration_seconds": round(duration, 3),
            "end_seconds": round(end, 3),
            "shot_end_seconds": item.get("shot_end_seconds"),
            "allow_same_speaker_overlap": bool(item.get("allow_same_speaker_overlap", False)),
        })

    issues = []
    alignment_checks = []
    for source, clip in zip(tracks, speech):
        expected = source.get("expected_text")
        aligned = source.get("aligned_text")
        if not isinstance(expected, str) or not isinstance(aligned, str):
            continue
        expected_normalized = _normalized_alignment_text(expected)
        aligned_normalized = _normalized_alignment_text(aligned)
        if not expected_normalized:
            continue
        missing_suffix = (
            len(expected_normalized) - len(aligned_normalized)
            if expected_normalized.startswith(aligned_normalized)
            else 0
        )
        threshold = max(4, math.ceil(len(expected_normalized) * 0.15))
        check = {
            "shot_id": clip["shot_id"],
            "character_id": clip["character_id"],
            "expected_character_count": len(expected_normalized),
            "aligned_character_count": len(aligned_normalized),
            "suspected_missing_trailing_characters": missing_suffix,
            "status": "suspected_truncation" if missing_suffix >= threshold else "alignment_consistent",
        }
        alignment_checks.append(check)
        if missing_suffix >= threshold:
            issues.append({
                "severity": "warning",
                "code": "speech_alignment_trailing_text_missing",
                "shot_id": clip["shot_id"],
                "suspected_missing_trailing_characters": missing_suffix,
                "message": (
                    f"Provider character alignment for shot '{clip['shot_id']}' ends "
                    f"{missing_suffix} normalized characters before the requested speech text."
                ),
            })

    by_speaker: dict[str, list[dict]] = {}
    intentional_overlaps = []
    for clip in speech:
        if clip["track_type"] == "dialogue" and clip["character_id"]:
            by_speaker.setdefault(clip["character_id"], []).append(clip)
        boundary = clip["shot_end_seconds"]
        if boundary is not None and clip["end_seconds"] > float(boundary) + boundary_tolerance_seconds:
            issues.append({
                "severity": "warning", "code": "speech_crosses_shot_boundary",
                "message": f"Speech in shot '{clip['shot_id']}' ends {clip['end_seconds'] - float(boundary):.2f}s after its normalized boundary.",
            })

    for speaker, clips in by_speaker.items():
        clips.sort(key=lambda item: item["start_seconds"])
        # Compare every still-active earlier clip, not only adjacent starts:
        # a long clip can overlap several later clips.
        active = []
        for current in clips:
            active = [
                previous for previous in active
                if previous["end_seconds"] - current["start_seconds"] > 0.05
            ]
            for previous in active:
                overlap_seconds = min(previous["end_seconds"], current["end_seconds"]) - current["start_seconds"]
                overlap = {
                    "character_id": speaker,
                    "previous_shot_id": previous["shot_id"],
                    "current_shot_id": current["shot_id"],
                    "previous_start_seconds": previous["start_seconds"],
                    "current_start_seconds": current["start_seconds"],
                    "overlap_seconds": round(overlap_seconds, 3),
                }
                if previous["allow_same_speaker_overlap"] or current["allow_same_speaker_overlap"]:
                    intentional_overlaps.append(overlap)
                else:
                    issues.append({
                        "severity": "warning", "code": "same_speaker_overlap",
                        "character_id": speaker,
                        "overlap_seconds": round(overlap_seconds, 3),
                        "message": f"Two clips for character '{speaker}' overlap by {overlap_seconds:.2f}s.",
                    })
            active.append(current)

    for clip in speech:
        if clip["start_seconds"] < -boundary_tolerance_seconds:
            issues.append({
                "severity": "warning", "code": "speech_starts_outside_episode",
                "shot_id": clip["shot_id"],
                "overrun_seconds": round(-clip["start_seconds"], 3),
                "message": "Speech starts before the episode timeline.",
            })
        if clip["end_seconds"] > episode_duration + boundary_tolerance_seconds:
            issues.append({
                "severity": "warning", "code": "speech_exceeds_episode_boundary",
                "shot_id": clip["shot_id"],
                "overrun_seconds": round(clip["end_seconds"] - episode_duration, 3),
                "message": "Speech extends beyond the episode timeline.",
            })

    ordered = sorted(speech, key=lambda item: item["start_seconds"])
    gaps = []
    cursor = 0.0
    for clip in ordered:
        if clip["start_seconds"] > cursor:
            gap = clip["start_seconds"] - cursor
            if gap >= gap_warning_seconds:
                gaps.append({"start_seconds": round(cursor, 3),
                             "end_seconds": clip["start_seconds"],
                             "duration_seconds": round(gap, 3)})
        cursor = max(cursor, clip["end_seconds"])
    if episode_duration > cursor:
        gap = episode_duration - cursor
        if gap >= gap_warning_seconds:
            gaps.append({"start_seconds": round(cursor, 3),
                         "end_seconds": round(episode_duration, 3),
                         "duration_seconds": round(gap, 3)})
    for gap in gaps:
        issues.append({
            "severity": "warning", "code": "long_speech_gap",
            "message": f"No narration or dialogue is active for {gap['duration_seconds']:.2f}s.",
        })

    return {
        "passed": not any(item["severity"] == "error" for item in issues),
        "speech_track_count": len(speech),
        "speech_tracks": speech,
        "alignment_checks": alignment_checks,
        "alignment_check_count": len(alignment_checks),
        "long_gaps": gaps,
        "intentional_overlaps": intentional_overlaps,
        "intentional_overlap_count": len(intentional_overlaps),
        "issues": issues,
        "scope": "Uses probed audio durations; checks every overlapping same-speaker interval, reports explicitly marked intentional overlaps separately, detects episode-boundary overruns and keeps long pauses advisory.",
    }
