"""ElevenLabs text-to-speech adapter."""
import uuid
from pathlib import Path

import httpx

from app.core.config import get_settings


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
