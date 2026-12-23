"""ElevenLabs text-to-speech adapter and episode dialogue batching."""
import asyncio
import base64
import math
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.models.production import EpisodePlan, normalized_shot_durations
from app.services.media_storage import cleanup_generated_audio, persist_audio_asset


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
    return persist_audio_asset(output_dir, "voice", response.content)


async def synthesize_with_elevenlabs_alignment(
    text: str,
    *,
    voice_id: str,
    model_id: str = "eleven_multilingual_v2",
    output_format: str = "mp3_44100_128",
) -> tuple[Path, dict]:
    """Generate the same speech payload with provider character timing metadata."""
    cfg = get_settings()
    if not cfg.elevenlabs_api_key:
        raise RuntimeError("ElevenLabs is not configured. Set ELEVENLABS_API_KEY in .env.")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps"
    headers = {
        "xi-api-key": cfg.elevenlabs_api_key,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    timeout = httpx.Timeout(120.0, connect=15.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                url,
                params={"output_format": output_format},
                headers=headers,
                json={"text": text, "model_id": model_id},
            )
    except httpx.HTTPError as exc:
        raise RuntimeError(
            f"ElevenLabs aligned speech request failed: {type(exc).__name__}"
        ) from exc

    if response.status_code >= 400:
        detail = response.text[:600].replace(cfg.elevenlabs_api_key, "[REDACTED]")
        raise RuntimeError(
            f"ElevenLabs aligned speech failed ({response.status_code}): {detail}"
        )

    try:
        data = response.json()
        if not isinstance(data, dict):
            raise TypeError("ElevenLabs response must be a JSON object.")
        audio_bytes = base64.b64decode(data["audio_base64"], validate=True)
        alignment = data.get("normalized_alignment") or data.get("alignment") or {}
        if not isinstance(alignment, dict):
            raise TypeError("ElevenLabs alignment must be a JSON object.")
        characters = alignment["characters"]
        starts = alignment["character_start_times_seconds"]
        ends = alignment["character_end_times_seconds"]
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(
            "ElevenLabs response did not contain valid audio and character alignment."
        ) from exc
    if not audio_bytes:
        raise RuntimeError("ElevenLabs returned an empty audio payload.")
    if (
        not isinstance(characters, list)
        or not isinstance(starts, list)
        or not isinstance(ends, list)
        or not characters
        or len(characters) != len(starts)
        or len(starts) != len(ends)
    ):
        raise RuntimeError("ElevenLabs returned empty or inconsistent character alignment.")

    previous_start = previous_end = -math.inf
    for character, raw_start, raw_end in zip(characters, starts, ends):
        if not isinstance(character, str) or not character:
            raise RuntimeError("ElevenLabs returned invalid alignment characters.")
        try:
            start, end = float(raw_start), float(raw_end)
        except (TypeError, ValueError) as exc:
            raise RuntimeError("ElevenLabs returned non-numeric alignment timestamps.") from exc
        if (
            not math.isfinite(start)
            or not math.isfinite(end)
            or start < 0
            or end < start
            or start < previous_start
            or end < previous_end
        ):
            raise RuntimeError("ElevenLabs returned invalid or non-monotonic alignment timestamps.")
        previous_start, previous_end = start, end

    output_dir = cfg.media_dir / "audio"
    output_path = persist_audio_asset(output_dir, "voice", audio_bytes)
    return output_path, {
        "character_count": len(characters),
        "duration_seconds": max(float(value) for value in ends),
        "aligned_text": "".join(characters),
    }


async def synthesize_episode_dialogue(
    plan: EpisodePlan,
    voice_assignments: dict[str, str],
    *,
    narrator_voice_id: str | None = None,
    model_id: str = "eleven_multilingual_v2",
    output_format: str = "mp3_44100_128",
    include_alignment: bool = False,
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
                "allow_same_speaker_overlap": line.allow_same_speaker_overlap,
                "shot_start_seconds": round(shot_offset, 3),
                "start_hint_seconds": round(shot_offset + line.start_hint_seconds * scale, 3),
                "voice_id": voice_id,
            })
        shot_offset += normalized_durations[shot_index]

    if not dialogue_items:
        raise ValueError("The episode plan contains no narration or dialogue lines.")

    semaphore = asyncio.Semaphore(3)
    generated_paths: list[Path] = []

    async def render_one(item: dict) -> dict:
        async with semaphore:
            if include_alignment:
                path, alignment = await synthesize_with_elevenlabs_alignment(
                    item["text"],
                    voice_id=item["voice_id"],
                    model_id=model_id,
                    output_format=output_format,
                )
            else:
                path = await synthesize_with_elevenlabs(
                    item["text"],
                    voice_id=item["voice_id"],
                    model_id=model_id,
                    output_format=output_format,
                )
                alignment = None
            # Register ownership immediately after synthesis returns, before
            # another await can deliver cancellation to this task.
            generated_paths.append(path)
        result = {
            **item,
            "audio_url": f"/media/audio/{path.name}",
            "model_id": model_id,
            "format": output_format,
            "status": "generated",
        }
        if alignment is not None:
            result["provider_alignment"] = alignment
        return result

    try:
        results = await asyncio.gather(
            *(render_one(item) for item in dialogue_items), return_exceptions=True
        )
    except BaseException:
        # gather cancellation propagates to unfinished children, but completed
        # children may already have published files whose results are discarded.
        cleanup_generated_audio(generated_paths, get_settings().media_dir / "audio")
        raise

    failures = [result for result in results if isinstance(result, BaseException)]
    if failures:
        cleanup_generated_audio(generated_paths, get_settings().media_dir / "audio")
        raise failures[0]
    return results
