"""End-to-end episode production orchestration."""
from app.models.production import EpisodeRequest
from app.models.episode_assets import EpisodeAssetGenerationRequest
from app.models.episode_shot_render import EpisodeShotRenderRequest
from app.models.episode_render import EpisodeRenderRequest, ShotRenderInput
from app.models.sound_effects import EpisodeAudioProductionRequest
from app.services.production_agent import EpisodeProductionAgent
from app.services.episode_assets import generate_episode_asset_pack
from app.services.background_removal import remove_image_background
from app.services.episode_shot_render import render_episode_shots
from app.services.episode_audio import produce_episode_audio
from app.services.episode_render import render_episode


async def produce_episode(request) -> dict:
    """Run planning, asset generation, cutouts, shot rendering, audio and final assembly."""
    plan = await EpisodeProductionAgent().plan(request.episode)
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

    if assets.failures:
        raise RuntimeError("Visual asset generation was incomplete: " + "; ".join(assets.failures[:8]))

    cutouts = {}
    for asset in assets.generated_assets:
        if asset.kind != "character":
            continue
        source_name = asset.file_url.rsplit("/", 1)[-1]
        cutout = remove_image_background(source_name)
        cutouts[asset.asset_id] = cutout["file_url"].rsplit("/", 1)[-1]

    shot_result = render_episode_shots(EpisodeShotRenderRequest(
        plan=plan,
        assets=assets,
        character_cutouts=cutouts,
        fps=request.fps,
        width=request.width,
        height=request.height,
    ))
    if shot_result.failures:
        raise RuntimeError("One or more shots could not be rendered: " + "; ".join(shot_result.failures[:8]))
    if shot_result.rendered_count != len(plan.shots):
        raise RuntimeError(
            f"Only {shot_result.rendered_count} of {len(plan.shots)} shots were rendered; final assembly stopped."
        )

    audio = await produce_episode_audio(
        plan,
        request.voice_assignments,
        narrator_voice_id=request.narrator_voice_id,
        max_effects=request.max_effects,
        prompt_influence=request.prompt_influence,
        normalize=True,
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
    final = render_episode(EpisodeRenderRequest(
        title=plan.title,
        shots=shot_inputs,
        fps=request.fps,
        width=request.width,
        height=request.height,
        audio_url=audio["audio_url"],
    ))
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
        "notes": [
            "This pipeline requires ComfyUI, ElevenLabs, FFmpeg and the optional rembg[cpu] package.",
            "Character cutouts are automatically extracted from generated character reference images; inspect cutout quality.",
            "The current shot compositor uses whole-character cutouts and procedural body motion. Detailed facial acting and per-character viseme overlays are not yet automatically composited into these shots.",
            "No music is generated or mixed; the audio contains narration, character dialogue and story-specific SFX only.",
        ],
    }
