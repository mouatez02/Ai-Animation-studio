from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from app.models.production import EpisodeRequest, EpisodePlan
from app.models.assets import EpisodeAssetPack
from app.services.asset_planner import build_asset_pack
from app.services.asset_processor import prepare_image_asset
from app.services.animation_engine import render_image_motion
from app.services.production_agent import EpisodeProductionAgent
from app.models.schemas import RenderRequest, RenderResponse
from app.services.agent import AnimationAgent, demo_spec
from app.services.renderer import render_video
from app.models.capabilities import CapabilityReport
from app.services.provider_registry import get_capability_report

router = APIRouter()

@router.get('/capabilities', response_model=CapabilityReport)
def capabilities():
    return get_capability_report()

def response_for(spec):
    path = render_video(spec)
    return RenderResponse(title=spec.title, media_url=f'/media/{path.name}', duration_seconds=spec.duration_seconds, scene_count=len(spec.scenes))

@router.post('/episodes/plan', response_model=EpisodePlan)
async def plan_episode(request: EpisodeRequest):
    try:
        return await EpisodeProductionAgent().plan(request)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

@router.post('/episodes/assets', response_model=EpisodeAssetPack)
def plan_episode_assets(plan: EpisodePlan):
    return build_asset_pack(plan)

@router.post('/episodes/assets/upload')\nasync def upload_visual_asset(file: UploadFile = File(...), asset_id: str = Form(...)):\n    try:\n        data = await file.read(20 * 1024 * 1024 + 1)\n        return prepare_image_asset(data, asset_id)\n    except ValueError as exc:\n        raise HTTPException(status_code=422, detail=str(exc)) from exc\n    finally:\n        await file.close()\n\n@router.post('/projects/render', response_model=RenderResponse)
async def render(request: RenderRequest):
    try:
        spec = await AnimationAgent().create(request.prompt, request.duration_seconds)
        return response_for(spec)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

@router.post('/projects/render-demo', response_model=RenderResponse)
def render_demo():
    try:
        return response_for(demo_spec())
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
