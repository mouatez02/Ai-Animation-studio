"""Preflight checks for voice configuration before expensive episode assets are generated."""


def inspect_episode_audio_preflight(plan, voice_assignments: dict[str, str], narrator_voice_id: str | None) -> dict:
    """Check every planned speaker has a usable voice mapping and reject unknown mappings."""
    character_ids = {character.id for character in plan.characters}
    speaking_ids = {
        line.character_id
        for shot in plan.shots
        for line in shot.dialogue
    }
    issues = []

    for character_id in sorted(speaking_ids):
        voice_id = voice_assignments.get(character_id)
        if not isinstance(voice_id, str) or not voice_id.strip():
            issues.append({
                "code": "missing_character_voice",
                "severity": "error",
                "message": f"Dialogue character '{character_id}' has no voice assignment.",
                "character_id": character_id,
            })

    for character_id in sorted(set(voice_assignments) - character_ids):
        issues.append({
            "code": "unknown_voice_assignment",
            "severity": "error",
            "message": f"Voice assignment references undefined character '{character_id}'.",
            "character_id": character_id,
        })

    has_narration = any(shot.narration.strip() for shot in plan.shots)
    if has_narration and (not isinstance(narrator_voice_id, str) or not narrator_voice_id.strip()):
        issues.append({
            "code": "missing_narrator_voice",
            "severity": "error",
            "message": "The episode contains narration but no narrator voice is configured.",
        })

    return {
        "passed": not issues,
        "checked_speaking_character_count": len(speaking_ids),
        "has_narration": has_narration,
        "error_count": len(issues),
        "issues": issues,
        "scope": "Checks narrator and character voice configuration only; it does not validate provider credentials or synthesize audio.",
    }
