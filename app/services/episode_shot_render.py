"""Turn an EpisodePlan and generated assets into ordered rendered shot clips."""
import re

from app.models.episode_shot_render import (
    EpisodeShotRenderRequest,
    EpisodeShotRenderResponse,
    RenderedEpisodeShot,
)
from app.models.shot_composition import ShotCompositionRequest, ShotCharacterPlacement
from app.services.shot_compositor import render_composed_shot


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


def _shot_durations(plan):
    raw = [shot.duration_hint_seconds for shot in plan.shots]
    total = sum(raw) or len(raw)
    return [plan.target_duration_seconds * value / total for value in raw]


def render_episode_shots(request: EpisodeShotRenderRequest) -> EpisodeShotRenderResponse:
    generated = {item.asset_id: item for item in request.assets.generated_assets}
    failures: list[str] = []
    rendered: list[RenderedEpisodeShot] = []
    durations = _shot_durations(request.plan)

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
        for index, character_id in enumerate(character_ids):
            asset_id = f"character-{_slug(character_id)}"
            cutout_name = request.character_cutouts.get(asset_id)
            if asset_id not in generated:
                missing_characters.append(f"missing generated reference {asset_id}")
                continue
            if not cutout_name:
                missing_characters.append(f"missing transparent cutout mapping for {asset_id}")
                continue
            count = max(1, len(character_ids))
            x = (index - (count - 1) / 2) * 300
            placements.append(ShotCharacterPlacement(
                image_name=cutout_name,
                x=x,
                y=100,
                scale=0.75 if count > 1 else 0.9,
                z_index=index,
                motion=_motion_for(f"{shot.action} {shot.visual_prompt}"),
                motion_strength=0.8,
            ))

        composition = ShotCompositionRequest(
            title=f"{request.plan.title} - {shot.id}",
            background_image=location.file_url.rsplit("/", 1)[-1],
            characters=placements,
            duration_seconds=max(1, duration),
            fps=request.fps,
            width=request.width,
            height=request.height,
            camera_motion=_camera_for(shot.camera),
        )
        try:
            result = render_composed_shot(composition)
            notes = missing_characters + [
                "Automatic staging currently uses centered, evenly spaced character positions.",
                "Motion is selected by simple keyword rules; semantic pose planning is a later improvement.",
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
