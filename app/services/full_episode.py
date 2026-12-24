"""End-to-end episode production orchestration."""
from pathlib import Path

from app.core.config import get_settings
from app.models.episode_assets import EpisodeAssetGenerationRequest
from app.models.episode_shot_render import EpisodeShotRenderRequest
from app.models.episode_render import EpisodeRenderRequest, ShotRenderInput
from app.models.full_episode import FullEpisodeProductionRequest
from app.services.production_agent import EpisodeProductionAgent
from app.services.episode_assets import generate_episode_asset_pack
from app.services.background_removal import remove_image_background
from app.services.episode_shot_render import render_episode_shots
from app.services.episode_audio import produce_episode_audio_with_lipsync
from app.services.episode_render import render_episode_async
from app.models.render_quality import RenderQualityRequest
from app.services.render_quality import inspect_render
from app.services.visual_asset_qc import inspect_episode_visual_assets
from app.services.shot_composition_qc import inspect_shot_composition
from app.services.plan_integrity_qc import inspect_episode_plan_integrity
from app.services.audio_preflight_qc import inspect_episode_audio_preflight
from app.services.speech_continuity_qc import inspect_episode_speech_continuity
from app.services.media_storage import cleanup_generated_audio, cleanup_generated_images


def _cleanup_rendered_shots(rendered_shots, render_dir: Path) -> None:
    """Remove only generated shot MP4s owned by this failed episode attempt."""
    root = render_dir.resolve()
    for shot in rendered_shots:
        url = shot.video_url
        if not isinstance(url, str) or not url.startswith("/media/renders/"):
            continue
        filename = url.removeprefix("/media/renders/")
        if not filename or "/" in filename or "\\" in filename:
            continue
        candidate = root / filename
        if candidate.is_symlink():
            continue
        path = candidate.resolve()
        if path.parent != root or path.suffix.lower() != ".mp4":
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError:
            # Preserve the original render failure; cleanup is best-effort.
            pass



def _cleanup_final_episode_outputs(final: dict, media_dir: Path) -> None:
    """Remove only the final MP4/SRT returned by this episode assembly attempt."""
    targets = (
        (final.get("video_url"), "/media/renders/", media_dir / "renders", ".mp4"),
        (final.get("subtitle_url"), "/media/captions/", media_dir / "captions", ".srt"),
    )
    for url, prefix, directory, suffix in targets:
        if not isinstance(url, str) or not url.startswith(prefix):
            continue
        filename = url.removeprefix(prefix)
        if not filename or "/" in filename or "\\" in filename:
            continue
        try:
            root = directory.resolve()
            candidate = root / filename
            if candidate.is_symlink():
                continue
            path = candidate.resolve()
            if path.parent != root or path.suffix.lower() != suffix:
                continue
            path.unlink(missing_ok=True)
        except OSError:
            # Cleanup must never replace the original quality-inspection error.
            pass


async def produce_episode(request: FullEpisodeProductionRequest) -> dict:
    """Run planning, asset generation, cutouts, shot rendering, audio and final assembly."""
    plan = await EpisodeProductionAgent().plan(request.episode)
    plan_integrity = inspect_episode_plan_integrity(plan)
    if not plan_integrity["passed"]:
        failures = "; ".join(
            f"{item['code']}: {item['message']}"
            for item in plan_integrity["issues"]
            if item["severity"] == "error"
        )
        raise RuntimeError("Episode plan integrity preflight failed: " + failures)

    audio_preflight = inspect_episode_audio_preflight(
        plan, request.voice_assignments, request.narrator_voice_id
    )
    if not audio_preflight["passed"]:
        failures = "; ".join(
            f"{item['code']}: {item['message']}" for item in audio_preflight["issues"]
        )
        raise RuntimeError("Episode audio preflight failed: " + failures)

    speech_continuity = inspect_episode_speech_continuity(
        plan, request.voice_assignments, request.narrator_voice_id
    )
    if not speech_continuity["passed"]:
        failures = "; ".join(
            f"{item['code']}: {item['message']}"
            for item in speech_continuity["issues"]
            if item["severity"] == "error"
        )
        raise RuntimeError("Episode speech continuity preflight failed: " + failures)

    assets = await generate_episode_asset_pack(EpisodeAssetGenerationRequest(
        plan=plan,
        workflow=request.workflow,
        positive_node_id=request.positive_node_id,
        negative_node_id=request.negative_node_id,
        positive_input=request.positive_input,
        negative_input=request.negative_input,
        server_url=request.server_url,
        timeout_seconds=request.image_timeout_seconds,
        include_locations=True,
    ))

    visual_urls = [
        url
        for asset in assets.generated_assets
        for url in (asset.file_url, asset.preview_url)
    ]
    cutout_urls = []
    try:
        if assets.failures:
            raise RuntimeError("Visual asset generation was incomplete: " + "; ".join(assets.failures[:8]))

        cutouts = {}
        for asset in assets.generated_assets:
            if asset.kind != "character":
                continue
            source_name = asset.file_url.rsplit("/", 1)[-1]
            cutout = remove_image_background(source_name)
            cutout_urls.extend(
                url for url in (cutout.get("file_url"), cutout.get("preview_url"))
                if isinstance(url, str)
            )
            cutouts[asset.asset_id] = cutout["file_url"].rsplit("/", 1)[-1]

        visual_qc = inspect_episode_visual_assets(plan, assets, cutouts)
        if not visual_qc["passed"]:
            raise RuntimeError("Pre-render visual asset QC failed: " + "; ".join(visual_qc["failures"][:8]))
        composition_qc = inspect_shot_composition(plan, cutouts, request.width, request.height)
        if not composition_qc["passed"]:
            raise RuntimeError("Pre-render composition QC failed: " + "; ".join(composition_qc["failures"][:8]))

        audio = await produce_episode_audio_with_lipsync(
            plan,
            request.voice_assignments,
            narrator_voice_id=request.narrator_voice_id,
            mouth_positions=request.mouth_positions,
            max_effects=request.max_effects,
            prompt_influence=request.prompt_influence,
            normalize=True,
        )
    except BaseException:
        cleanup_generated_images(visual_urls + cutout_urls, get_settings().media_dir / "assets")
        raise

    shot_result = None
    try:
        shot_result = render_episode_shots(EpisodeShotRenderRequest(
            plan=plan,
            assets=assets,
            character_cutouts=cutouts,
            character_lip_sync_cues=audio["character_lip_sync_cues"],
            character_face_positions=request.mouth_positions,
            fps=request.fps,
            width=request.width,
            height=request.height,
        ))
        if shot_result.failures or shot_result.rendered_count != len(plan.shots):
            if shot_result.failures:
                raise RuntimeError("One or more shots could not be rendered: " + "; ".join(shot_result.failures[:8]))
            raise RuntimeError(
                f"Only {shot_result.rendered_count} of {len(plan.shots)} shots were rendered; final assembly stopped."
            )
    
        shot_inputs = []
        rendered_by_id = {item.shot_id: item for item in shot_result.rendered_shots}
        for shot in plan.shots:
            rendered = rendered_by_id[shot.id]
            shot_inputs.append(ShotRenderInput(
                shot_id=shot.id,
                video_url=rendered.video_url,
                duration_seconds=rendered.duration_seconds,
                captions=shot.captions,
            ))
        final = await render_episode_async(EpisodeRenderRequest(
            title=plan.title,
            shots=shot_inputs,
            fps=request.fps,
            width=request.width,
            height=request.height,
            audio_url=audio["audio_url"],
        ))
        try:
            quality = inspect_render(RenderQualityRequest(
                video_url=final["video_url"],
                subtitle_url=final["subtitle_url"],
                expected_duration_seconds=final["duration_seconds"],
                expected_width=request.width,
                expected_height=request.height,
                expected_fps=request.fps,
            ))
            if not quality["passed"]:
                failed = "; ".join(f"{item['name']}: {item['details']}" for item in quality["checks"] if not item["passed"])
                raise RuntimeError("Final episode quality check failed: " + failed)
        except Exception:
            _cleanup_final_episode_outputs(final, get_settings().media_dir)
            raise
    
    
    except BaseException:
        if shot_result is not None:
            _cleanup_rendered_shots(
                shot_result.rendered_shots,
                get_settings().media_dir / "renders",
            )
        cleanup_generated_images(visual_urls + cutout_urls, get_settings().media_dir / "assets")
        cleanup_generated_audio(
            [
                url.removeprefix("/media/audio/")
                for url in audio.get("generated_audio_urls", [])
                if isinstance(url, str) and url.startswith("/media/audio/")
            ],
            get_settings().media_dir / "audio",
        )
        raise

    return {
        "title": plan.title,
        "plan": plan,
        "assets_generated": assets.generated_count,
        "character_cutouts": len(cutouts),
        "shots_rendered": shot_result.rendered_count,
        "audio_url": audio["audio_url"],
        "voice_track_count": audio["voice_track_count"],
        "sound_effect_count": audio["sound_effect_count"],
        "video_url": final["video_url"],
        "subtitle_url": final["subtitle_url"],
        "duration_seconds": final["duration_seconds"],
        "resolution": final["resolution"],
        "quality_check": quality,
        "visual_asset_check": visual_qc,
        "composition_check": composition_qc,
        "plan_integrity_check": plan_integrity,
        "audio_preflight_check": audio_preflight,
        "speech_continuity_check": speech_continuity,
        "post_synthesis_speech_check": audio["post_synthesis_speech_check"],
        "pre_mix_track_balance_check": audio["pre_mix_track_balance_check"],
        "post_mix_audio_check": audio["post_mix_audio_check"],
        "notes": [
            "This pipeline requires ComfyUI, ElevenLabs, FFmpeg and the optional rembg[cpu] package.",
            "Character cutouts are automatically extracted from generated character reference images; inspect cutout quality.",
            "Character dialogue uses aligned speech cues and generated six-shape mouth overlays; non-neutral AI expressions add procedural eye/brow overlays. Inspect facial placement per character because default offsets may need calibration.",
            "No music is generated or mixed; the audio contains narration, character dialogue and story-specific SFX only.",
        ],
    }
