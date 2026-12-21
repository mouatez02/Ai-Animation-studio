"""Request and response for rendering all shots from a generated episode asset pack."""
from pydantic import BaseModel, Field

from app.models.production import EpisodePlan
from app.models.episode_assets import EpisodeAssetGenerationResponse
from app.models.shot_composition import ShotFaceOverlayCue
from app.models.lip_sync import LipSyncCue


class EpisodeShotRenderRequest(BaseModel):
    plan: EpisodePlan
    assets: EpisodeAssetGenerationResponse
    character_lip_sync_cues: dict[str, list[LipSyncCue]] = Field(
        default_factory=dict,
        description="Absolute episode-timeline lip-sync cues keyed by character ID.",
    )
    character_face_positions: dict[str, dict[str, float | int]] = Field(
        default_factory=dict,
        description="Optional character-relative face overlay offsets keyed by character ID.",
    )
    face_cues_by_shot: dict[str, list[ShotFaceOverlayCue]] = Field(
        default_factory=dict,
        description="Optional shot-relative timed mouth/expression overlays, keyed by shot ID.",
    )
    character_cutouts: dict[str, str] = Field(
        default_factory=dict,
        description="Map character asset IDs (for example character-lina) to transparent PNG filenames in media/assets.",
    )
    fps: int = Field(default=30, ge=12, le=60)
    width: int = Field(default=1080, ge=640, le=1920)
    height: int = Field(default=1920, ge=360, le=1920)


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
