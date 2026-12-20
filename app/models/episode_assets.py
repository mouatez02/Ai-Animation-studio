from typing import Any
from pydantic import BaseModel, Field

from app.models.production import EpisodePlan


class EpisodeAssetGenerationRequest(BaseModel):
    plan: EpisodePlan
    workflow: dict[str, Any]
    positive_node_id: str = Field(min_length=1, max_length=40)
    negative_node_id: str | None = Field(default=None, max_length=40)
    positive_input: str = Field(default="text", min_length=1, max_length=40)
    negative_input: str = Field(default="text", min_length=1, max_length=40)
    server_url: str = Field(default="http://127.0.0.1:8188", max_length=300)
    timeout_seconds: int = Field(default=240, ge=15, le=600)
    include_locations: bool = True


class GeneratedEpisodeAsset(BaseModel):
    asset_id: str
    name: str
    kind: str
    prompt_id: str
    file_url: str
    preview_url: str
    width: int
    height: int
    continuity_notes: list[str] = Field(default_factory=list)


class GeneratedShotAssetLinks(BaseModel):
    shot_id: str
    asset_ids: list[str] = Field(default_factory=list)
    file_urls: list[str] = Field(default_factory=list)
    composition_prompt: str


class EpisodeAssetGenerationResponse(BaseModel):
    episode_title: str
    generated_assets: list[GeneratedEpisodeAsset]
    shot_assets: list[GeneratedShotAssetLinks]
    generated_count: int
    failures: list[str] = Field(default_factory=list)
    provider: str = "ComfyUI"
