"""Request and response for rendering all shots from a generated episode asset pack."""
from pydantic import BaseModel, Field

from app.models.production import EpisodePlan
from app.models.episode_assets import EpisodeAssetGenerationResponse


class EpisodeShotRenderRequest(BaseModel):
    plan: EpisodePlan
    assets: EpisodeAssetGenerationResponse
    character_cutouts: dict[str, str] = Field(
        default_factory=dict,
        description="Map character asset IDs (for example character-lina) to transparent PNG filenames in media/assets.",
    )
    fps: int = Field(default=24, ge=12, le=30)
    width: int = Field(default=1280, ge=640, le=1920)
    height: int = Field(default=720, ge=360, le=1080)


class RenderedEpisodeShot(BaseModel):
    shot_id: str
    video_url: str
    duration_seconds: float
    character_count: int
    notes: list[str] = Field(default_factory=list)


class EpisodeShotRenderResponse(BaseModel):
    episode_title: str
    rendered_shots: list[RenderedEpisodeShot]
    rendered_count: int
    failures: list[str] = Field(default_factory=list)
    total_duration_seconds: float
