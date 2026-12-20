"""Build a consistent visual asset bible from a validated episode plan.

This stage prepares image-generation prompts and references. It does not claim
to generate images; provider adapters consume this package in a later stage.
"""
import re
from collections import OrderedDict

from app.models.assets import EpisodeAssetPack, ShotAssetBrief, VisualAsset
from app.models.production import EpisodePlan


def _slug(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return value[:64] or "asset"


def build_asset_pack(plan: EpisodePlan) -> EpisodeAssetPack:
    characters: list[VisualAsset] = []
    character_ids: dict[str, str] = {}
    for character in plan.characters:
        asset_id = f"character-{_slug(character.id)}"
        character_ids[character.id] = asset_id
        characters.append(VisualAsset(
            id=asset_id,
            name=character.name,
            kind="character",
            description=character.appearance_prompt,
            generation_prompt=(
                f"Create an original production-ready 2D cartoon character model sheet for {character.name}. "
                f"Character role: {character.role}. Personality: {character.personality}. "
                f"Canonical appearance: {character.appearance_prompt}. "
                f"Visual style: {plan.visual_style}. Show full body, front view, side view, back view, "
                "and a clear expression row with neutral, happy, worried, surprised and angry expressions. "
                "Keep the exact same face, body proportions, hairstyle, clothing, accessories and palette "
                "in every view. Plain uncluttered background, clean readable linework, no text, no watermark."
            ),
            continuity_notes=[
                "Treat this sheet as the canonical design reference for every later shot.",
                f"Voice identity (for audio production): {character.voice_profile}",
            ],
        ))

    locations_by_key: OrderedDict[str, VisualAsset] = OrderedDict()
    for shot in plan.shots:
        location = shot.location.strip() or "Unspecified story location"
        key = _slug(location)
        if key not in locations_by_key:
            locations_by_key[key] = VisualAsset(
                id=f"location-{key}",
                name=location,
                kind="location",
                description=location,
                generation_prompt=(
                    f"Create a reusable 2D cartoon environment background for: {location}. "
                    f"Style: {plan.visual_style}. Establish a coherent layout, recognizable landmarks, "
                    "consistent lighting and a clear foreground, middle ground and background. "
                    "No characters, no lettering, no watermark. Compose with usable open space for "
                    "character staging and camera reframing."
                ),
                continuity_notes=[
                    "Reuse this environment design across all shots at this location.",
                    "Keep landmark positions, architecture, palette and time-of-day lighting consistent.",
                ],
            )

    props: list[VisualAsset] = []
    shot_briefs: list[ShotAssetBrief] = []
    for shot in plan.shots:
        asset_ids: list[str] = []
        for character_id in shot.character_ids:
            if character_id in character_ids and character_ids[character_id] not in asset_ids:
                asset_ids.append(character_ids[character_id])
        location_key = _slug(shot.location.strip() or "Unspecified story location")
        location_id = f"location-{location_key}"
        if location_id not in asset_ids:
            asset_ids.append(location_id)
        shot_briefs.append(ShotAssetBrief(
            shot_id=shot.id,
            asset_ids=asset_ids,
            composition_prompt=(
                f"Episode: {plan.title}. Shot: {shot.id}. Location: {shot.location}. "
                f"Visual direction: {shot.visual_prompt}. Camera: {shot.camera}. "
                f"Style: {plan.visual_style}. Use the supplied canonical character and location assets. "
                "Do not redesign characters, change costumes, alter proportions or invent inconsistent props. "
                "Preserve screen direction and spatial continuity from adjacent shots."
            ),
            motion_direction=(
                f"Character/action: {shot.action}. Camera movement: {shot.camera}. "
                "Animate with readable anticipation, follow-through and expressive poses; keep character identity stable."
            ),
        ))

    return EpisodeAssetPack(
        episode_title=plan.title,
        visual_style=plan.visual_style,
        characters=characters,
        locations=list(locations_by_key.values()),
        props=props,
        shot_briefs=shot_briefs,
        production_guidance=[
            "Generate each character model sheet once, approve it, and reuse it as a reference for every shot.",
            "Generate each location background once and reuse it; create alternate camera-angle plates only when needed.",
            "Generate shot compositions using the character and location references rather than text prompts alone.",
            "For animation, prefer rigged layered assets or a consistent image-to-video provider with reference-image support.",
            "This endpoint prepares prompts and asset relationships only; no image, voice or video files are generated here.",
        ],
    )
