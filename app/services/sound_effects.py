"""Generate timed scene-specific sound effects with ElevenLabs."""
import asyncio
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.models.production import EpisodePlan, normalized_shot_durations
from app.services.media_storage import cleanup_generated_audio, persist_audio_asset


async def generate_sound_effect(
    description: str,
    *,
    duration_seconds: float,
    prompt_influence: float = 0.5,
) -> Path:
    cfg = get_settings()
    if not cfg.elevenlabs_api_key:
        raise RuntimeError("ElevenLabs is not configured. Set ELEVENLABS_API_KEY in .env.")

    url = "https://api.elevenlabs.io/v1/sound-generation"
    headers = {
        "xi-api-key": cfg.elevenlabs_api_key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }
    payload = {
        "text": description,
        "duration_seconds": max(0.5, min(22.0, duration_seconds)),
        "prompt_influence": prompt_influence,
    }
    timeout = httpx.Timeout(120.0, connect=15.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"ElevenLabs sound-generation request failed: {type(exc).__name__}") from exc

    if response.status_code >= 400:
        detail = response.text[:600].replace(cfg.elevenlabs_api_key, "[REDACTED]")
        raise RuntimeError(f"ElevenLabs sound-generation failed ({response.status_code}): {detail}")
    if not response.content:
        raise RuntimeError("ElevenLabs returned an empty sound-effect response.")

    output_dir = cfg.media_dir / "audio"
    return persist_audio_asset(output_dir, "sfx", response.content)


async def generate_episode_sound_effects(
    plan: EpisodePlan,
    *,
    max_effects: int = 60,
    prompt_influence: float = 0.5,
) -> list[dict]:
    """Generate SFX cues with local timing scaled onto the normalized shot timeline."""
    cues = []
    shot_offset = 0.0
    normalized_durations = normalized_shot_durations(plan)
    for shot_index, shot in enumerate(plan.shots):
        scale = normalized_durations[shot_index] / shot.duration_hint_seconds
        for cue_index, cue in enumerate(shot.audio_cues):
            cues.append({
                "shot_id": shot.id,
                "shot_index": shot_index,
                "cue_index": cue_index,
                "description": cue.description,
                "start_seconds": round(shot_offset + cue.start_hint_seconds * scale, 3),
                "duration_seconds": min(22.0, max(0.5, cue.duration_hint_seconds * scale)),
                "volume": cue.volume,
                "fade_in_seconds": round(cue.fade_in_seconds * scale, 3),
                "fade_out_seconds": round(cue.fade_out_seconds * scale, 3),
            })
        shot_offset += normalized_durations[shot_index]

    if not cues:
        return []
    if len(cues) > max_effects:
        cues = cues[:max_effects]

    semaphore = asyncio.Semaphore(3)
    generated_paths: list[Path] = []

    async def render_one(item: dict) -> dict:
        async with semaphore:
            path = await generate_sound_effect(
                item["description"],
                duration_seconds=item["duration_seconds"],
                prompt_influence=prompt_influence,
            )
            # Register ownership before this worker can reach another await.
            generated_paths.append(path)
        return {**item, "audio_url": f"/media/audio/{path.name}", "provider": "ElevenLabs", "status": "generated"}

    try:
        results = await asyncio.gather(
            *(render_one(item) for item in cues), return_exceptions=True
        )
    except BaseException:
        # Completed workers may have published files before gather was cancelled.
        cleanup_generated_audio(generated_paths, get_settings().media_dir / "audio")
        raise

    failures = [result for result in results if isinstance(result, BaseException)]
    if failures:
        cleanup_generated_audio(generated_paths, get_settings().media_dir / "audio")
        raise failures[0]
    return results
