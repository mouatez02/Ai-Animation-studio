"""Map absolute character lip-sync cues onto their owning shot timelines."""
from app.models.production import EpisodePlan, normalized_shot_durations
from app.models.shot_composition import ShotFaceOverlayCue
from app.models.lip_sync import LipSyncCue


def map_character_cues_to_shots(
    plan: EpisodePlan,
    cues_by_character: dict[str, list[LipSyncCue]],
) -> dict[str, list[ShotFaceOverlayCue]]:
    """Clip absolute episode cues to shots where that character is visible.

    Cue x/y coordinates are preserved as frame-center-relative positions.
    """
    result: dict[str, list[ShotFaceOverlayCue]] = {}
    offset = 0.0
    for shot, duration in zip(plan.shots, normalized_shot_durations(plan)):
        shot_end = offset + duration
        shot_cues: list[ShotFaceOverlayCue] = []
        visible = sorted(set(shot.character_ids))
        for character_id in visible:
            for cue in cues_by_character.get(character_id, []):
                start = max(offset, float(cue.start_time))
                end = min(shot_end, float(cue.end_time))
                if end <= start:
                    continue
                shot_cues.append(ShotFaceOverlayCue(
                    image_name=cue.image_name,
                    start_time=round(start - offset, 3),
                    end_time=round(end - offset, 3),
                    x=cue.x,
                    y=cue.y,
                    z_index=cue.z_index,
                ))
        if shot_cues:
            result[shot.id] = sorted(shot_cues, key=lambda item: (item.start_time, item.z_index))
        offset = shot_end
    return result
