"""Preflight continuity checks for dialogue, narration and speaker handoffs."""
from collections import defaultdict

from app.models.production import normalized_shot_durations


def inspect_episode_speech_continuity(plan, voice_assignments: dict[str, str], narrator_voice_id: str | None) -> dict:
    """Check normalized speech placement and flag ambiguous same-time speaker handoffs.

    Overlap between different speakers or narration and dialogue is advisory because
    intentional simultaneous performance is valid. Duplicate same-speaker start times
    are errors because they commonly indicate an accidental duplicated cue.
    """
    issues = []
    normalized_durations = normalized_shot_durations(plan)
    shot_offset = 0.0
    checked_lines = 0
    checked_narration = 0

    def add(code, severity, message, **context):
        issues.append({"code": code, "severity": severity, "message": message, **context})

    for shot_index, (shot, normalized_duration) in enumerate(zip(plan.shots, normalized_durations)):
        scale = normalized_duration / shot.duration_hint_seconds
        events = []
        if shot.narration.strip():
            checked_narration += 1
            start = shot_offset + shot.narration_start_hint_seconds * scale
            if start < shot_offset or start >= shot_offset + normalized_duration:
                add(
                    "narration_outside_normalized_shot", "error",
                    "Narration start falls outside its normalized shot interval.",
                    shot_id=shot.id, shot_index=shot_index, start_seconds=round(start, 3),
                )
            events.append({"kind": "narration", "character_id": None, "start": round(start, 3)})

        for line_index, line in enumerate(shot.dialogue):
            checked_lines += 1
            start = shot_offset + line.start_hint_seconds * scale
            if start < shot_offset or start >= shot_offset + normalized_duration:
                add(
                    "dialogue_outside_normalized_shot", "error",
                    "Dialogue start falls outside its normalized shot interval.",
                    shot_id=shot.id, shot_index=shot_index, dialogue_index=line_index,
                    character_id=line.character_id, start_seconds=round(start, 3),
                )
            voice_id = voice_assignments.get(line.character_id)
            if not voice_id or not str(voice_id).strip():
                add(
                    "missing_speaker_voice", "error",
                    "A dialogue speaker has no configured voice.",
                    shot_id=shot.id, shot_index=shot_index,
                    character_id=line.character_id, dialogue_index=line_index,
                )
            events.append({
                "kind": "dialogue", "character_id": line.character_id,
                "start": round(start, 3), "dialogue_index": line_index,
            })

        if shot.narration.strip() and not narrator_voice_id:
            add(
                "missing_narrator_voice", "error",
                "Narration has no configured narrator voice.",
                shot_id=shot.id, shot_index=shot_index,
            )

        by_character_start = defaultdict(list)
        by_start = defaultdict(list)
        for event in events:
            by_start[event["start"]].append(event)
            if event["kind"] == "dialogue":
                by_character_start[(event["character_id"], event["start"])].append(event)

        for (character_id, start), collisions in by_character_start.items():
            if len(collisions) > 1:
                add(
                    "duplicate_same_speaker_start", "error",
                    "One character has multiple dialogue lines starting at the same instant.",
                    shot_id=shot.id, shot_index=shot_index,
                    character_id=character_id, start_seconds=start,
                    dialogue_indices=[item["dialogue_index"] for item in collisions],
                )

        for start, simultaneous in by_start.items():
            speakers = sorted({
                item["character_id"] for item in simultaneous
                if item["kind"] == "dialogue"
            })
            has_narration = any(item["kind"] == "narration" for item in simultaneous)
            if len(speakers) > 1:
                add(
                    "simultaneous_speaker_handoff", "warning",
                    "Different characters start dialogue at the same instant; verify that the overlap is intentional.",
                    shot_id=shot.id, shot_index=shot_index,
                    start_seconds=start, character_ids=speakers,
                )
            if has_narration and speakers:
                add(
                    "narration_dialogue_overlap", "warning",
                    "Narration and character dialogue start together; verify that this layered delivery is intentional.",
                    shot_id=shot.id, shot_index=shot_index,
                    start_seconds=start, character_ids=speakers,
                )

        shot_offset += normalized_duration

    errors = sum(item["severity"] == "error" for item in issues)
    warnings = len(issues) - errors
    return {
        "passed": errors == 0,
        "checked_dialogue_line_count": checked_lines,
        "checked_narration_count": checked_narration,
        "error_count": errors,
        "warning_count": warnings,
        "issues": issues,
        "scope": "Checks normalized shot-boundary placement, required speaker voice mappings and duplicate same-speaker start times. Simultaneous different-speaker or narration/dialogue starts are advisory; actual speech-duration overlap requires post-synthesis media-duration analysis.",
    }
