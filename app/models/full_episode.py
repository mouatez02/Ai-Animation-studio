"""Input and output models for one-call complete episode production."""
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.production import EpisodeRequest, EpisodePlan


class FullEpisodeProductionRequest(BaseModel):
    episode: EpisodeRequest
    workflow: dict[str, Any] = Field(description="ComfyUI API-format workflow JSON.")
    positive_node_id: str = Field(min_length=1, max_length=40)
    negative_node_id: str | None = Field(default=None, max_length=40)
    positive_input: str = Field(default="text", min_length=1, max_length=40)
    negative_input: str = Field(default="text", min_length=1, max_length=40)
    server_url: str = Field(default="http://127.0.0.1:8188", max_length=300)
    image_timeout_seconds: int = Field(default=240, ge=15, le=600)
    narrator_voice_id: str = Field(min_length=1, max_length=120)
    voice_assignments: dict[str, str] = Field(default_factory=dict)
    mouth_positions: dict[str, dict[str, float | int]] = Field(
        default_factory=dict,
        description="Optional per-character mouth overlay offsets: x, y and z_index.",
    )
    max_effects: int = Field(default=60, ge=1, le=100)
    prompt_influence: float = Field(default=0.5, ge=0, le=1)
    fps: int = Field(default=60, ge=12, le=60)
    width: int = Field(default=1080, ge=320, le=1920)
    height: int = Field(default=1920, ge=320, le=1920)

    @model_validator(mode="after")
    def validate_dimensions(self):
        if self.width % 2 or self.height % 2:
            raise ValueError("Video width and height must be even.")
        return self


class FullEpisodeProductionResponse(BaseModel):
    title: str
    plan: EpisodePlan
    assets_generated: int
    character_cutouts: int
    shots_rendered: int
    audio_url: str
    voice_track_count: int
    sound_effect_count: int
    video_url: str
    subtitle_url: str
    duration_seconds: float
    resolution: str
    quality_check: dict[str, Any]
    visual_asset_check: dict[str, Any]
    composition_check: dict[str, Any]
    plan_integrity_check: dict[str, Any]
    audio_preflight_check: dict[str, Any]
    speech_continuity_check: dict[str, Any]
    post_synthesis_speech_check: dict[str, Any]
    pre_mix_track_balance_check: dict[str, Any]
    post_mix_audio_check: dict[str, Any]
    notes: list[str] = Field(default_factory=list)
