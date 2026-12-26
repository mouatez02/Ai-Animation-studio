from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, File, Form

from app.models.production import EpisodeRequest, EpisodePlan
from app.models.assets import EpisodeAssetPack
from app.models.character_animation import LayeredCharacterRequest
from app.models.lip_sync import LipSyncRequest, LipSyncResponse, AlignedSpeechLipSyncRequest, AlignedSpeechLipSyncResponse
from app.services.lip_sync import analyze_lip_sync, synthesize_aligned_visemes
from app.models.viseme_assets import VisemeAssetRequest, VisemeAssetResponse, CharacterLipSyncRequest, CharacterLipSyncResponse
from app.services.viseme_assets import generate_viseme_assets, create_character_lip_sync
from app.models.full_episode import FullEpisodeProductionRequest, FullEpisodeProductionResponse
from app.services.full_episode import produce_episode
from app.models.speech import SpeechRequest, SpeechResponse, EpisodeSpeechRequest, EpisodeSpeechResponse, AudioMixRequest, AudioMixResponse, VideoAudioMuxRequest, VideoAudioMuxResponse
from app.models.sound_effects import EpisodeSfxRequest, EpisodeSfxResponse, EpisodeAudioProductionRequest, EpisodeAudioProductionResponse
from app.models.schemas import RenderRequest, RenderResponse
from app.models.episode_render import EpisodeRenderRequest, EpisodeRenderResponse
from app.models.capabilities import CapabilityReport
from app.services.asset_planner import build_asset_pack
from app.services.asset_processor import prepare_image_asset
from app.services.animation_engine import render_image_motion
from app.services.character_animation import render_layered_character
from app.services.speech import synthesize_with_elevenlabs, synthesize_episode_dialogue
from app.services.audio_mixer import mix_episode_audio, mux_video_with_audio
from app.services.sound_effects import generate_episode_sound_effects
from app.services.episode_audio import produce_episode_audio
from app.services.episode_render import render_episode
from app.services.production_agent import EpisodeProductionAgent
from app.services.agent import AnimationAgent, demo_spec
from app.services.renderer import render_video
from app.services.provider_registry import get_capability_report
from app.models.vector_scene import VectorSceneRequest, VectorSceneResponse
from app.models.image_generation import ImageGenerationRequest, ImageGenerationResponse
from app.services.vector_scene import render_vector_scene
from app.services.image_generation import generate_image
from app.models.episode_assets import EpisodeAssetGenerationRequest, EpisodeAssetGenerationResponse
from app.services.episode_assets import generate_episode_asset_pack
from app.models.background_removal import BackgroundRemovalRequest, BackgroundRemovalResponse
from app.services.background_removal import remove_image_background
from app.models.shot_composition import ShotCompositionRequest, ShotCompositionResponse
from app.services.shot_compositor import render_composed_shot
from app.models.episode_shot_render import EpisodeShotRenderRequest, EpisodeShotRenderResponse
from app.services.episode_shot_render import render_episode_shots
from app.models.render_quality import RenderQualityRequest, RenderQualityResponse
from app.services.render_quality import inspect_render
from app.core.config import get_settings
from app.services.production_state import ProductionStateStore, ProductionNotFoundError, ProductionStateConflictError
from app.services.durable_episode_jobs import run_durable_episode_job
import time

router = APIRouter()


@router.get("/capabilities", response_model=CapabilityReport)
def capabilities():
    return get_capability_report()


def response_for(spec):
    path = render_video(spec)
    return RenderResponse(
        title=spec.title,
        media_url=f"/media/{path.name}",
        duration_seconds=spec.duration_seconds,
        scene_count=len(spec.scenes),
    )


@router.post("/episodes/plan", response_model=EpisodePlan)
async def plan_episode(request: EpisodeRequest):
    try:
        return await EpisodeProductionAgent().plan(request)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/episodes/assets", response_model=EpisodeAssetPack)
def plan_episode_assets(plan: EpisodePlan):
    return build_asset_pack(plan)


@router.post("/episodes/assets/upload")
async def upload_visual_asset(file: UploadFile = File(...), asset_id: str = Form(...)):
    try:
        data = await file.read(20 * 1024 * 1024 + 1)
        return prepare_image_asset(data, asset_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        await file.close()


@router.post("/episodes/speech", response_model=SpeechResponse)
async def generate_speech(request: SpeechRequest):
    try:
        path = await synthesize_with_elevenlabs(
            request.text,
            voice_id=request.voice_id,
            model_id=request.model_id,
            output_format=request.output_format,
        )
        return SpeechResponse(
            provider="ElevenLabs",
            voice_id=request.voice_id,
            model_id=request.model_id,
            audio_url=f"/media/audio/{path.name}",
            format=request.output_format,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/episodes/speech/batch", response_model=EpisodeSpeechResponse)
async def generate_episode_speech(request: EpisodeSpeechRequest):
    try:
        results = await synthesize_episode_dialogue(
            request.plan,
            request.voice_assignments,
            narrator_voice_id=request.narrator_voice_id,
            model_id=request.model_id,
            output_format=request.output_format,
        )
        return EpisodeSpeechResponse(
            provider="ElevenLabs",
            title=request.plan.title,
            line_count=len(results),
            audio_tracks=results,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/episodes/animate-character")
def animate_character(request: LayeredCharacterRequest):
    try:
        return render_layered_character(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/episodes/animate-still")
def animate_still(
    image_name: str = Form(...),
    duration_seconds: float = Form(5),
    fps: int = Form(24),
    motion: str = Form("slow_zoom"),
):
    try:
        return render_image_motion(image_name, duration_seconds, fps, motion)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/projects/render", response_model=RenderResponse)
async def render(request: RenderRequest):
    try:
        spec = await AnimationAgent().create(request.prompt, request.duration_seconds)
        return response_for(spec)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/projects/render-demo", response_model=RenderResponse)
def render_demo():
    try:
        return response_for(demo_spec())
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/audio/mix", response_model=AudioMixResponse)
def mix_episode_soundtrack(request: AudioMixRequest):
    try:
        return mix_episode_audio(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/audio/mux", response_model=VideoAudioMuxResponse)
def mux_episode_video_audio(request: VideoAudioMuxRequest):
    try:
        return mux_video_with_audio(request.video_url, request.audio_url, request.title)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/sound-effects/generate", response_model=EpisodeSfxResponse)
async def generate_episode_sfx(request: EpisodeSfxRequest):
    try:
        tracks = await generate_episode_sound_effects(
            request.plan,
            max_effects=request.max_effects,
            prompt_influence=request.prompt_influence,
        )
        return EpisodeSfxResponse(
            title=request.plan.title,
            effect_count=len(tracks),
            audio_tracks=tracks,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/audio/produce", response_model=EpisodeAudioProductionResponse)
async def produce_complete_episode_audio(request: EpisodeAudioProductionRequest):
    try:
        return await produce_episode_audio(
            request.plan,
            request.voice_assignments,
            narrator_voice_id=request.narrator_voice_id,
            max_effects=request.max_effects,
            prompt_influence=request.prompt_influence,
            normalize=request.normalize,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/episodes/render", response_model=EpisodeRenderResponse)
def render_complete_episode(request: EpisodeRenderRequest):
    try:
        return render_episode(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/episodes/visual-scene/render", response_model=VectorSceneResponse)
def render_code_driven_scene(request: VectorSceneRequest):
    try:
        return render_vector_scene(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/images/generate", response_model=ImageGenerationResponse)
async def generate_visual_image(request: ImageGenerationRequest):
    try:
        return await generate_image(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/episodes/assets/generate-pack", response_model=EpisodeAssetGenerationResponse)
async def generate_episode_assets(request: EpisodeAssetGenerationRequest):
    try:
        return await generate_episode_asset_pack(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/assets/remove-background", response_model=BackgroundRemovalResponse)
def remove_asset_background(request: BackgroundRemovalRequest):
    try:
        return remove_image_background(request.image_name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/shots/compose", response_model=ShotCompositionResponse)
def compose_episode_shot(request: ShotCompositionRequest):
    try:
        return render_composed_shot(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/shots/render-all", response_model=EpisodeShotRenderResponse)
def render_all_episode_shots(request: EpisodeShotRenderRequest):
    try:
        return render_episode_shots(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/episodes/lip-sync/analyze", response_model=LipSyncResponse)
def analyze_episode_lip_sync(request: LipSyncRequest):
    try:
        return analyze_lip_sync(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/lip-sync/generate-aligned", response_model=AlignedSpeechLipSyncResponse)
async def generate_aligned_lip_sync(request: AlignedSpeechLipSyncRequest):
    try:
        return await synthesize_aligned_visemes(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/lip-sync/viseme-assets", response_model=VisemeAssetResponse)
def create_viseme_artwork(request: VisemeAssetRequest):
    try:
        return generate_viseme_assets(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc



@router.post("/episodes/lip-sync/create", response_model=CharacterLipSyncResponse)
async def create_character_speech_and_lip_sync(request: CharacterLipSyncRequest):
    try:
        return await create_character_lip_sync(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/produce", response_model=FullEpisodeProductionResponse)
async def produce_complete_episode(request: FullEpisodeProductionRequest):
    try:
        return await produce_episode(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post("/episodes/qc", response_model=RenderQualityResponse)
def check_episode_render(request: RenderQualityRequest):
    try:
        return inspect_render(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



def _production_store():
    settings = get_settings()
    return ProductionStateStore(settings.production_state_db)


def _production_snapshot(production_id: str):
    store = _production_store()
    state = store.get(production_id)
    return {
        "production_id": state["production_id"],
        "status": state["status"],
        "current_stage": state["current_stage"],
        "created_at": state["created_at"],
        "updated_at": state["updated_at"],
        "error": state["error"],
        "result": state["result"],
        "stages": store.list_stage_attempts(production_id),
    }


@router.post("/episodes/production-jobs", status_code=202)
def create_durable_episode_job(
    request: FullEpisodeProductionRequest,
    background_tasks: BackgroundTasks,
):
    """Create a durable job without changing the synchronous legacy endpoint."""
    settings = get_settings()
    store = ProductionStateStore(settings.production_state_db)
    state = store.create(request.model_dump(mode="json"))
    background_tasks.add_task(
        run_durable_episode_job,
        state["production_id"],
        settings.production_state_db,
        settings.media_dir,
    )
    return {
        "production_id": state["production_id"],
        "status": state["status"],
        "status_url": f"/api/v1/episodes/production-jobs/{state['production_id']}",
    }


@router.get("/episodes/production-jobs/{production_id}")
def get_durable_episode_job(production_id: str):
    try:
        return _production_snapshot(production_id)
    except ProductionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/episodes/production-jobs/{production_id}/resume", status_code=202)
def resume_durable_episode_job(production_id: str, background_tasks: BackgroundTasks):
    """Requeue a failed job or one whose worker lease has expired."""
    settings = get_settings()
    store = ProductionStateStore(settings.production_state_db)
    try:
        state = store.get(production_id)
    except ProductionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if state["status"] in {"completed", "cancelled"}:
        raise HTTPException(status_code=409, detail=f"Cannot resume a {state['status']} production.")
    if state["status"] == "running" and state["lease_expires_at"] and state["lease_expires_at"] > time.time():
        raise HTTPException(status_code=409, detail="Production still has an active worker lease.")

    background_tasks.add_task(
        run_durable_episode_job,
        production_id,
        settings.production_state_db,
        settings.media_dir,
    )
    return {"production_id": production_id, "status": state["status"], "resume_queued": True}
