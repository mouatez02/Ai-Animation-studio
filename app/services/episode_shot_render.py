"""Turn an EpisodePlan and generated assets into ordered rendered shot clips."""
import re

from app.models.production import normalized_shot_durations

from app.models.episode_shot_render import (
    EpisodeShotRenderRequest,
    EpisodeShotRenderResponse,
    RenderedEpisodeShot,
)
from app.models.shot_composition import ShotCompositionRequest, ShotCharacterPlacement, ShotFaceOverlayCue
from app.models.expression_assets import ExpressionAssetRequest
from app.services.expression_assets import generate_expression_asset
from app.services.shot_compositor import render_composed_shot
from app.services.face_cue_timeline import map_character_cues_to_shots


def _slug(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")[:64] or "asset"


def _motion_for(text: str) -> str:
    value = text.lower()
    if any(word in value for word in ("wave", "waving", "ي لوح", "يلوّح")):
        return "wave"
    if any(word in value for word in ("walk", "run", "enter", "leave", "move", "يمشي", "يجري", "يدخل", "يخرج")):
        return "walk"
    if any(word in value for word in ("stand", "talk", "listen", "wait", "يقف", "يتحدث", "ينتظر")):
        return "idle"
    return "none"


def _camera_for(text: str) -> str:
    value = text.lower()
    if any(word in value for word in ("zoom", "close-up", "close up", "تقريب")):
        return "slow_zoom"
    if any(word in value for word in ("pan left", "move left", "يتحرك يسارا")):
        return "pan_left"
    if any(word in value for word in ("pan right", "move right", "يتحرك يمينا")):
        return "pan_right"
    return "none"



def _position_face_cues(request, shot, width: int, height: int, cues):
    """Offset generated viseme artwork from frame center to its staged character."""
    character_ids = list(dict.fromkeys(shot.character_ids))
    acting_positions = {cue.character_id: cue for cue in shot.acting_cues}
    character_positions = {}
    for index, character_id in enumerate(character_ids):
        acting = acting_positions.get(character_id)
        if acting is not None:
            character_positions[character_id] = (
                acting.x * (width * 0.42),
                acting.y * (height * 0.42),
            )
        else:
            character_positions[character_id] = (
                (index - (len(character_ids) - 1) / 2) * 300,
                100,
            )
    adjusted = []
    for cue in cues:
        matching_character = next(
            (character_id for character_id in character_ids
             if cue.image_name.startswith((f"{character_id}-mouth-", f"{character_id}-face-"))),
            None,
        )
        if matching_character is not None:
            base_x, base_y = character_positions[matching_character]
            acting = acting_positions.get(matching_character)
            face_scale = acting.scale if acting is not None else (0.75 if len(character_ids) > 1 else 0.9)
            cue = cue.model_copy(update={
                "x": cue.x + base_x,
                "y": cue.y + base_y,
                "scale": cue.scale * face_scale,
            })
        adjusted.append(cue)
    return adjusted


def _expression_cues_for_shot(shot, character_ids, duration: float, face_positions: dict):
    """Build one static eye/brow overlay cue for each non-neutral acting expression."""
    cues = []
    visible = set(character_ids)
    for acting in shot.acting_cues:
        if acting.expression == "neutral" or acting.character_id not in visible:
            continue
        asset = generate_expression_asset(ExpressionAssetRequest(
            character_id=acting.character_id,
            expression=acting.expression,
        ))
        position = face_positions.get(acting.character_id, {})
        cues.append(ShotFaceOverlayCue(
            image_name=asset["image_name"],
            start_time=0,
            end_time=duration,
            x=float(position.get("x", 0)),
            y=float(position.get("y", -100)) - 55,
            z_index=int(position.get("z_index", 50)) - 10,
            scale=acting.scale,
        ))
    return cues


def _shot_durations(plan):
    return normalized_shot_durations(plan)


def render_episode_shots(request: EpisodeShotRenderRequest) -> EpisodeShotRenderResponse:
    generated = {item.asset_id: item for item in request.assets.generated_assets}
    failures: list[str] = []
    rendered: list[RenderedEpisodeShot] = []
    durations = _shot_durations(request.plan)
    mapped_face_cues = map_character_cues_to_shots(request.plan, request.character_lip_sync_cues)

    for shot, duration in zip(request.plan.shots, durations):
        if duration > 30:
            failures.append(f"{shot.id}: normalized duration {duration:.2f}s exceeds the 30s per-shot render limit")
            continue
        location_id = f"location-{_slug(shot.location.strip() or 'Unspecified story location')}"
        location = generated.get(location_id)
        if location is None:
            failures.append(f"{shot.id}: missing generated location asset {location_id}")
            continue

        placements = []
        missing_characters = []
        character_ids = list(dict.fromkeys(shot.character_ids))
        acting_by_id = {cue.character_id: cue for cue in shot.acting_cues}
        count = max(1, len(character_ids))
        for index, character_id in enumerate(character_ids):
            asset_id = f"character-{_slug(character_id)}"
            cutout_name = request.character_cutouts.get(asset_id)
            if asset_id not in generated:
                missing_characters.append(f"missing generated reference {asset_id}")
                continue
            if not cutout_name:
                missing_characters.append(f"missing transparent cutout mapping for {asset_id}")
                continue
            cue = acting_by_id.get(character_id)
            if cue is None:
                x = (index - (count - 1) / 2) * 300
                y, scale, facing, gaze, expression, gesture = 100, (0.75 if count > 1 else 0.9), "front", "camera", "neutral", ""
                pose, intensity = "idle", 0.6
            else:
                x = cue.x * (request.width * 0.42)
                y = cue.y * (request.height * 0.42)
                scale = cue.scale
                facing, gaze, expression, gesture = cue.facing, cue.gaze, cue.expression, cue.gesture
                pose, intensity = cue.body_pose, cue.intensity
            motion = {
                "walking": "walk", "running": "walk", "waving": "wave",
                "standing": "idle", "sitting": "idle", "reacting": "idle", "idle": "idle",
            }.get(pose, "none")
            if pose == "running":
                intensity = min(2, intensity * 1.35)
            placements.append(ShotCharacterPlacement(
                image_name=cutout_name,
                x=x,
                y=y,
                scale=scale,
                z_index=index,
                motion=motion,
                motion_strength=intensity,
                facing=facing,
                gaze=gaze,
                expression=expression,
                gesture=gesture,
            ))

        shot_face_cues = request.face_cues_by_shot.get(shot.id, []) + mapped_face_cues.get(shot.id, [])
        shot_face_cues.extend(_expression_cues_for_shot(
            shot, character_ids, duration, request.character_face_positions
        ))
        shot_face_cues = _position_face_cues(request, shot, request.width, request.height, shot_face_cues)
        if any(cue.end_time > duration for cue in shot_face_cues):
            failures.append(f"{shot.id}: facial overlay cue extends beyond normalized shot duration")
            continue

        composition = ShotCompositionRequest(
            title=f"{request.plan.title} - {shot.id}",
            background_image=location.file_url.rsplit("/", 1)[-1],
            characters=placements,
            face_cues=shot_face_cues,
            duration_seconds=max(1, duration),
            fps=request.fps,
            width=request.width,
            height=request.height,
            camera_motion=shot.camera_motion if shot.camera_motion != "none" else _camera_for(shot.camera),
        )
        try:
            result = render_composed_shot(composition)
            notes = missing_characters + [
                "Position, scale, facing and body-motion presets use the structured AI acting cues when supplied.",
                "Timed mouth overlays and procedural eye/brow expression overlays are composited when available; facial offsets may be calibrated per character.",
            ]
            rendered.append(RenderedEpisodeShot(
                shot_id=shot.id,
                video_url=result["video_url"],
                duration_seconds=result["duration_seconds"],
                character_count=result["character_count"],
                notes=notes,
            ))
        except (ValueError, RuntimeError) as exc:
            failures.append(f"{shot.id}: {exc}")

    return EpisodeShotRenderResponse(
        episode_title=request.plan.title,
        rendered_shots=rendered,
        rendered_count=len(rendered),
        failures=failures,
        total_duration_seconds=sum(item.duration_seconds for item in rendered),
    )
