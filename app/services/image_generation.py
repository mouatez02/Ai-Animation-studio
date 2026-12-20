"""Gemini image generation with reusable visual references for episode continuity."""
import asyncio
import base64
import re
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.models.assets import VisualAsset
from app.models.image_generation import EpisodeImageGenerationRequest
from app.services.asset_planner import build_asset_pack
from app.services.asset_processor import prepare_image_asset


def _safe_id(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", value).strip("-_")[:64] or "visual"


def _decode_image_response(payload: dict) -> bytes:
    for candidate in payload.get("candidates", []):
        content = candidate.get("content") or {}
        for part in content.get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data") or {}
            data = inline.get("data")
            mime = inline.get("mimeType") or inline.get("mime_type") or ""
            if data and mime.startswith("image/"):
                try:
                    return base64.b64decode(data, validate=True)
                except (ValueError, TypeError) as exc:
                    raise RuntimeError("Gemini returned invalid base64 image data.") from exc
    feedback = payload.get("promptFeedback") or {}
    reason = feedback.get("blockReason")
    if reason:
        raise RuntimeError(f"Gemini image generation was blocked: {reason}")
    raise RuntimeError("Gemini returned no image. Check that the configured model supports image output.")


async def _generate_image(prompt: str, references: list[Path], *, client: httpx.AsyncClient, api_key: str, model: str) -> bytes:
    parts: list[dict] = [{"text": prompt}]
    for path in references[:4]:
        # Reference images are bounded before being sent to the provider.
        raw = path.read_bytes()
        if len(raw) > 12 * 1024 * 1024:
            raise ValueError(f"Reference image is too large: {path.name}")
        import mimetypes
        mime = mimetypes.guess_type(path.name)[0] or "image/png"
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(raw).decode("ascii")}})
    response = await client.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        params={"key": api_key},
        json={
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
        },
    )
    if response.status_code >= 400:
        detail = response.text[:1000].replace(api_key, "[redacted]")
        raise RuntimeError(f"Gemini image generation failed ({response.status_code}): {detail}")
    return _decode_image_response(response.json())


async def generate_episode_images(request: EpisodeImageGenerationRequest) -> dict:
    cfg = get_settings()
    if not cfg.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is required for Gemini image generation.")
    if not cfg.gemini_image_model:
        raise RuntimeError("Set GEMINI_IMAGE_MODEL to an image-generation model available to your Gemini account.")

    pack = build_asset_pack(request.plan)
    asset_dir = (cfg.media_dir / "assets").resolve()
    asset_dir.mkdir(parents=True, exist_ok=True)
    generated: list[dict] = []
    paths_by_id: dict[str, Path] = {}
    semaphore = asyncio.Semaphore(2)
    timeout = httpx.Timeout(180.0, connect=20.0)

    async with httpx.AsyncClient(timeout=timeout) as client:
        async def create(asset_id: str, kind: str, name: str, prompt: str, refs: list[Path]) -> dict:
            async with semaphore:
                image_bytes = await _generate_image(
                    prompt, refs, client=client, api_key=cfg.gemini_api_key, model=cfg.gemini_image_model
                )
                prepared = prepare_image_asset(image_bytes, asset_id)
                filename = prepared["file_url"].rsplit("/", 1)[-1]
                path = (asset_dir / filename).resolve()
                paths_by_id[asset_id] = path
                return {
                    "asset_id": asset_id,
                    "kind": kind,
                    "name": name,
                    "file_url": prepared["file_url"],
                    "width": prepared["width"],
                    "height": prepared["height"],
                    "reference_asset_ids": [key for key, value in paths_by_id.items() if value in refs],
                }

        base_assets: list[VisualAsset] = []
        if request.generate_characters:
            base_assets.extend(pack.characters)
        if request.generate_locations:
            base_assets.extend(pack.locations)
        # Generate reusable canonical assets first, in a stable order.
        for asset in base_assets:
            generated.append(await create(asset.id, asset.kind, asset.name, asset.generation_prompt, []))

        skipped: list[str] = []
        if request.generate_shots:
            for index, brief in enumerate(pack.shot_briefs):
                if index >= request.max_shots:
                    skipped.extend(item.shot_id for item in pack.shot_briefs[index:])
                    break
                refs = [paths_by_id[item] for item in brief.asset_ids if item in paths_by_id]
                # If a category was deliberately disabled, leave that reference absent.
                generated.append(await create(
                    f"shot-{_safe_id(brief.shot_id)}",
                    "shot",
                    brief.shot_id,
                    brief.composition_prompt + " Create one polished cinematic 16:9 storyboard frame, no text or watermark.",
                    refs,
                ))

    return {
        "title": request.plan.title,
        "provider": "Google Gemini",
        "model": cfg.gemini_image_model,
        "generated_count": len(generated),
        "assets": generated,
        "skipped_shot_ids": skipped,
    }
