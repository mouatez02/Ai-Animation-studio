"""Provider-neutral contracts and runtime capability detection.

Concrete cloud adapters can be added without coupling the production agent to a
single vendor. This module deliberately reports unavailable integrations as such;
it never substitutes placeholder media and labels it as generated output.
"""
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

    steps: list[str] = []
    if not has_llm:
        steps.append("Configure LLM_BASE_URL, GEMINI_API_KEY (or LLM_API_KEY) and LLM_MODEL for full episode planning.")
    steps.append("Choose and configure an image-generation provider before character and environment assets can be generated.")
    if not piper_ready:
        steps.append("Install Piper and set PIPER_VOICE_MODEL to a compatible downloaded voice model to enable local speech synthesis.")
    steps.append("Connect an audio-generation provider for original music, ambience and sound effects.")
    steps.append("Implement and configure the 2D shot renderer; FFmpeg alone only assembles media and does not animate characters.")
    if not ffmpeg_ready:
        steps.append("Install FFmpeg and make sure its executable is available on PATH for MP4 assembly.")

    return CapabilityReport(
        planning=_cap("OpenAI-compatible chat completion", "ready" if has_llm else "not_configured",
                      "LLM credentials and model are configured." if has_llm else "No LLM endpoint is configured; the planner uses its minimal fallback."),
        image_generation=_cap("Not selected", "not_configured", "No image provider adapter is connected yet."),
        speech_generation=_cap("Piper", "ready" if piper_ready else ("missing_dependency" if not piper_installed else "not_configured"),
                               "Piper executable and voice model are available." if piper_ready else "Piper executable or a valid voice model is missing."),
        audio_generation=_cap("Not selected", "not_configured", "No music or sound-effect generation adapter is connected yet."),
        animation_rendering=_cap("2D shot renderer", "not_configured", "The current prototype renderer is not yet connected to the episode shot-plan pipeline."),
        final_video=_cap("FFmpeg", "ready" if ffmpeg_ready else "missing_dependency",
                         "FFmpeg is available for media assembly." if ffmpeg_ready else "FFmpeg was not found on PATH."),
        next_setup_steps=steps,
    )
