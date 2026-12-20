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
    payload = {
        "text": text,
        "model_id": model_id,
        "output_format": output_format,
    }
    timeout = httpx.Timeout(90.0, connect=15.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(url, headers=headers, json=payload)
    if response.status_code >= 400:
        # Do not expose request headers or credentials in provider diagnostics.
        detail = response.text[:600].replace(cfg.elevenlabs_api_key, "[REDACTED]")
        raise RuntimeError(f"ElevenLabs request failed ({response.status_code}): {detail}")

    extension = "mp3" if output_format.startswith("mp3_") else "audio"
    output_dir = cfg.media_dir / "audio"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"voice-{uuid.uuid4().hex[:12]}.{extension}"
    output_path.write_bytes(response.content)
    return output_path
