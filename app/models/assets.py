from typing import Literal
from pydantic import BaseModel, Field


class VisualAsset(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=160)
    kind: Literal["character", "location", "prop"]
    description: str = Field(min_length=1, max_length=1800)
    generation_prompt: str = Field(min_length=10, max_length=3000)
    continuity_notes: list[str] = Field(default_factory=list)


class ShotAssetBrief(BaseModel):
    shot_id: str
    asset_ids: list[str] = Field(default_factory=list)
    composition_prompt: str = Field(min_length=10, max_length=4000)
    motion_direction: str = Field(default="", max_length=1800)


class EpisodeAssetPack(BaseModel):
    episode_title: str
    visual_style: str
    characters: list[VisualAsset]
    locations: list[VisualAsset]
    props: list[VisualAsset]
    shot_briefs: list[ShotAssetBrief]
    production_guidance: list[str] = Field(default_factory=list)
