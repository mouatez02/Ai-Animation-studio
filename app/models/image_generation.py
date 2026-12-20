"""Request and response models for Gemini visual asset generation."""
from pydantic import BaseModel, Field
from app.models.production import EpisodePlan


class EpisodeImageGenerationRequest(BaseModel):
    plan: EpisodePlan
    generate_characters: bool = True
    generate_locations: bool = True
    generate_shots: bool = True
    max_shots: int = Field(default=30, ge=1, le=100)


class GeneratedVisualAsset(BaseModel):
    asset_id: str
    kind: str
    name: str
    file_url: str
    width: int
    height: int
    reference_asset_ids: list[str] = Field(default_factory=list)


class EpisodeImageGenerationResponse(BaseModel):
    title: str
    provider: str
    model: str
    generated_count: int
    assets: list[GeneratedVisualAsset]
    skipped_shot_ids: list[str] = Field(default_factory=list)
