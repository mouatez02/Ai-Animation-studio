"""Provider-neutral contracts and runtime capability detection."""
from pathlib import Path
import shutil
from typing import Protocol

from app.core.config import get_settings
from app.models.capabilities import CapabilityReport, ProviderCapability


class ImageGenerationProvider(Protocol):
    async def generate_image(self, prompt: str, *, reference_images: list[Path] | None = None) -> Path: ...


class SpeechGenerationProvider(Protocol):
    async def synthesize(self, text: str, *, voice_id: str, output_path: Path) -> Path: ...


class AudioGenerationProvider(Protocol):
    async def generate_audio(self, prompt: str, *, kind: str, duration_seconds: float, output_path: Path) -> Path: ...


class AnimationRenderer(Protocol):
    async def render_shot(self, shot_id: str, *, assets: list[Path], output_path: Path) -> Path: ...


def _cap(provider: str, state: str, detail: str) -> ProviderCapability:
    return ProviderCapability(provider=provider, state=state, available=state == "ready", detail=detail)


def get_capability_report() -> CapabilityReport:
    cfg = get_settings()
    api_key = cfg.gemini_api_key or cfg.llm_api_key
    has_llm = bool(cfg.llm_base_url and api_key and cfg.llm_model)
    piper_path = Path(cfg.piper_executable)
    piper_installed = piper_path.is_file() or shutil.which(cfg.piper_executable) is not None
    piper_ready = piper_installed and bool(cfg.piper_voice_model) and Path(cfg.piper_voice_model).is_file()
    ffmpeg_ready = shutil.which("ffmpeg") is not None
    elevenlabs_ready = bool(cfg.elevenlabs_api_key)
    gemini_image_ready = bool(cfg.gemini_api_key and cfg.gemini_image_model)

    steps: list[str] = []
    if not has_llm:
        steps.append("Configure LLM_BASE_URL, GEMINI_API_KEY (or LLM_API_KEY) and LLM_MODEL for full episode planning.")
    if not gemini_image_ready:
        steps.append("Set GEMINI_IMAGE_MODEL to an image-generation model available to your Gemini account to generate character, location and shot images.")
    if not elevenlabs_ready and not piper_ready:
        steps.append("Set ELEVENLABS_API_KEY for cloud speech generation, or configure Piper with a downloaded local voice model.")
    if not piper_ready:
        steps.append("Optional: install Piper and set PIPER_VOICE_MODEL to a compatible downloaded voice model.")
    steps.append("ElevenLabs handles speech and SFX; no music generation is part of this product.")
    steps.append("Implement and configure the 2D shot renderer; FFmpeg alone only assembles media and does not animate characters.")
    if not ffmpeg_ready:
        steps.append("Install FFmpeg and make sure its executable is available on PATH for MP4 assembly.")

    if elevenlabs_ready:
        speech_provider = _cap("ElevenLabs", "ready", "ElevenLabs API key is configured; live synthesis is available subject to account access and quota.")
    elif piper_ready:
        speech_provider = _cap("Piper", "ready", "Piper executable and voice model are available.")
    else:
        speech_provider = _cap("ElevenLabs / Piper", "not_configured", "Configure ELEVENLABS_API_KEY or a local Piper voice model.")

    return CapabilityReport(
        planning=_cap("OpenAI-compatible chat completion", "ready" if has_llm else "not_configured",
                      "LLM credentials and model are configured." if has_llm else "No LLM endpoint is configured; the planner uses its minimal fallback."),
        image_generation=_cap("Google Gemini", "ready" if gemini_image_ready else "not_configured", "Gemini image generation is configured." if gemini_image_ready else "Set GEMINI_API_KEY and GEMINI_IMAGE_MODEL to enable image generation."),
        speech_generation=speech_provider,
        audio_generation=_cap("ElevenLabs Sound Effects", "ready" if elevenlabs_ready else "not_configured", "Story-specific SFX generation is configured; music is intentionally excluded." if elevenlabs_ready else "Set ELEVENLABS_API_KEY to enable story-specific sound effects."),
        animation_rendering=_cap("2D shot renderer", "not_configured", "The current prototype renderer is not yet connected to the episode shot-plan pipeline."),
        final_video=_cap("FFmpeg", "ready" if ffmpeg_ready else "missing_dependency",
                         "FFmpeg is available for media assembly." if ffmpeg_ready else "FFmpeg was not found on PATH."),
        next_setup_steps=steps,
    )
