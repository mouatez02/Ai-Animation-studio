"""ElevenLabs text-to-speech adapter and episode dialogue batching."""
import asyncio
import base64
import uuid
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.models.production import EpisodePlan, normalized_shot_durations


async def synthesize_with_elevenlabs(
    text: str,
    *,
    voice_id: str,
    model_id: str = "eleven_multilingual_v2",
    output_format: str = "mp3_44100_128",
) -> Path:
    cfg = get_settings()
    if not cfg.elevenlabs_api_key:
        raise RuntimeError("ElevenLabs is not configured. Set ELEVENLABS_API_KEY in .env.")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": cfg.elevenlabs_api_key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }
    payload = {"text": text, "model_id": model_id}
    timeout = httpx.Timeout(90.0, connect=15.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                url,
                params={"output_format": output_format},
                headers=headers,
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"ElevenLabs network request failed: {type(exc).__name__}") from exc

    if response.status_code >= 400:
        detail = response.text[:600].replace(cfg.elevenlabs_api_key, "[REDACTED]")
        raise RuntimeError(f"ElevenLabs request failed ({response.status_code}): {detail}")

    if not response.content:
        raise RuntimeError("ElevenLabs returned an empty audio response.")

    output_dir = cfg.media_dir / "audio"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"voice-{uuid.uuid4().hex[:12]}.mp3"
    output_path.write_bytes(response.content)
    return output_path



async def synthesize_with_elevenlabs_alignment(
    text: str,
    *,
    voice_id: str,
    model_id: str = "eleven_multilingual_v2",
    output_format: str = "mp3_44100_128",
) -> dict:
    """Generate speech and retain provider character alignment for completeness QC."""
    cfg = get_settings()
    if not cfg.elevenlabs_api_key:
        raise RuntimeError("ElevenLabs is not configured. Set ELEVENLABS_API_KEY in .env.")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps"
    headers = {"xi-api-key": cfg.elevenlabs_api_key, "Accept": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=15)) as client:
            response = await client.post(
                url,
                params={"output_format": output_format},
                headers=headers,
                json={"text": text, "model_id": model_id},
            )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"ElevenLabs aligned speech request failed: {type(exc).__name__}") from exc

    if response.status_code >= 400:
        detail = response.text[:600].replace(cfg.elevenlabs_api_key, "[REDACTED]")
        raise RuntimeError(f"ElevenLabs aligned speech failed ({response.status_code}): {detail}")
    try:
        data = response.json()
        audio_bytes = base64.b64decode(data["audio_base64"], validate=True)
        alignment = data.get("normalized_alignment") or data.get("alignment") or {}
        characters = alignment["characters"]
        starts = alignment["character_start_times_seconds"]
        ends = alignment["character_end_times_seconds"]
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("ElevenLabs response did not contain valid audio and character alignment.") from exc
    if not audio_bytes or not characters or len(characters) != len(starts) or len(starts) != len(ends):
        raise RuntimeError("ElevenLabs returned empty or inconsistent audio alignment.")

    output_dir = cfg.media_dir / "audio"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"voice-aligned-{uuid.uuid4().hex[:12]}.mp3"
    output_path.write_bytes(audio_bytes)
    return {"path": output_path, "aligned_text": "".join(characters)}


async def synthesize_episode_dialogue(
    plan: EpisodePlan,
    voice_assignments: dict[str, str],
    *,
    narrator_voice_id: str | None = None,
    model_id: str = "eleven_multilingual_v2",
    output_format: str = "mp3_44100_128",
) -> list[dict]:
    """Synthesize dialogue with stable speaker mapping and normalized timeline offsets."""
    character_ids = {character.id for character in plan.characters}
    unknown_ids = set(voice_assignments) - character_ids
    if unknown_ids:
        raise ValueError(f"Voice assignments contain unknown character IDs: {', '.join(sorted(unknown_ids))}")

    dialogue_items = []
    shot_offset = 0.0
    normalized_durations = normalized_shot_durations(plan)
    for shot_index, shot in enumerate(plan.shots):
        scale = normalized_durations[shot_index] / shot.duration_hint_seconds
        if shot.narration.strip():
            if not narrator_voice_id:
                raise ValueError("A narrator voice ID is required because the episode contains narration.")
            dialogue_items.append({
                "order": len(dialogue_items),
                "track_type": "narration",
                "shot_id": shot.id,
                "shot_index": shot_index,
                "line_index": -1,
                "character_id": None,
                "text": shot.narration,
                "delivery": "storyteller",
                "shot_start_seconds": round(shot_offset, 3),
                "start_hint_seconds": round(shot_offset + shot.narration_start_hint_seconds * scale, 3),
                "voice_id": narrator_voice_id,
                "shot_end_seconds": round(shot_offset + normalized_durations[shot_index], 3),
            })
        for line_index, line in enumerate(shot.dialogue):
            voice_id = voice_assignments.get(line.character_id)
            if not voice_id:
                raise ValueError(f"Missing voice assignment for character '{line.character_id}'.")
            dialogue_items.append({
                "order": len(dialogue_items),
                "track_type": "character_dialogue",
                "shot_id": shot.id,
                "shot_index": shot_index,
                "line_index": line_index,
                "character_id": line.character_id,
                "text": line.text,
                "delivery": line.delivery,
                "shot_start_seconds": round(shot_offset, 3),
                "start_hint_seconds": round(shot_offset + line.start_hint_seconds * scale, 3),
                "voice_id": voice_id,
                "shot_end_seconds": round(shot_offset + normalized_durations[shot_index], 3),
                "allow_same_speaker_overlap": line.allow_same_speaker_overlap,
            })
        shot_offset += normalized_durations[shot_index]

    if not dialogue_items:
        raise ValueError("The episode plan contains no narration or dialogue lines.")

    semaphore = asyncio.Semaphore(3)

    async def render_one(item: dict) -> dict:
        async with semaphore:
            generated = await synthesize_with_elevenlabs_alignment(
                item["text"],
                voice_id=item["voice_id"],
                model_id=model_id,
                output_format=output_format,
            )
        path = generated["path"]
        return {
            **item,
            "audio_url": f"/media/audio/{path.name}",
            "aligned_text": generated["aligned_text"],
            "model_id": model_id,
            "format": output_format,
            "status": "generated",
        }

    return await asyncio.gather(*(render_one(item) for item in dialogue_items))
