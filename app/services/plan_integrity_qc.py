"""Pre-render structural integrity checks for episode plans."""
from collections import Counter


def inspect_episode_plan_integrity(plan) -> dict:
    """Report broken references and shot-local timing without mutating the plan."""
    issues = []

    def add(code, severity, message, **context):
        issues.append({"code": code, "severity": severity, "message": message, **context})

    character_ids = [item.id for item in plan.characters]
    known = set(character_ids)
    for value, count in sorted(Counter(character_ids).items()):
        if count > 1:
            add("duplicate_character_id", "error", f"Character id '{value}' is defined {count} times.", character_id=value)

    for value, count in sorted(Counter(shot.id for shot in plan.shots).items()):
        if count > 1:
            add("duplicate_shot_id", "error", f"Shot id '{value}' is used {count} times.", shot_id=value)

    for index, shot in enumerate(plan.shots):
        ctx = {"shot_id": shot.id, "shot_index": index}
        staged_counts = Counter(shot.character_ids)
        staged = set(shot.character_ids)
        for value, count in sorted(staged_counts.items()):
            if count > 1:
                add("duplicate_staged_character", "warning", f"Character '{value}' is staged {count} times.", **ctx, character_id=value)
            if value not in known:
                add("unknown_staged_character", "error", f"Shot references undefined character '{value}'.", **ctx, character_id=value)

        acting_counts = Counter(cue.character_id for cue in shot.acting_cues)
        for value, count in sorted(acting_counts.items()):
            if value not in staged:
                add("acting_character_not_staged", "error", f"Acting cue for '{value}' has no staged character.", **ctx, character_id=value)
            if count > 1:
                add("duplicate_acting_cue", "warning", f"Character '{value}' has {count} acting cues.", **ctx, character_id=value)

        for line_index, line in enumerate(shot.dialogue):
            if line.character_id not in staged:
                add("dialogue_speaker_not_staged", "error", f"Dialogue speaker '{line.character_id}' is not staged.", **ctx, character_id=line.character_id, dialogue_index=line_index)
            if line.start_hint_seconds >= shot.duration_hint_seconds:
                add("dialogue_outside_shot", "error", "Dialogue starts at or after the end of its shot.", **ctx, dialogue_index=line_index)

        if shot.narration and shot.narration_start_hint_seconds >= shot.duration_hint_seconds:
            add("narration_outside_shot", "error", "Narration starts at or after the end of its shot.", **ctx)

        for cue_index, cue in enumerate(shot.captions):
            if cue.start_hint_seconds >= shot.duration_hint_seconds or cue.end_hint_seconds > shot.duration_hint_seconds:
                add("caption_outside_shot", "error", "Caption timing extends beyond its shot.", **ctx, caption_index=cue_index)
            if cue.end_hint_seconds <= cue.start_hint_seconds:
                add("invalid_caption_interval", "error", "Caption end must be later than its start.", **ctx, caption_index=cue_index)

        for cue_index, cue in enumerate(shot.audio_cues):
            if cue.start_hint_seconds + cue.duration_hint_seconds > shot.duration_hint_seconds:
                add("audio_cue_outside_shot", "warning", "Sound-effect cue extends beyond its shot.", **ctx, audio_cue_index=cue_index)

    errors = sum(item["severity"] == "error" for item in issues)
    return {
        "passed": errors == 0,
        "checked_character_count": len(plan.characters),
        "checked_shot_count": len(plan.shots),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
        "scope": "Checks unique ids, staged character references, acting/dialogue ownership and shot-local dialogue, narration, caption and SFX timing. It does not assess story quality or visual identity.",
    }
