"""Concrete adapters connecting the durable executor to real episode services.

The legacy produce_episode function remains untouched. This factory is the
opt-in durable equivalent, with one persisted boundary per production stage.
"""
from __future__ import annotations

from typing import Any

from app.models.episode_assets import EpisodeAssetGenerationRequest, EpisodeAssetGenerationResponse
from app.models.production import EpisodePlan
from app.models.episode_shot_render import EpisodeShotRenderRequest
from app.models.episode_render import EpisodeRenderRequest, ShotRenderInput
from app.models.full_episode import FullEpisodeProductionRequest
from app.models.render_quality import RenderQualityRequest
from app.services.production_agent import EpisodeProductionAgent
from app.services.episode_assets import generate_episode_asset_pack
from app.services.background_removal import remove_image_background
from app.services.episode_shot_render import render_episode_shots
from app.services.episode_audio import produce_episode_audio_with_lipsync
from app.services.episode_render import render_episode_async
from app.services.render_quality import inspect_render
from app.services.visual_asset_qc import inspect_episode_visual_assets
from app.services.shot_composition_qc import inspect_shot_composition
from app.services.plan_integrity_qc import inspect_episode_plan_integrity
from app.services.audio_preflight_qc import inspect_episode_audio_preflight
from app.services.speech_continuity_qc import inspect_episode_speech_continuity


def _model(model_type, value):
    return model_type.model_validate(value)


def build_episode_stage_handlers(
    request: FullEpisodeProductionRequest,
) -> dict[str, Any]:
    """Build the eight real production handlers for a validated request.

    The handlers are intentionally side-effecting service calls, not mocked
    placeholders. Every handler consumes only persisted prior-stage payloads;
    the request is captured as immutable job input.
    """
    async def episode_planning(previous):
        plan = await EpisodeProductionAgent().plan(request.episode)
        return plan.model_dump(mode="json")

    def plan_preflight(previous):
        plan = _model(EpisodePlan, previous["episode_planning"])
        integrity = inspect_episode_plan_integrity(plan)
        if not integrity["passed"]:
            failures = "; ".join(
                f"{item['code']}: {item['message']}"
                for item in integrity["issues"] if item["severity"] == "error"
            )
            raise RuntimeError("Episode plan integrity preflight failed: " + failures)

        audio = inspect_episode_audio_preflight(
            plan, request.voice_assignments, request.narrator_voice_id
        )
        if not audio["passed"]:
            failures = "; ".join(
                f"{item['code']}: {item['message']}" for item in audio["issues"]
            )
            raise RuntimeError("Episode audio preflight failed: " + failures)

        continuity = inspect_episode_speech_continuity(
            plan, request.voice_assignments, request.narrator_voice_id
        )
        if not continuity["passed"]:
            failures = "; ".join(
                f"{item['code']}: {item['message']}"
                for item in continuity["issues"] if item["severity"] == "error"
            )
            raise RuntimeError("Episode speech continuity preflight failed: " + failures)
        return {
            "plan_integrity_check": integrity,
            "audio_preflight_check": audio,
            "speech_continuity_check": continuity,
        }

    async def visual_asset_generation(previous):
        plan = previous["episode_planning"]
        assets = await generate_episode_asset_pack(EpisodeAssetGenerationRequest(
            plan=_model(EpisodePlan, plan),
            workflow=request.workflow,
            positive_node_id=request.positive_node_id,
            negative_node_id=request.negative_node_id,
            positive_input=request.positive_input,
            negative_input=request.negative_input,
            server_url=request.server_url,
            timeout_seconds=request.image_timeout_seconds,
            include_locations=True,
        ))
        return assets.model_dump(mode="json")

    def visual_asset_preflight(previous):
        plan = _model(EpisodePlan, previous["episode_planning"])
        assets = _model(EpisodeAssetGenerationResponse, previous["visual_asset_generation"])
        if assets.failures:
            raise RuntimeError(
                "Visual asset generation was incomplete: " + "; ".join(assets.failures[:8])
            )
        cutouts = {}
        cutout_artifacts = []
        for asset in assets.generated_assets:
            if asset.kind != "character":
                continue
            source_name = asset.file_url.rsplit("/", 1)[-1]
            cutout = remove_image_background(source_name)
            cutouts[asset.asset_id] = cutout["file_url"].rsplit("/", 1)[-1]
            cutout_artifacts.extend(
                url for url in (cutout.get("file_url"), cutout.get("preview_url"))
                if isinstance(url, str)
            )

        visual_qc = inspect_episode_visual_assets(plan, assets, cutouts)
        if not visual_qc["passed"]:
            raise RuntimeError(
                "Pre-render visual asset QC failed: " + "; ".join(visual_qc["failures"][:8])
            )
        composition_qc = inspect_shot_composition(
            plan, cutouts, request.width, request.height
        )
        if not composition_qc["passed"]:
            raise RuntimeError(
                "Pre-render composition QC failed: "
                + "; ".join(composition_qc["failures"][:8])
            )
        return {
            "character_cutouts": cutouts,
            "character_cutout_artifacts": cutout_artifacts,
            "visual_asset_check": visual_qc,
            "composition_check": composition_qc,
        }

    async def audio_generation(previous):
        return await produce_episode_audio_with_lipsync(
            _model(EpisodePlan, previous["episode_planning"]),
            request.voice_assignments,
            narrator_voice_id=request.narrator_voice_id,
            mouth_positions=request.mouth_positions,
            max_effects=request.max_effects,
            prompt_influence=request.prompt_influence,
            normalize=True,
        )

    def shot_rendering(previous):
        plan = _model(EpisodePlan, previous["episode_planning"])
        assets = _model(EpisodeAssetGenerationResponse, previous["visual_asset_generation"])
        cutouts = previous["visual_asset_preflight"]["character_cutouts"]
        audio = previous["audio_generation"]
        result = render_episode_shots(EpisodeShotRenderRequest(
            plan=plan,
            assets=assets,
            character_cutouts=cutouts,
            character_lip_sync_cues=audio["character_lip_sync_cues"],
            character_face_positions=request.mouth_positions,
            fps=request.fps,
            width=request.width,
            height=request.height,
        ))
        if result.failures or result.rendered_count != len(plan.shots):
            details = "; ".join(result.failures[:8]) if result.failures else (
                f"Only {result.rendered_count} of {len(plan.shots)} shots were rendered"
            )
            raise RuntimeError("Shot rendering incomplete: " + details)
        return result.model_dump(mode="json")

    async def final_assembly(previous):
        plan = _model(EpisodePlan, previous["episode_planning"])
        shots = previous["shot_rendering"]
        audio = previous["audio_generation"]
        rendered_by_id = {item["shot_id"]: item for item in shots["rendered_shots"]}
        shot_inputs = [
            ShotRenderInput(
                shot_id=shot.id,
                video_url=rendered_by_id[shot.id]["video_url"],
                duration_seconds=rendered_by_id[shot.id]["duration_seconds"],
                captions=shot.captions,
            )
            for shot in plan.shots
        ]
        return await render_episode_async(EpisodeRenderRequest(
            title=plan.title,
            shots=shot_inputs,
            fps=request.fps,
            width=request.width,
            height=request.height,
            audio_url=audio["audio_url"],
        ))

    def final_quality_control(previous):
        final = previous["final_assembly"]
        quality = inspect_render(RenderQualityRequest(
            video_url=final["video_url"],
            subtitle_url=final["subtitle_url"],
            expected_duration_seconds=final["duration_seconds"],
            expected_width=request.width,
            expected_height=request.height,
            expected_fps=request.fps,
        ))
        if not quality["passed"]:
            failed = "; ".join(
                f"{item['name']}: {item['details']}"
                for item in quality["checks"] if not item["passed"]
            )
            raise RuntimeError("Final episode quality check failed: " + failed)
        plan = _model(EpisodePlan, previous["episode_planning"])
        assets = _model(EpisodeAssetGenerationResponse, previous["visual_asset_generation"])
        shots = previous["shot_rendering"]
        audio = previous["audio_generation"]
        preflight = previous["plan_preflight"]
        visual = previous["visual_asset_preflight"]
        return {
            "title": plan.title,
            "plan": plan,
            "assets_generated": assets.generated_count,
            "character_cutouts": len(visual["character_cutouts"]),
            "shots_rendered": shots["rendered_count"],
            "audio_url": audio["audio_url"],
            "voice_track_count": audio["voice_track_count"],
            "sound_effect_count": audio["sound_effect_count"],
            "video_url": final["video_url"],
            "subtitle_url": final["subtitle_url"],
            "duration_seconds": final["duration_seconds"],
            "resolution": final["resolution"],
            "quality_check": quality,
            "visual_asset_check": visual["visual_asset_check"],
            "composition_check": visual["composition_check"],
            "plan_integrity_check": preflight["plan_integrity_check"],
            "audio_preflight_check": preflight["audio_preflight_check"],
            "speech_continuity_check": preflight["speech_continuity_check"],
            "post_synthesis_speech_check": audio["post_synthesis_speech_check"],
            "pre_mix_track_balance_check": audio["pre_mix_track_balance_check"],
            "post_mix_audio_check": audio["post_mix_audio_check"],
            "notes": [
                "Durable stage execution is enabled; completed stages are reused only after artifact validation.",
                "This pipeline requires ComfyUI, ElevenLabs, FFmpeg and the optional rembg[cpu] package.",
                "No music is generated or mixed; audio contains narration, dialogue and story-specific SFX only.",
            ],
        }

    return {
        "episode_planning": episode_planning,
        "plan_preflight": plan_preflight,
        "visual_asset_generation": visual_asset_generation,
        "visual_asset_preflight": visual_asset_preflight,
        "audio_generation": audio_generation,
        "shot_rendering": shot_rendering,
        "final_assembly": final_assembly,
        "final_quality_control": final_quality_control,
    }
